import json
from datetime import UTC, date, datetime

import pandas as pd
import pytest

from scripts.archive_watchlist import archive, normalize
from scripts.audit_sip import QBTS_OPEN, audit_minutes, audit_quotes, qbts_opening, request_sip
from scripts.reconstruct_listings import events, snapshots
from scripts.report_confirmation import differences, positions
from scripts.run_filter_study import VARIANTS, config_for
from scripts.validate_sip_sample import paired_bars


def test_sip_prices_and_volume_use_separate_conditions():
    def trade(seq, codes, price, qty):
        return dict(t=f"2025-05-07T13:30:00.00000000{seq}Z", c=codes, z="A", p=price, s=qty)

    rows = [trade(4, ["I"], 9, 12), trade(1, ["T"], 7.14, 100), trade(2, ["Q"], 7, 50), trade(3, [" "], 7.12, 300)]
    assert qbts_opening(rows, allow_t=True) == [7.14, 7.14, 7.12, 7.12, 412]
    assert qbts_opening(rows, allow_t=False) == [7.12] * 4 + [412]
    with pytest.raises(ValueError, match="Unreviewed"):
        qbts_opening([trade(1, ["X"], 7.14, 100)], allow_t=True)


def test_minute_provenance_and_missing_bars():
    sample = pd.DataFrame([dict(Symbol="QBTS", Beginn_UTC=QBTS_OPEN, Befund="Lücke")])
    for source in ("Alpaca_SIP", "Syncster", "Primärprobe"):
        for col in ("Open", "High", "Low", "Close", "Volumen"):
            sample[source + "_" + col] = None if source == "Primärprobe" else 5
    page = dict(
        feed="sip",
        timeframe="1Min",
        adjustment="raw",
        source="test",
        symbol="QBTS",
        start=QBTS_OPEN,
        end=QBTS_OPEN,
        fetched_utc="2026-01-01T00:00:00Z",
        bars=[dict(t=QBTS_OPEN, o=5, h=5, l=5, c=5, v=5)],
    )
    result, _ = audit_minutes(sample, [page])
    assert result.syncster_ohlcv.all() and result.reported_ohlcv.all()
    assert not audit_minutes(sample, [])[0].present.any()
    with pytest.raises(ValueError, match="Duplicate"):
        audit_minutes(sample, [page, page])
    with pytest.raises(ValueError, match="provenance"):
        audit_minutes(sample, [dict(page, feed="iex")])


def test_sip_counterfactual_isolated_from_source_and_unreviewed_gaps():
    grid = pd.date_range(QBTS_OPEN, periods=3, freq="min")
    raw = pd.DataFrame(
        [[5, 6, 4, 5, 8], [5, 7, 5, 6, 10], [6, 7, 6, 7, 20]],
        columns=["open", "high", "low", "close", "volume"],
        index=grid[[0, 0, 2]],
        dtype=float,
    )
    sample = pd.DataFrame(
        [
            dict(
                Beginn_UTC=grid[0],
                Befund="Konflikt",
                Primärprobe_Open=5,
                Primärprobe_High=7,
                Primärprobe_Low=4,
                Primärprobe_Close=6,
                Primärprobe_Volumen=18,
            ),
            dict(Beginn_UTC=grid[1], Befund="Lücke"),
        ]
    )
    sip = {grid[0]: [5, 7, 4, 5, 18], grid[1]: [5, 6, 5, 6, 8]}
    result = paired_bars(raw, grid, sample, sip, [])
    assert result["probe"].index.tolist() == [grid[0], grid[2]]
    assert result["probe"].volume.tolist() == [18, 20]
    assert result["sip_sample"].close.tolist() == [5, 6, 7]
    assert raw.volume.tolist() == [8, 10, 20]
    with pytest.raises(ValueError, match="missing"):
        paired_bars(raw, grid, sample.iloc[:1], sip, [])
    with pytest.raises(ValueError, match="disagrees"):
        paired_bars(raw, grid, sample.assign(Primärprobe_Volumen=19), sip, [])


