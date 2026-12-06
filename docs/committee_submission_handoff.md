# Committee submission handoff: Brent increment study

Working record, 2026-12-06 IST, branch `v2-interactive`. It is not evaluator material. Exclude it from the next ZIP, since `docs/**` is packaged. Nothing was pushed or shared. Frozen protocol, sealed outputs, ledgers and the released ZIP are unchanged. `CRN_UNSEAL` was never set, and the holdout guard was not used. The previous pass's inventory is in `reference/v2_provenance/evidence_inventory.md`.

## Question and answer

Does a Brent jump add useful Indian equity downside information once the rupee move and recent equity volatility are known, and would switching between Nifty 50 and Nifty 500 change the response?

- **Answer:** no demonstrated increment, with too few episodes to rule one out. Dual stress (Brent and rupee jump together) versus rupee-only stress, Nifty 500 next-week loss risk: +0.5 pp (−18.5 to +22.1). Nifty 50: +10.6 pp (−10.5 to +33.3). Paired Nifty 500 minus Nifty 50: −10.1 pp (−25.3 to −0.9).
- **Primary test:** failed the contract's coverage rule (14 dual-stress episodes, against 15 required) and its precision rule (±20.3 pp, against ±10). Result: `exploratory_fallback`.
- **Fallback:** the rupee term carries the information that the blended INR oil price hides. The Brent term includes zero. Frozen tests found no shock effect, a worse switched hedge, and no skill beyond volatility.
- **Decision:** keep the allocation and the existing rupee-led monitoring. Add no Brent trigger, make no index switch, and promote no hedge. The full reasoning and counterargument are in [brent_increment_decision.md](brent_increment_decision.md).

## Inputs

| Input | SHA-256 (prefix) | Note |
|---|---|---|
| `data/final/dataset_daily.parquet` / `.csv` | `70dd8b60` / `868b799e` | Aligned panel; triggers |
| `data/final/dataset_daily_native_nse.parquet` | `e308993d` | Native NSE outcomes and volatility |
| `data/final/crude_rupee_nifty_dataset.xlsx` | `1a393a8f` | Workbook and dictionary (audited in the previous pass) |
| `data/raw/manifest.csv` | `94003cec` | Raw trace |
| `build/facts/facts.json` | `19a2f818` | Q4/Q5 and frozen decision facts used by the fallback |
| `build/results/decision/{development,holdout}/shock_study.json` | unchanged | Released frozen secondary triggers, read before the contract (disclosed in it) |
| `data/interim/local/clock_evidence/` (local, ignored, package-excluded) | `55a38b4e` ALFRED page, `a7d3acb2` 811 vintage dates, `45ce41fe` EIA page | Fetched 2026-12-06 for publication clocks. No FRED payload is stored. |

## Outputs

| Output | SHA-256 | Note |
|---|---|---|
| [`analysis_contracts/brent_increment_v1.yaml`](analysis_contracts/brent_increment_v1.yaml) | `5d072757e8a2e409dcc3dc84421bad2b022d9e5e1229acbf015ae8ff98d68277` | Committed `85d9a4c` (timestamp fix `7c70a01`) before any new outcome table; pinned in code |
| `src/crn/analysis/brent_increment.py` | `039ff40b…f4a7ff` | Executable analysis. `python -m crn.analysis.brent_increment [out_dir]` |
| `tests/unit/test_brent_increment.py` | `5d87f157…26ef180` | 15 unit checks |
| `build/results/brent_increment/evidence.json` (ignored; private package) | `ca0bf71fcc6a12703ebfc4f2b5fcb702a1c2ac821b0518f25e445ff2ed861ef3` | Machine-readable record: coverage, cutoff, clocks, estimates, fallback, `chart_rows` |
| [`analysis_contracts/recompute_brent_increment_v1.py`](analysis_contracts/recompute_brent_increment_v1.py) | `acb6b9e9…5499b8` | Independent recompute (stdlib plus pyarrow; no `crn`) |
| [`analysis_contracts/brent_increment_chart.vl.json`](analysis_contracts/brent_increment_chart.vl.json) | `466a22d6…95e24960` | One Vega-Lite forest-plot spec reading `chart_rows` |
| [`brent_increment_decision.md`](brent_increment_decision.md) | `75a91530…f46f53` | Decision, why it won, counterargument, clocks, sources |
| `.gitignore` | edited | Appended `/build/results/brent_increment/` (aggregates of restricted series) |

