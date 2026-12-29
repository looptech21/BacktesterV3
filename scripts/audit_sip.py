"""WP16/17. Offline reconciliation or explicit read-only historical SIP download."""

import argparse
import json
import os
import re
from collections import Counter, defaultdict
from datetime import UTC, datetime
from http.client import HTTPSConnection
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd

from backtester.engine.selected_minutes import sha256_file

if __package__:
    from .report_filter_study import bar_prices, local
else:
    from report_filter_study import bar_prices, local

FIELDS = ("Open", "High", "Low", "Close", "Volumen")
QBTS_OPEN = pd.Timestamp("2025-05-07T13:30:00Z")


def utc(value):
    t = pd.Timestamp(value)
    if t.tzinfo is None or pd.isna(t):
        raise ValueError("Expected timestamp with explicit UTC offset")
    return t.tz_convert("UTC")


def request_sip(kind, symbol, start, end):
    """Only the market data host is contacted. Never follow redirects or expose credentials."""
    if kind not in ("quotes", "bars", "trades") or not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]*", symbol):
        raise ValueError("Invalid historical data request")
    if utc(end) < utc(start) or utc(end) - utc(start) > pd.Timedelta(days=1):
        raise ValueError("Only bounded historical requests are supported")
    params = dict(symbols=symbol, start=start, end=end, feed="sip", sort="asc", limit=10000)
    if kind == "bars":
        params.update(timeframe="1Min", adjustment="raw")
    if kind == "quotes":
        params.update(sort="desc", limit=1)
    headers = {
        "APCA-API-KEY-ID": os.environ["APCA_API_KEY_ID"],
        "APCA-API-SECRET-KEY": os.environ["APCA_API_SECRET_KEY"],
    }
    rows = []
    while True:
        connection = HTTPSConnection("data.alpaca.markets", timeout=30)
        try:
            connection.request("GET", f"/v2/stocks/{kind}?{urlencode(params)}", headers=headers)
            response = connection.getresponse()
            if response.status != 200:
                raise RuntimeError(f"SIP {kind} {symbol} HTTP {response.status}")
            page = json.load(response)
        finally:
            connection.close()
        rows.extend((page[kind] or {}).get(symbol, []))
        if kind == "quotes" or not page.get("next_page_token"):
            break
        params["page_token"] = page["next_page_token"]
    result = dict(
        symbol=symbol, source="Alpaca", feed="sip", start=start, end=end, fetched_utc=datetime.now(UTC).isoformat()
    )
    if kind == "bars":
        result.update(timeframe="1Min", adjustment="raw")
    result[kind] = rows
    return result


def fetch_minutes(sample):
    for (sym, _), group in sample.groupby(["Symbol", sample["Beginn_UTC"].dt.date]):
        start = group.Beginn_UTC.min()
        end = group.Beginn_UTC.max() + pd.Timedelta(seconds=59)
        result = request_sip("bars", sym, start.isoformat(), end.isoformat())
        wanted = set(group.Beginn_UTC)
        result["bars"] = [b for b in result["bars"] if utc(b["t"]) in wanted]
        yield result
    if ((sample.Symbol == "QBTS") & (sample.Beginn_UTC == QBTS_OPEN)).any():
        end = QBTS_OPEN + pd.Timedelta(minutes=1) - pd.Timedelta(nanoseconds=1)
        yield request_sip("trades", "QBTS", QBTS_OPEN.isoformat(), end.isoformat())


def records(pages, kind):
    for page in pages:
        if kind not in page:
            continue
        if page.get("feed") != "sip" or not page.get("source") or not page.get("fetched_utc"):
            raise ValueError("Missing SIP provenance")
        if kind == "bars" and (page.get("adjustment"), page.get("timeframe")) != ("raw", "1Min"):
            raise ValueError("Expected unadjusted one-minute bars")
        for item in page[kind]:
            stamp = utc(item["t"])
            if not utc(page["start"]) <= stamp <= utc(page["end"]):
                raise ValueError("SIP timestamp outside requested interval")
            yield page["symbol"], stamp, item