def test_download_is_read_only_and_paginates(monkeypatch):
    monkeypatch.setenv("APCA_API_KEY_ID", "id")
    monkeypatch.setenv("APCA_API_SECRET_KEY", "secret")
    calls = []

    class Connection:
        status = 200

        def __init__(self, host, timeout):
            assert host == "data.alpaca.markets"

        def request(self, method, path, headers):
            assert method == "GET" and "secret" not in path
            calls.append(path)

        def getresponse(self):
            return self

        def read(self):
            return json.dumps(
                dict(trades={"QBTS": [{"i": len(calls)}]}, next_page_token="next" if len(calls) == 1 else None)
            ).encode()

        def close(self):
            pass

    monkeypatch.setattr("scripts.audit_sip.HTTPSConnection", Connection)
    data = request_sip("trades", "QBTS", QBTS_OPEN.isoformat(), QBTS_OPEN.isoformat())
    assert data["trades"] == [{"i": 1}, {"i": 2}]
    assert "page_token=next" in calls[1] and "secret" not in str(data)


def test_asof_quotes_do_not_use_future_bid_or_assume_accessible_size():
    order = dict(symbol="ABC", stamp=QBTS_OPEN, side="BUY", shares=120, model_price=11.2)

    def quote(delta):
        return {"t": QBTS_OPEN + pd.Timedelta(delta, unit="ns"), "bp": 10.9, "ap": 11.0, "as": 2, "bs": 1}

    def check(quotes, **changes):
        page = dict(
            symbol="ABC",
            feed="sip",
            source="test",
            fetched_utc="2025-05-08T00:00Z",
            start=QBTS_OPEN - pd.Timedelta(minutes=1),
            end=QBTS_OPEN + pd.Timedelta(minutes=1),
            quotes=quotes,
        )
        return next(audit_quotes([dict(order, **changes)], [page], 1000, 100))

    assert check([quote(1)])["status"] == "missing"
    assert check([quote(-1), quote(1)])["age_ms"] == pytest.approx(0.000001)
    assert check([quote(-1)])["model_extra_cost_per_share"] == pytest.approx(0.2)
    assert check([quote(-1)], side="SELL")["status"] == "insufficient_size"
    assert check([quote(-1)], side="SELL", shares=30)["model_extra_cost_per_share"] == pytest.approx(-0.3)
    assert check([quote(-1000000001)])["status"] == "stale"
    assert check([dict(quote(0), bp=11.01)])["status"] == "invalid"


def test_wp17_pair_has_one_change(tmp_path):
    assert len(VARIANTS) == 26 and "control_close" not in VARIANTS

    def config(variant):
        return config_for(tmp_path, "2021Q1", ["AAPL"], variant).model_dump(exclude={"run_name"})

    expected = config("control")
    expected["setups"]["common_breakout"]["confirm_close"] = True
    assert expected == config("control_close")


def test_wp17_missed_winners_use_all_exits_for_one_entry():
    trade = dict(symbol="ABC", entry_signal_ts_utc="2025-05-07T13:40:00Z", entry_order_id=1, pnl_net=5)
    high = positions([trade, dict(trade, pnl_net=-6), dict(trade, symbol="DEF"), dict(trade, symbol="GHI")])
    close = positions(
        [dict(trade, symbol="DEF", entry_signal_ts_utc="2025-05-07T13:45:00Z"), dict(trade, symbol="XYZ")]
    )
    diff = differences(high, close)
    assert (len(diff["missed"]), diff["missed_winners"], diff["later"], len(diff["added"])) == (2, 1, 1, 1)
    with pytest.raises(ValueError, match="one purchase"):
        positions([trade, dict(trade, entry_order_id=2)])


