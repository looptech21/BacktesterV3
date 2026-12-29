# BacktesterV3

Use this guide for Codex and Claude work in this repository. The shared
dataset runbook in `Docs/howto_preprocessed_dataset_integration_for_agents.md`
describes the Linux data layout. Use the commands below for the local checkout.

## Who does what

The implementing assistant owns the change and its tests. Use project
subagents only when the user requests delegation. Pick the smallest
relevant set from the [role guide](Docs/subagents.md). Pass the question,
inputs, scope of any edits and expected evidence. Avoid overlapping edits.
Subagents do not delegate. An analysis request leaves files unchanged.

- `backtest-architect` plans cross-module changes without editing.
- `market-data-engineer` handles source coverage, splits and conversion.
- `strategy-specialist` maps strategy rules to decisions and order intents.
- `lean-engineer` handles order execution, fills, lots and fees.
- `quant-analyst` handles metrics, ranking and sweep evaluation.
- `momentum-trader` challenges chart patterns, missed moves and tradability.
- `quant-research-critic` tests the evidence for an edge and looks for bias.

The two strategy critics follow [the critique procedure](Docs/Strategiekritik.md).
They may recalculate from existing data but never edit or launch backtests.
When both are requested, send identical cases in separate assignments and
collect both initial verdicts before sharing conclusions. The lead assistant
documents disagreements and proposed tests. This does not grant audit approval.

For an explicitly requested independent review, give `backtest-auditor`
the claim, diff or run directory and available test output. It follows
[the review procedure](Docs/backtest_review.md) without editing. Keep
review separate from implementation. If a profile is unavailable, say so.
Label any fallback review by the implementer as a self-review.
Always state which checks were actually performed.

## Local checks

Work from the repository root. Use Python 3.12 or 3.13 with a native virtual
environment. The existing `venv/bin` belongs to Linux. Windows commands follow.

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src tests scripts
.\.venv\Scripts\python.exe -m backtester
```

On Linux substitute `./venv/bin/python` or `./.venv/bin/python`. For a fresh
environment run `python -m venv .venv`, then use its interpreter to run
`-m pip install -e ".[dev]"`. Report failing checks separately from skipped
checks. Keep lint cleanups scoped to the task.

## Data and engine

- Resolve paths through `src/backtester/paths.py`. Set `BACKTEST_DATA_ROOT`
  before startup to change the parent of the prepared dataset and the
  split events directory. Defaults include `D:\Backtest_data` and
  `/mnt/Daten/Backtest_data`.
- The prepared OHLCV dataset is already split-adjusted. Keep it read-only
  with `split_adjustment_mode=none`. Check ticker coverage and unreadable
  files before interpreting results. Compare the build horizon and last
  real bar against the run end date. An eligibility year can be partial.
  Flag fills after the last available price.
- For engine or data changes, run `python scripts/smoke_lean.py --prepare-only`
  with the project interpreter to verify local conversion. Run
  `python scripts/smoke_lean.py` for the Docker test before wider sweeps.
  It uses AAPL, NVDA and TSLA for May 2024 at five-minute resolution.
  Results go to `outputs/validation`. A prepared config or a skipped stage
  cannot establish successful LEAN execution.
- Check all five stages, raw fills, order journals and daily bars. Prepared
  daily indicators include after-hours data and must have zero hits in the
  regular-close scan. A zero-fill run demonstrates ingestion only. The fixed
  minute examples and validation commands are in [Sanierungsstand](Docs/Sanierungsstand.md).
  For matching or cost changes, additionally check a run with partial exits
  using `python -I -B scripts/check_run_fees.py <run_dir>` and a synthetic
  split exit. Record the image digest, code revision, data horizon and
  time range when comparing runs. The experiment ID omits the image and code.

## Review priorities

- For strategy changes verify that the daily scan uses only completed
  prior sessions and that an order cannot fill on the signal bar.
  Exercise session boundaries and both entry and exit settings. Check
  when universe eligibility becomes known. A same-year filter needs
  evidence that later data cannot change an earlier decision.
- For reporting changes reconcile fills, closed lots, open positions and
  net PnL. Check the configured period against the first and last trade.
  Use dated portfolio marks for the configured period. The historical
  Trader Score is disabled in Compare. Report any missing marks and reject
  comparisons without matching evidence and independent validation.
- For UI changes trace routes from `gui/app.py`. Design handles both single
  runs and sweeps. Test saved configurations and historical runs without
  overwriting the user's database. Use a temporary output root for checks.
- Keep local permission settings, market data, environments and generated
  run artifacts out of commits.
