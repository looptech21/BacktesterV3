"""WP14 pre-specified comparisons. Inputs are ordered, completed regular sessions."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, get_args

FormationProfile = Literal[
    "legacy",
    "control",
    "only_impulse",
    "only_return",
    "only_min_days",
    "only_max_days",
    "only_depth",
    "only_lows",
    "only_tightening",
    "only_rising",
    "only_contact",
    "only_volume",
    "wp9",
    "without_impulse",
    "without_return",
    "without_min_days",
    "without_max_days",
    "without_depth",
    "without_lows",
    "without_tightening",
    "without_rising",
    "without_contact",
    "without_volume",
    "trend",
    "compression",
]
PROFILES = get_args(FormationProfile)[1:]
FILTERS = tuple(name[5:] for name in PROFILES if name.startswith("only_"))
BITS = {name: 1 << i for i, name in enumerate(FILTERS)}
LENGTHS = range(4, 61)
HISTORY = 63 + LENGTHS[-1]
COMBINATIONS = {
    "trend": BITS["return"] | BITS["rising"],
    "compression": BITS["lows"] | BITS["tightening"],
}


@dataclass(frozen=True)
class Formation:
    anchor: int
    # Bit i indicates failure of FILTERS[i]. One mask per length, including
    # the duration failures, so marginal effects never mix different bases.
    failures: tuple[int, ...]

    def select(self, profile: str) -> int | None:
        if profile == "control":
            return self.anchor
        if profile.startswith("only_") or profile in COMBINATIONS:
            mask = COMBINATIONS[profile] if profile in COMBINATIONS else BITS[profile[5:]]
            return None if self.failures[LENGTHS.index(self.anchor)] & mask else self.anchor
        if profile != "wp9" and not profile.startswith("without_"):
            raise ValueError(f"Unknown formation profile {profile}")
        ignore = 0 if profile == "wp9" else BITS[profile[8:]]
        return next((n for n, failed in zip(LENGTHS, self.failures, strict=True) if not failed & ~ignore), None)


def tightening(h1: float, l1: float, h2: float, l2: float) -> bool:
    """Compare the two ranges in decimal price units. Equal ranges never qualify."""
    return Decimal(str(h2)) - Decimal(str(l2)) < Decimal(str(h1)) - Decimal(str(l1))


def measure(high, low, close, volume) -> Formation:
    """Reproduce WP9 thresholds on all bases and measure single filters at a fixed prior peak.

    Use the legacy float comparisons for depth, lows and volume.
    For contact, impulse and three-month performance WP9 uses decimal prices.
    """
    if any(len(series) != HISTORY for series in (high, low, close, volume)):
        raise ValueError(f"Expected {HISTORY} prior sessions")
    prices = [Decimal(str(c)) for c in close]
    recent = high[-60:][::-1]
    anchor = max(4, 1 + recent.index(max(recent)))
    common = 0
    if prices[-1] * 100 < prices[-63] * 140:
        common |= BITS["return"]
    if any(close[-1] <= close[-p - 1] for p in (10, 20)):
        common |= BITS["rising"]

    # Distance to most recent contact suffices for every suffix of the series.
    contact = 61
    for p in (10, 20):
        total = sum(prices[-p:])
        for age in range(1, contact):
            if Decimal(str(low[-age])) * p <= total <= Decimal(str(high[-age])) * p:
                contact = age
                break
            total += prices[-p - age] - prices[-age]

    failures = []
    for n in LENGTHS:
        failed = common
        if n < 10:
            failed |= BITS["min_days"]
        if n > 40:
            failed |= BITS["max_days"]
        if contact > n:
            failed |= BITS["contact"]
        pre_low = min(low[-n - 63 : -n])
        if prices[-n] * 100 < Decimal(str(pre_low)) * 150:
            failed |= BITS["impulse"]
        split = -n + n // 2
        h1, h2 = max(high[-n:split]), max(high[split:])
        l1, l2 = min(low[-n:split]), min(low[split:])
        top = max(h1, h2)
        if (top - min(l1, l2)) / top * 100 > 25:
            failed |= BITS["depth"]
        if l2 < l1 * 0.98:
            failed |= BITS["lows"]
        if not tightening(h1, l1, h2, l2):
            failed |= BITS["tightening"]
        before = sum(volume[-n - 63 : -n]) / 63
        if before > 0 and sum(volume[-n:]) / n / before > 0.7:
            failed |= BITS["volume"]
        failures.append(failed)
    return Formation(anchor, tuple(failures))
