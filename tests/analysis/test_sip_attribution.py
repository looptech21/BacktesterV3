"""Regression checks for the WP16 attribution matrix and opening-window evidence."""

from collections import Counter

import pandas as pd
import pytest

from scripts.validate_sip_sample import FACTORS, NVDA_GAPS, QBTS_OPEN, contrasts, factor_groups, interventions, variants


def reviewed_minutes():
    return pd.DataFrame(
        [
            ("QBTS", QBTS_OPEN, "QBTS-Eröffnung"),
            *(("NVDA", stamp, "Lücke") for stamp in NVDA_GAPS),
            ("NVDA", NVDA_GAPS[-1] + pd.Timedelta(minutes=1), "Nachbarminute"),
        ],
        columns=["Symbol", "Beginn_UTC", "Befund"],
    )


def test_intervention_groups_require_all_six_identified_minutes_and_unique_keys():
    sample = reviewed_minutes()
    groups = factor_groups(sample)
    assert {key: len(times) for key, times in groups.items()} == dict(opening=1, nvda=5, other=1)
    assert set.union(*groups.values()) == set(zip(sample.Symbol, sample.Beginn_UTC, strict=True))
    for broken in [sample.iloc[1:], sample.drop(index=3), pd.concat([sample, sample.iloc[:1]])]:
        with pytest.raises(ValueError, match="intervention"):
            factor_groups(broken)
    sample.loc[1, "Befund"] = "Konflikt"
    with pytest.raises(ValueError, match="gaps"):
        factor_groups(sample)


def test_each_feed_contains_exactly_the_requested_minutes():
    sample = reviewed_minutes()
    groups = factor_groups(sample)
    t = sample.iloc[-1].Beginn_UTC
    before = pd.DataFrame({"close": [99.0, 100.0]}, index=[t, t + pd.Timedelta(minutes=1)])
    full = pd.DataFrame({"close": [98.0] * 5 + [99.5, 100.0]}, index=[*NVDA_GAPS, *before.index])
    pair = {"probe": before, "sip_sample": full}
    matrix = dict(interventions("NVDA", pair, groups))
    assert len(matrix) == 8
    for name, factors in variants().items():
        frame = matrix[name]
        assert frame.index.is_monotonic_increasing and frame.index.is_unique
        assert frame.close.tolist() == ([98.0] * 5 if "nvda" in factors else []) + [
            99.5 if "other" in factors else 99.0,
            100.0,
        ]
    assert before.close.tolist() == [99.0, 100.0]
    full.iloc[-1, 0] = 999
    with pytest.raises(ValueError, match="Unreviewed"):
        dict(interventions("NVDA", pair, groups))


def test_contrasts_hold_other_factors_fixed_and_keep_interactions():
    matrix = variants()
    results = {
        name: ({"net": int("nvda" in factors and "opening" in factors)}, [], []) for name, factors in matrix.items()
    }
    comparisons = list(contrasts(results))
    assert Counter(row["factor"] for row in comparisons) == {factor: 4 for factor in FACTORS}
    assert len({(row["before"], row["after"]) for row in comparisons}) == 12
    for row in comparisons:
        before, after = set(matrix[row["before"]]), set(matrix[row["after"]])
        assert after - before == {row["factor"]} and not before - after
    assert [r["delta_net"] for r in comparisons if r["factor"] == "other"] == [0] * 4
    assert sorted(r["delta_net"] for r in comparisons if r["factor"] == "opening") == [0, 0, 1, 1]
