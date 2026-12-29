"""WP15 regression report for the original and corrected WP14 standalone replays."""

import argparse
import json
from pathlib import Path

import pandas as pd


def pair(before, after, periods, kind, keys):
    def load(root):
        return pd.concat([pd.read_csv(root / f"{p}-{kind}.csv.gz") for p in periods], ignore_index=True)

    left, right = load(before), load(after)
    if left.duplicated(keys).any() or not left[keys].equals(right[keys]):
        raise ValueError(f"Different or ambiguous {kind} observations")
    return left, right


def changes(before, after, fields):
    return {
        key: int((~(before[key].eq(after[key]) | (before[key].isna() & after[key].isna()))).sum()) for key in fields
    }


def opportunities(records, periods):
    closed = records.loc[records.period.isin(periods) & records["mode"].eq("high_20") & records.status.eq("closed")]
    if closed.empty or closed[["r", "net"]].isna().any().any():
        raise ValueError("Missing opportunity results")
    skipped = ~closed.profiles.str.contains(r"\bwp9\b")
    return dict(
        count=len(closed), net=float(closed.net.sum()), wp9_delta_r=float(-closed[skipped].r.sum() / len(closed))
    )


def compare(before, after):
    old, new = [json.loads((p / "sources.json").read_bytes()) for p in (before, after)]
    if new.pop("deferred_slippage_basis", None) != "open" or new != old:
        raise ValueError("Changed study inputs or unexpected slippage basis")
    blocks = [*old["periods"], *old["quarters"]]
    keys = ["period", "symbol", "day"]
    left, right = pair(before, after, blocks, "coverage", keys)
    masks = changes(left, right, ["screening", "anchor", "masks"])
    windows = changed = 0
    for a, b in zip(left.masks.fillna(""), right.masks.fillna(""), strict=True):
        if not a and not b:
            continue
        if len(a.split(",")) != 57 or len(b.split(",")) != 57:
            raise ValueError("Expected 57 common windows per eligible scan")
        windows += 57
        changed += sum(x != y for x, y in zip(a.split(","), b.split(","), strict=True))
    first, last = pair(before, after, blocks, "decisions", [*keys, "mode"])
    deltas = changes(
        first,
        last,
        ["profiles", "status", "signal", "buy_day", "buy", "price", "exit_day", "exit", "reason", "slippage", "net"],
    )
    deferred = last.buy_day.notna() & last.day.ne(last.buy_day)
    touched = deferred | first.net.fillna(0).ne(last.net.fillna(0))
    details = last.loc[touched, [*keys, "mode", "buy_day", "exit_day", "exit", "net"]].copy()
    for column in ["exit", "net"]:
        details["prior_" + column] = first.loc[touched, column]
    return dict(
        coverage=len(left),
        windows=windows,
        changed_windows=changed,
        scans=masks,
        decisions=len(first),
        differences=deltas,
        deferred_buys=int(deferred.sum()),
        cases=details.to_dict("records"),
        before=opportunities(first, old["periods"]),
        after=opportunities(last, old["periods"]),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    args = p.parse_args()
    print(json.dumps(compare(args.before, args.after), indent=2, allow_nan=False))
