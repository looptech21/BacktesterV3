"""Compare the two verified WP17 portfolios by symbol and signal day, aggregating partial exits."""

import argparse
import json
import math
from collections import defaultdict
from datetime import datetime
from pathlib import Path

if __package__:
    from .run_filter_study import QUARTERS, run
else:
    from run_filter_study import QUARTERS, run


def positions(trades):
    grouped = defaultdict(float)
    for trade in trades:
        stamp = datetime.fromisoformat(trade["entry_signal_ts_utc"])
        if stamp.tzinfo is None:
            raise ValueError("Missing time zone")
        grouped[trade["symbol"], stamp.date(), stamp, trade["entry_order_id"]] += trade["pnl_net"]
    result = {}
    for (symbol, day, stamp, _order), net in grouped.items():
        if (symbol, day) in result:
            raise ValueError("WP17 expects one purchase per symbol and signal day")
        result[symbol, day] = stamp, net
    return result


def differences(high, close):
    def details(keys, records):
        return [dict(symbol=s, day=str(d), net=records[s, d][1]) for s, d in sorted(keys)]

    missed = details(high.keys() - close.keys(), high)
    common = high.keys() & close.keys()
    return dict(
        missed=missed,
        missed_winners=sum(x["net"] > 0 for x in missed),
        added=details(close.keys() - high.keys(), close),
        later=sum(close[k][0] > high[k][0] for k in common),
        earlier=sum(close[k][0] < high[k][0] for k in common),
        same=sum(close[k][0] == high[k][0] for k in common),
    )


def report(root):
    variants = ("control", "control_close")
    run(root, list(QUARTERS), variants, 1, True)
    checks = {}
    for quarter in QUARTERS:
        data, entries = {}, []
        for variant in variants:
            index = json.loads((root / f"{quarter}_{variant}.json").read_bytes())
            folder = root / "runs" / index["directory"]
            metrics = json.loads((folder / "metrics_summary.json").read_bytes())
            purchases = positions(json.loads((folder / "trades.json").read_bytes()))
            if len(purchases) != index["buys"] or not math.isclose(
                sum(v[1] for v in purchases.values()), index["net"], abs_tol=1e-6
            ):
                raise ValueError(f"Unreconciled purchases in {folder}")
            entries.append(purchases)
            data[variant] = {k: metrics[k] for k in ("net_pnl", "max_drawdown_pct", "exposure")}
            data[variant]["buys"] = len(purchases)
        high, close = (data[v] for v in variants)
        data.update(differences(*entries))
        data["delta"] = close["net_pnl"] - high["net_pnl"]
        data["criterion_met"] = data["delta"] > 0 and close["max_drawdown_pct"] <= high["max_drawdown_pct"]
        checks[quarter] = data
    return dict(
        quarters=checks,
        criterion_met=all(checks[q]["criterion_met"] for q in ("2021Q1", "2022Q2", "2024Q1")),
        status="diagnostic_only",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    result = report(args.root.resolve())
    with (args.root / "confirmation.json").open("x", encoding="utf-8") as out:
        json.dump(result, out, indent=2, allow_nan=False)
    print(args.root / "confirmation.json")
