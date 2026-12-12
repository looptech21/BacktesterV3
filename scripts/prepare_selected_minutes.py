"""Extract raw 1m bars for a fixed list into a fresh directory.

Example: python scripts/prepare_selected_minutes.py --symbols QBTS AAPL
    --start 2025-03-01 --end 2025-07-31 --output outputs/reference_minutes

Use <output>/bars/1m with split_adjustment_mode=none. The provenance and
input hashes are in <output>/manifests/selected_minutes.json.
"""

import argparse
import json
from datetime import date
from pathlib import Path

from backtester.engine.selected_minutes import prepare_selected_minutes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols", nargs="+", required=True)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rth-only", action="store_true", help="Keep only regular trading hours")
    manifest = prepare_selected_minutes(**vars(parser.parse_args()))
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