def test_scanner_archive_keeps_empty_failed_and_late_distinct(tmp_path):
    day = date(2025, 5, 7)
    source = tmp_path / "scanner.json"
    folder = tmp_path / "archive"
    missing, failed = archive(source, folder, day)
    assert failed["status"] == "failed"
    sample = dict(
        session=str(day),
        scanner_version="synthetic",
        parameters={},
        data_asof_utc="2025-05-07T12:00:00Z",
        status="ok",
        signals=[],
    )
    source.write_text(json.dumps(sample))
    empty, result = archive(source, folder, day)
    assert result["status"] == "empty" and not result["before_open"]
    signal = dict(
        entity_type="ticker",
        entity_id="ABC",
        signal_type="breakout",
        horizon="daily_swing",
        score=70,
        confidence=0.5,
        features_json={},
        asof_ts="2025-05-07T12:01:00Z",
        decision="exclude",
    )
    sample["signals"] = [signal]
    source.write_text(json.dumps(sample))
    first, valid = archive(source, folder, day)
    assert valid["signals"][0]["decision"] == "exclude"
    assert len({missing, empty, first}) == 3 and all(p.exists() for p in [missing, empty, first])
    ledger = tmp_path / "ledger.csv"
    ledger.write_text(
        "security_id,symbol,effective_date,known_at_utc,status\n1,ABC,2025-01-01,2024-12-31T11:00Z,listed\n"
    )
    _, identified = archive(source, folder, day, listings=ledger)
    assert identified["listing_asof"]["ABC"]["security_id"] == "1"
    for bad in (dict(signal, security_id="2"), dict(signal, features_json={"odds": float("nan")})):
        source.write_text(json.dumps(dict(sample, signals=[bad])))
        assert archive(source, folder, day, listings=ledger)[1]["status"] == "failed"
    with pytest.raises(ValueError, match="Signal time"):
        normalize(sample, day, datetime(2025, 5, 7, 12, tzinfo=UTC))
    with pytest.raises(ValueError, match="duplicated"):
        normalize(dict(sample, signals=[signal, signal]), day, datetime(2025, 5, 7, 13, tzinfo=UTC))
    with pytest.raises(ValueError, match="scheduled"):
        archive(source, folder, date(2025, 7, 4))


def test_membership_uses_previous_early_close_and_keeps_identities_separate():
    header = b"security_id,symbol,effective_date,known_at_utc,status\n"
    early = header + b"1,ABC,2025-07-01,2025-06-30T15:00Z,listed\n1,XYZ,2025-07-07,2025-07-03T17:00Z,listed\n"
    later = (
        early + b"1,XYZ,2025-07-07,2025-07-03T17:00:01Z,otc\n"
        b"2,ABC,2025-07-08,2025-07-07T13:00Z,listed\n"
        b"1,XYZ,2025-07-09,2025-07-07T13:00Z,delisted\n"
    )

    def history(payload):
        return list(snapshots(events(payload), date(2025, 7, 3), date(2025, 7, 9)))

    rows = history(later)
    assert rows[:3] == history(early)
    assert [(r["effective_date"], r["symbol"], r["reason"]) for r in rows] == [
        ("2025-07-03", "ABC", "listed"),
        ("2025-07-07", "ABC", "alias_retired"),
        ("2025-07-07", "XYZ", "listed"),
        ("2025-07-08", "ABC", "listed"),
        ("2025-07-08", "XYZ", "otc"),
        ("2025-07-09", "XYZ", "delisted"),
    ]
    assert rows[1]["source_symbol"] == "XYZ"
    assert rows[3]["previous_id"] == "1" and rows[3]["security_id"] == "2"
    assert rows[2]["known_at_utc"].startswith("2025-07-03T17:00")
    with pytest.raises(ValueError, match="overlapping"):
        history(early + b"2,XYZ,2025-07-07,2025-07-03T12:00Z,listed\n")
    with pytest.raises(ValueError, match="ambiguous"):
        history(early + b"1,XYZ,2025-07-07,2025-07-03T19:00+02:00,delisted\n")
    with pytest.raises(ValueError, match="identity"):
        history(early + b",ABC,2025-07-07,2025-07-03T12:00Z,listed\n")