def qbts_opening(trades, *, allow_t):
    """Reproduce the two price policies only for the observed condition set on tape A."""
    prices, volume = [], 0
    for item in sorted(trades, key=lambda t: utc(t["t"])):
        codes = set(item["c"])
        if item["z"] != "A" or not codes <= {" ", "T", "F", "I", "Q"}:
            raise ValueError("Unreviewed tape or sale condition")
        if "Q" in codes:
            continue
        volume += item["s"]
        if "I" not in codes and (allow_t or "T" not in codes):
            prices.append(item["p"])
    if not prices:
        return None
    return [prices[0], max(prices), min(prices), prices[-1], volume]


def audit_minutes(sample, pages):
    bars = {}
    for sym, stamp, item in records(pages, "bars"):
        if (sym, stamp) in bars:
            raise ValueError("Duplicate SIP minute")
        bars[sym, stamp] = [item[k] for k in "ohlcv"]
    trades = [t for s, ts, t in records(pages, "trades") if s == "QBTS" and ts.floor("min") == QBTS_OPEN]
    rows = []
    for row in sample.to_dict("records"):
        key = row["Symbol"], row["Beginn_UTC"]
        bar = bars.get(key)
        result = {"symbol": key[0], "utc": key[1], "case": row["Befund"], "present": bar is not None}
        for source, name in (("Primärprobe", "primary"), ("Syncster", "syncster"), ("Alpaca_SIP", "reported")):
            compared = [row[source + "_" + field] for field in FIELDS]
            if bar and not any(pd.isna(x) for x in compared):
                diff = [k for k, a, b in zip("ohlcv", compared, bar, strict=True) if round(a, 4) != round(b, 4)]
                result[name + "_differences"] = "".join(diff)
                result[name + "_ohlcv"] = not diff
                result[name + "_volume"] = "v" not in diff
        rows.append(result)
    opening = {label: qbts_opening(trades, allow_t=allow) for label, allow in (("sip", True), ("no_T_prices", False))}
    return pd.DataFrame(rows), opening


def outliers(archive, runs):
    """Preserve order identity, nominal units and the original WP14 price check."""
    rows = []
    for run in runs.itertuples():
        folder = archive / "runs" / run.directory
        if not folder.resolve().is_relative_to((archive / "runs").resolve()):
            raise ValueError("Invalid run path")
        manifest = json.loads((folder / "run_manifest.json").read_bytes())
        proof = manifest["execution_evidence"]
        if proof["execution_id"] != run.execution_id or proof["image"] != run.image:
            raise ValueError(f"{run.directory}: run identity changed")
        count = 0
        for fill in json.loads((folder / "lean_fills_raw.json").read_bytes()):
            sym = fill["symbol"]
            day, minute = local(fill["fill_ts_utc"])
            _, high, low, _ = bar_prices(folder, sym, day)[minute]
            if low <= fill["fill_price"] <= high:
                continue
            count += 1
            rows.append(
                dict(
                    symbol=sym,
                    stamp=utc(fill["fill_ts_utc"]),
                    side=fill["side"].upper(),
                    shares=fill["nominal_qty"],
                    model_price=fill["nominal_price"],
                    run=run.directory,
                    order_id=fill["order_id"],
                    role=fill["role"],
                    reason=fill["exit_reason"],
                )
            )
        if count != run.outside:
            raise ValueError(f"{run.directory}: changed number of fills outside bars")
    return rows


def fetch_quotes(rows):
    for symbol, stamp in sorted({(r["symbol"], r["stamp"]) for r in rows}):
        start = stamp - pd.Timedelta(minutes=1)
        yield request_sip("quotes", symbol, start.isoformat(), stamp.isoformat())