## Commands and receipts

| Command (from the v2 root) | Receipt |
|---|---|
| `.venv/Scripts/python.exe -m pytest -q tests/unit/test_brent_increment.py` | 15 passed |
| `.venv/Scripts/python.exe -m pytest tests/unit -q` | 276 passed, 0 failed, 0 skipped (96 s) |
| `ruff check src tests app.py`; `ruff format --check` and `mypy` on the new module | Clean |
| `python -m crn.analysis.brent_increment build/results/brent_increment`, then the same into a scratch folder | Both `ca0bf71f…61ef3`; byte-identical (seed 20261204, 5,000 reps) |
| `python -I docs/analysis_contracts/recompute_brent_increment_v1.py` | MATCH: thresholds, all four cells' days and losses, both risk differences and the paired point |
| Trace of 2016-11-15 (first dual-stress day) | EIA workbook row 6598 = 44.15; RBI archive row 34 = 67.7173; NSE TRI rows 35: Nifty 50 10,935.99, Nifty 500 9,997.98. All four raw files match the manifest; log returns match the panel exactly. |
| Cutoff check | Common cutoff 2026-11-27 (USD/INR binding). Native latest: Brent 2026-12-01; Nifty 50 and 500 TRI 2026-12-03. Native NSE panel ends 2026-11-27; last eligible day 2026-11-19. |
| Development thresholds recomputed | Equal to frozen D-060 to 1e-9 (Brent 3.8529, USD/INR 0.5059) |
| Frozen-input hashes after the run | Workbook, CSV, both parquets, manifest, facts, seal, three ledgers, `methodology_frozen.md` and the v2 ZIP are unchanged |

## Implementation corrections after the first run (contract unchanged)

1. The `neither` baseline had been chained like trigger days, which turned 2,281 contiguous days into 8 "episodes". It now uses the frozen 5-day baseline blocks [D-061]. This affected context rows only; the primary numbers are identical across runs.
2. An uncontracted ±0.1 %/% "precise" band for the Brent beta was removed. The beta is now reported as an implied-move bound with the label "no demonstrated increment".
3. JSON rounding switched to 12 significant digits, so the Wald p-value of 6.9e-14 is no longer written as 0.

The first-run record (`125f5253…`) was superseded and not used.

## Evidence status and clocks

- **Exploratory throughout.** No data exist after the cutoff; 2016–23 built the protocol, and 2024–26 is seen (dual-stress days there: 5 days in 4 episodes, reported as a split, not as confirmation).
- **Clocks:**
  - The NSE outcome clock and the RBI/FBIL publication clock are proven.
  - The EIA Brent observation minute is unverified. Publication is weekly (EIA release 2026-12-02, next 2026-12-09; ALFRED shows 571 mostly-Wednesday vintages since December 2015).
  - Per-observation first release is not proven, because the ALFRED per-vintage CSV requests timed out. The daily next-open result is therefore a retrospective scenario.
  - The weekly lower-bound entry delays by a median of 4 sessions (90th percentile 6, maximum 11).

## Checks failed or skipped

- **Failed:** none. The primary test failed its own coverage and precision rules; that is a finding, not a check failure.
- **Skipped:**
  - Integration tests, dashboard tests and `crn verify numcheck`: no dashboard, brief or deck change.
  - The ALFRED per-vintage coverage download, which timed out twice; the fetch was stopped.
  - Kilian and Park (2009), which remains secondary only [R-016].

## Next pass needs

1. An owner decision. Record this study as a new D-entry (D-153), with R-entries for the RBI OPEC study, Kilian (2009), the EIA release page and ALFRED vintages. Append only, by owner instruction. This pass left the ledgers untouched.
2. The previous pass's open items are still open:
   - Owner approval for leading with the 2026 vs 2024–25 comparison instead of D-112.
   - The AI usage note does not cover the v2 AI Analyst.
   - Repackage the ZIP with the 38 `build/results/` traces and this new evidence, and exclude this handoff.
   - The D-054 row defect in `OWNERSHIP.md`.
   - Confirming owner-review statuses before release.
3. Presentation (only after item 1): one forest plot from the chart spec, with the decision text unchanged. Do not show the crisis-excluded estimate as a headline.
4. If per-observation EIA availability becomes provable (ALFRED vintage coverage), re-run only the contract's weekly sensitivity. Do not change thresholds or direction.
