"""Exercise the reviewer check with independent, hand-calculated examples."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_run_fees.py"


def _run(tmp_path, *, net=(-6, -6), open_qty=0, violations=0, skip=False, empty=False, missing=False):
    # Flat price, 10 entry fee and 1 per exit. Each half costs exactly 6.
    common = {"experiment_id": "example", "symbol": "TEST"}
    fills = [
        dict(common, role="entry", side="BUY", qty=100, fee=10),
        dict(common, role="exit", side="SELL", qty=50, fee=1),
        dict(common, role="exit", side="SELL", qty=50, fee=1),
    ]
    trades = [dict(common, qty=50, pnl_gross=0, pnl_net=value) for value in net]
    if empty:
        fills, trades = [], []
    stages = [{"stage": key, "status": "ok"} for key in ("convert", "lean", "parse", "match", "metrics")]
    if skip:
        stages[1]["status"] = "skipped"
    stages[3]["detail"] = {
        "num_open_lots_end": open_qty,
        "violations_count": violations,
        "num_fills": len(fills),
        "num_closed_trades": len(trades),
    }
    files = {
        "run_manifest.json": {"experiment_id": "example", "status": "ok", "stages": stages},
        "lean_fills_raw.json": fills,
        "trades.json": trades,
    }
    if missing:
        del files["lean_fills_raw.json"]
    for name, data in files.items():
        (tmp_path / name).write_text(json.dumps(data), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(SCRIPT), str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
        cwd=tmp_path,
    )
    assert not result.stderr
    assert {p.name: json.loads(p.read_text(encoding="utf-8")) for p in tmp_path.iterdir()} == files
    return result


def test_partial_sales_charge_each_fee_once(tmp_path):
    assert _run(tmp_path).returncode == 0


def test_repeated_entry_charge_is_detected(tmp_path):
    result = _run(tmp_path, net=(-6, -11))
    assert result.returncode == 1
    assert "TEST" in result.stdout and "delta=+5.000000" in result.stdout


@pytest.mark.parametrize(
    "options",
    [
        {"empty": True},
        {"skip": True},
        {"open_qty": 50},
        {"violations": 1},
        {"violations": None},
        {"net": (-6,)},
        {"missing": True},
    ],
)
def test_unverifiable_run_does_not_pass(tmp_path, options):
    result = _run(tmp_path, **options)
    assert result.returncode == 2
    assert "INCONCLUSIVE" in result.stdout