def audit_quotes(rows, pages, max_age_ms, lot_shares):
    if not 0 < max_age_ms <= 60000 or lot_shares <= 0:
        raise ValueError("Invalid quote age or round lot")
    quotes = defaultdict(list)
    for sym, ts, q in records(pages, "quotes"):
        quotes[sym].append((ts, q))
    for row in rows:
        stamp = row["stamp"]
        eligible = [(t, q) for t, q in quotes[row["symbol"]] if stamp - pd.Timedelta(minutes=1) <= t <= stamp]
        if not eligible:
            yield dict(row, status="missing")
            continue
        ts, quote = max(eligible, key=lambda pair: pair[0])
        age = (stamp - ts).value / 1e6
        bid, ask = quote["bp"], quote["ap"]
        if row["side"] not in ("BUY", "SELL"):
            raise ValueError("Unknown side")
        buy = row["side"] == "BUY"
        reference = ask if buy else bid
        lots = quote["as" if buy else "bs"]
        displayed = lots * lot_shares
        status = "observed"
        if not (ask >= bid > 0 and lots > 0):
            status = "invalid"
        elif age > max_age_ms:
            status = "stale"
        elif displayed < row["shares"]:
            status = "insufficient_size"
        difference = (1 if buy else -1) * (row["model_price"] - reference)
        yield dict(
            row,
            status=status,
            quote_utc=ts,
            age_ms=age,
            bid=bid,
            ask=ask,
            spread=ask - bid,
            displayed_lots=lots,
            displayed_shares=displayed,
            conditions="".join(quote.get("c", [])),
            model_extra_cost_per_share=difference if status == "observed" else None,
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--minutes", type=Path, help="Alpha 2 comparison CSV")
    p.add_argument("--runs", type=Path, help="WP14 B-runs.csv")
    p.add_argument("--archive", type=Path, help="Original WP14 directory containing runs/")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--fetch", action="store_true", help="Download a fresh read-only snapshot")
    group.add_argument("--cache", type=Path, help="Replay local sip.json and/or quotes.json")
    p.add_argument("--max-age-ms", type=int, default=1000)
    p.add_argument("--lot-shares", type=int, default=100, help="Explicit round lot assumption for WP14")
    args = p.parse_args()
    if not (args.minutes or args.runs) or bool(args.runs) != bool(args.archive):
        p.error("Specify --minutes and/or both --runs and --archive")
    args.output.mkdir(parents=True, exist_ok=False)
    evidence = {
        "inputs": {},
        "max_age_ms": args.max_age_ms,
        "lot_shares": args.lot_shares,
        "status": "diagnostic_only",
        "live_availability": "unverified",
    }

    def snapshot(name, generate):
        if args.fetch:
            payload = list(generate())
            path = args.output / name
            path.write_text(json.dumps(payload), encoding="utf-8")
        else:
            path = args.cache / name
            payload = json.loads(path.read_bytes())
        evidence["inputs"][name] = sha256_file(path)
        return payload

    if args.minutes:
        evidence["inputs"][args.minutes.name] = sha256_file(args.minutes)
        sample = pd.read_csv(args.minutes, sep=";", decimal=",", encoding="utf-8-sig")
        sample["Beginn_UTC"] = sample.Beginn_UTC.map(utc)
        if sample.duplicated(["Symbol", "Beginn_UTC"]).any():
            raise ValueError("Duplicated reference timestamp")
        pages = snapshot("sip.json", lambda: fetch_minutes(sample))
        minutes, opening = audit_minutes(sample, pages)
        minutes.to_csv(args.output / "minutes.csv", index=False)
        evidence.update(opening=opening, minutes=len(minutes), available=int(minutes.present.sum()))

    if args.runs:
        evidence["inputs"][args.runs.name] = sha256_file(args.runs)
        orders = outliers(args.archive, pd.read_csv(args.runs))
        pages = snapshot("quotes.json", lambda: fetch_quotes(orders))
        results = list(audit_quotes(orders, pages, args.max_age_ms, args.lot_shares))
        pd.DataFrame(results).to_csv(args.output / "fills.csv", index=False)
        evidence.update(
            orders=len(orders),
            events=len({(r["symbol"], r["stamp"], r["side"]) for r in orders}),
            quote_status=Counter(r["status"] for r in results),
        )

    summary = json.dumps(evidence, indent=2)
    (args.output / "evidence.json").write_text(summary, encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()
