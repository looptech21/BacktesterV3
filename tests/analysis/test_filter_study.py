from datetime import date

import numpy as np
import pandas as pd
import pytest

from scripts.report_filter_study import VARIANTS, bootstrap, contrast, impacts
from scripts.study_filter_positions import Session, entry, execution, position


def sample():
    # Normal session, shortened session and a regular next session after the holiday.
    days = [date(2024, 7, d) for d in (1, 2, 3, 5, 8)]
    sessions = []
    for day in days:
        session = Session(day, 1, {}, True, (102.0, 99.0, 100.0, 5000))
        session.bars.update({t: [100.0, 101.0, 99.0, 100.0, 100] for t in range(575, session.end + 1, 5)})
        sessions.append(session)
    return sessions


def test_strict_orh_and_high20_missing_or_future_bars():
    first = sample()[0]
    first.bars[575][1] = 102
    first.bars[580][1] = 103
    first.bars[585][1] = 104
    assert entry(first, 103, 5, False)["signal"] == 585
    assert entry(first, 101, 5, False)["signal"] == 580
    assert entry(first, 103, 3.99, False)["status"] == "stop_cap"
    del first.bars[590]
    assert entry(first, 103, 5, False)["signal"] == 585
    assert entry(first, 104, 5, False)["status"] == "gap_before_signal"
    del first.bars[575]
    assert entry(first, 103, 5, False)["status"] == "missing_open"


def test_next_candle_and_nonpositive_fill_risk():
    sessions = sample()
    first = sessions[0]
    first.bars[580] = [100, 104, 99, 102, 100]
    first.bars[585] = [100, 100, 98, 98, 100]
    first.bars[590] = [98, 98, 96, 97, 100]
    order = entry(first, 103, 5, False)
    row = position(sessions, 0, order)
    assert row["reason"] == "entry_at_or_below_stop"
    assert row["buy"] == 585 and row["exit"] == 590
    assert row["fill_r"] is None and row["r"] < 0
    assert row["net"] == pytest.approx((97 * 0.9995 - 98 * 1.0005) * order["shares"] - 2)
    del first.bars[585]
    assert position(sessions, 0, order)["status"] == "gap_at_buy"


def test_preclose_and_close_execute_differently():
    sessions = sample()
    sessions[3].bars[575] = [85.25, 85.3, 84, 84.4, 2000]
    assert execution(sessions, 2, 775, -1)[:3] == pytest.approx((3, 575, 85.25 * 0.9995))
    assert execution(sessions, 2, 780, -1)[:3] == pytest.approx((3, 575, 84.4 * 0.9995))
    assert execution(sessions, 2, 770, -1)[:3] == pytest.approx((2, 775, 99.95))


def test_first_low_only_after_an_open_fill():
    first, later = sample()[:2]
    first.bars[955] = [100, 103, 100, 102, 10000]
    later.bars[575] = [103, 107, 95, 97, 10000]
    later.bars[580] = [102, 104, 102, 103, 10000]
    order = entry(first, 101, 4, False)
    assert (order["signal"], order["stop"], order["shares"]) == (955, 99, 97)
    legacy = position([first, later], 0, order, legacy_open_slippage=True)
    assert legacy["net"] == pytest.approx(-11.70)
    actual = position([first, later], 0, order)
    assert (actual["reason"], actual["exit"]) == ("intraday_stop", 580)
    assert actual["net"] == pytest.approx((103 * 0.9995 - 103 * 1.0005) * 97 - 2)
    later.bars[575][3] = 106
    assert position([first, later], 0, order) == actual
    first.bars[585] = [103, 107, 95, 103, 10000]
    normal = position([first, later], 0, dict(order, signal=580))
    assert normal["exit"] == 595  # 09:50 low, next close. Ignore the 09:45 pre-fill low.


def test_partial_stop_and_terminal_sale():
    sessions = sample()
    sessions[0].bars[580][1] = 103
    for s in sessions:
        for candle in s.bars.values():
            candle[2] = 99.5
    sessions[0].bars[575][2] = 99
    order = entry(sessions[0], 102, 5, False)
    result = position(sessions, 0, order)
    assert result["partial"] and result["held"] == 3 and result["exit"] == 590
    assert result["reason"] == "intraday_stop"
    sessions = sessions[:3]
    result = position(sessions, 0, order)
    assert not result["partial"] and result["exit"] == 775 and result["reason"] == "force_flatten_end"
    del sessions[1].bars[585]
    assert position(sessions, 0, order)["status"] == "gap_held"


def test_paired_contrasts_and_resampling():
    assert contrast("without_depth") == ("wp9", "without_depth")
    assert contrast("only_depth") == ("only_depth", "control")
    idx = pd.MultiIndex.from_product([["first", "last"], range(31)], names=["period", "day"])
    frame = pd.DataFrame(0.0, index=idx, columns=VARIANTS)
    frame["control"] = 1.0
    frame["without_depth"] = 2.0
    weights = pd.Series(2, index=idx)
    estimates = bootstrap(frame, weights, repetitions=200)
    assert np.allclose(estimates.loc["only_depth"], -0.5)
    assert np.allclose(estimates.loc["without_depth"], -1)
    frame.loc[("last", 8), "only_depth"] = 8
    changed = bootstrap(frame, weights, repetitions=200)
    assert changed.loc["only_volume", "lower"] < -0.5 < changed.loc["only_volume", "upper"]


def test_portfolio_substitution_is_not_a_saved_loss():
    frame = pd.DataFrame(
        [
            ("control", "A", 10, 1.0),
            ("control", "B", -2, -1.0),
            ("only_depth", "A", 11, 1.0),
            ("only_depth", "C", 4, 1.0),
        ],
        columns=["variant", "symbol", "net", "r"],
    ).assign(period=1, day=1)
    row = impacts(frame).set_index("variant").loc["only_depth"]
    assert row["losses"] == 1 and row["new"] == 1
    assert row["delta"] == -row["missed_net"] + row["common_delta"] + row["new_net"] == 7
