# CLAUDE.md

@AGENTS.md

This file maps the implementation. Shared setup and review instructions
live in the imported project guide.

## Project Overview

BacktesterV3 is a systematic backtesting platform with:
- QuantConnect LEAN (Docker) as the execution engine
- NiceGUI as the web shell
- Parameter sweep with visual dimension editor and sequential execution
- Comparison by individual portfolio metrics with quality and coverage checks

Core strategies:
- Common Breakout
- Episodic Pivot

## Architecture

The engine is a 5-stage pipeline in `src/backtester/engine/runner.py`:

```text
RunConfig
  -> [1] Convert Data
  -> [2] Run LEAN
  -> [3] Parse Results
  -> [4] Match Trades
  -> [5] Compute Metrics
  -> RunResult
```

### Key boundaries

- `src/backtester/config.py`
  - Single source of truth for `RunConfig` and `SweepConfig`.
  - Frozen Pydantic models.
- `src/backtester/engine/runner.py`
  - Only GUI-to-engine entrypoint.
  - Returns `RunResult`.
- `src/backtester/engine/algorithm/QM_MVP.py`
  - Runs inside LEAN container.
- `src/backtester/sweep/grid.py`
  - Dotted-path override and cartesian grid expansion.
- `src/backtester/experiment.py`
  - Stable SHA-256 experiment id from config (excluding runner/output/run_name).

## GUI

Design (`/`) combines single runs and parameter sweeps. Both `/configure`
and `/sweep` open Design. Compare ranks runs and overlays equity curves.
Results includes trades, setup decisions and scanner rejections.

### GUI module map

```text
src/backtester/gui/
- app.py                          # NiceGUI app shell, routing, nav, launch()
- state.py                        # AppState + StateDB + JobState + RunSummary (incl sweep_group_id)
- pages/
  - design_page.py                # active scenario editor, preview and execution
  - scenario_model.py             # scenario fields, validation and grid generation
  - results_page.py               # KPI cards, equity curve, trades, stage timeline
  - compare_page.py               # ranked table, equity overlay, sweep group filter
- components/
  - config_form.py                # curated form + YAML toggle editor
  - progress.py                   # 5-stage pipeline progress component
  - metrics_cards.py              # KPI card grid
- services/
  - config_service.py             # defaults, yaml round-trip, config CRUD
  - backtest_service.py           # async run + sweep orchestration + artifact loading
```

## State Model

Persistence:
- SQLite file: `outputs/gui_state.db`

Tables:
- `sweep_drafts` and `saved_scenarios` persist the scenario editor.
- `saved_configs`:
  - named YAML configs
  - experiment id
  - created/updated timestamps
- `runs`:
  - run metadata, metrics, stage summaries
  - unique by `run_dir`
  - optional `sweep_group_id` for grouping sweep runs
- `ui_prefs`:
  - selected run id and future UI preferences

In-memory state:
- active config being edited
- live job registry (`queued/running/ok/error/skipped`)
- live progress events per job

## Execution Model

`src/backtester/gui/services/backtest_service.py`:
- one heavy job at a time (single active job guard)
- async in-process orchestration using `asyncio.to_thread(run_pipeline, ...)`
- `start_run()` for single runs, `start_sweep()` for sequential sweep execution
- sweep runs are grouped by `sweep_group_id` for filtering in Compare tab
- progress callback maps stage updates into GUI job state
- final run summaries are persisted to SQLite

Progress stages shown in UI:
1. `convert`
2. `lean`
3. `parse`
4. `match`
5. `metrics`

## Default Config Behavior

`ConfigService.build_default_config()`:
- discovers prepared timeframes through `backtester.paths.FROZEN_DATASET_ROOT`
  - default preference is `bars/5m` when available
- period detection caps the eligibility year at the build horizon when present.
  Verify actual symbol coverage separately, especially with saved configurations.
- baseline tickers: `AAPL, TSLA, NVDA`
- data defaults include:
  - `source_layout=symbol_year`
  - `lean_feed_scope=full`
  - `split_adjustment_mode=none`
- execution defaults include:
  - `order_session_scope=rth_only`

## LEAN Runner Note

`src/backtester/engine/lean_runner.py` normalizes `runner.algorithm_file` so both work:
- `QM_MVP.py`
- `algorithm/QM_MVP.py`

Resulting LEAN config path:
- `/workspace/src/backtester/engine/algorithm/QM_MVP.py`

## Run Artifacts

Start with `run_config.json` and `run_manifest.json` in the run directory.
An early error or skip may leave no trades or metrics. For completed runs
compare `data_quality.json`, `lean_order_events_raw.json`, `lean_order_intents.json`,
`lean_fills_raw.json`, `open_lots.json`, `trades.json` and `metrics_summary.json`.
The manifest records the execution identity separately from the experiment ID.
Inspect `lean_runner.log` and `lean_runtime_debug.json` for execution evidence.

## Troubleshooting

### NiceGUI or Pydantic import errors

Check the active project interpreter and its dependencies as described in AGENTS.md.

### Docker unavailable

- Design checks the Linux engine on page load. Reload after starting Docker.
- In `runner.mode=auto`, runs can end as skipped when Docker is unavailable.

### No results in Results tab

- Check `outputs/gui_state.db` has run records.
- Verify `run_manifest.json` and `metrics_summary.json` exist in run directory.

### LEAN algorithm not found

- Verify `runner.algorithm_file` is either `QM_MVP.py` or `algorithm/QM_MVP.py`.

## Test Coverage

- `tests/gui/test_state.py`
  - SQLite CRUD, in-memory job registry, sweep group persistence and queries
- `tests/gui/test_config_service.py`
  - default config, YAML round-trip, validation failure path
- `tests/gui/test_backtest_service.py`
  - async run lifecycle, single-job guard, error propagation, sweep execution
- `tests/engine/test_lean_runner_algorithm_path.py`
  - algorithm path normalization regression coverage
- `tests/test_comparison.py`
  - trader score computation, clamping, zero-trade penalty, run ranking

## Portfolio comparison

The Compare page uses `compare_runs` in `src/backtester/analysis/comparison.py`.
The default metric is total return over the configured period. Only verified,
compatible runs are eligible. Technical validation fixtures remain restricted.
The historical Trader Score functions support old clients only.

See [rules](Docs/Strategieregeln-v3.md) and [validation](Docs/Sanierungsstand.md).
