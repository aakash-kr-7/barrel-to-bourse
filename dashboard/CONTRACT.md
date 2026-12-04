# Dashboard data contract

This file defines every file the dashboard reads, what it is built from and the rules that hold across files. The JSON Schemas in `schema/` are the machine form of this contract: `schema/build_schemas.py` generates them, and `schema/files.json` lists each data file with its schema. If this document and a schema disagree, the schema wins and this document has a bug.

The exporter, `crn dashboard export`, arrives in P05 as `src/crn/export/dashboard_data.py`. It maps result tables to these files mechanically. It makes no statistical choice and it never computes a statistic; every value comes from a result table or `facts.json`. The only arithmetic it may do is reshaping (pivoting, rounding chart arrays to 6 dp) and the identity checks in §4.

Decisions: [D-009] single-file build, [D-079] stack, [D-080] this contract, [D-081] the two modes, [D-083] minimum-n guards, [D-085] licence treatment of the built file, [D-086] lead-lag variants, [D-088] aggregate-only shock-type export.

## 1. Where the data lives and how it gets into the page

| Source | Directory | Chosen by | Banner |
|---|---|---|---|
| Real results (P05 export) | `build/dashboard_data/` | `CRN_DASHBOARD_DATA` unset or `real` | `UNFROZEN` until `facts.lock.json` exists |
| Synthetic fixture | `dashboard/fixtures/out/` | `CRN_DASHBOARD_DATA=fixture` | red `FIXTURE — NOT REAL DATA` |
| Any other directory (QA only) | that path | `CRN_DASHBOARD_DATA=<path>` | from its `meta.json` |

- `scripts/data_dir.mjs` resolves the directory. There is no fallback: if the real directory is missing, the build fails and says how to fix it. A fixture build can never pass for a real one.
- At build time, `vite.config.ts` reads every file in `schema/files.json` into the virtual module `virtual:crn-data`. The app reads it through `src/data/bundle.ts` only. Nothing is fetched at runtime (invariant 12).
- `npm run build` runs `scripts/validate_data.mjs` first. That script checks the schemas and the §4 rules, and a failure stops the build.

Commands (PowerShell, repository root):

```powershell
uv run crn dashboard fixture            # regenerate dashboard/fixtures/out
uv run crn dashboard validate --fixture # or without --fixture for build/dashboard_data
uv run crn dashboard build --fixture    # single file on the fixture
uv run crn dashboard build              # single file on the real export
```

## 2. Conventions that apply to every file

1. **`_meta` block.** Every file except `facts.json` and `facts.lock.json` starts with `_meta = {schema, source_tables, placeholder, fixture, notes}`.
   - `schema` is `"<name>/1"`.
   - `source_tables` lists the repository paths the file was built from, so the provenance trail is readable in the file itself.
   - `placeholder: true` means the input does not exist yet. For example, the decision files before P07 and `events.json` before P08 are exported schema-valid with empty arrays, and their names are listed in `meta.placeholders`.
2. **Dates** are ISO strings `YYYY-MM-DD`. Every time series is column-oriented: one `dates` array, and one array per column of the same length.
3. **Missing values are `null`.** JSON has no NaN, and a NaN or Infinity anywhere is a schema failure.
4. **Precision.**
   - `returns_daily.json` and `levels_daily.json` carry full double precision (Python `json` repr), because the explore engine must reproduce Python to 1e-9.
   - Chart-only arrays (rolling bands, rolling betas, paths) may be rounded to 6 dp.
   - Point estimates stay at full precision.
5. **Two classes of number** [D-080]:
   - **Reading numbers.** Any number a person reads as text: KPI values, headline, prose, chips, table cells in a section body, heatmap cell labels. A reading number is a fact. Its record carries `fact_id`, and the UI renders `Fact.display` verbatim inside an element with `data-fact-id`. A fact's interval is rendered from `ci_low`/`ci_high` with the fact's own kind formatter (`src/format/facts.ts`), marked `data-fact-part="ci"`.
   - **Chart data.** Bar heights, line points, band edges, tooltip values and the data-table alternative of a chart. These come from the result arrays, live inside a container marked `data-chart-data="<file>#<path>"`, and are excluded from `crn verify numcheck` (QA_SPEC.md §4).
   - A tooltip may repeat a reading number only through its fact.
6. **`fact_id` on records.** Every record that may become a reading number carries `fact_id` (or `null` when no fact exists). The UI never builds a fact ID from strings. The exporter copies the ID that P05 or P07 registered for that row. Fact IDs name the TRI series (`n50_tri`, `n500_tri`), as `docs/engine_api.md` requires. Display series IDs in this contract are the short forms `brent_usd, brent_inr, usdinr, n50, n500`.
7. **Narrative text** (`narrative.json`) carries fact values as check-mode sentinels `⟦F:<fact id>⟧<display>⟦/F⟧`, the syntax of `crn.templating`. The UI turns each one into `<span class="fact" data-fact-id>`, and refuses to render if the display text differs from `facts.json`.
8. **Sign wording.** Any file that labels USD/INR uses `meta.fx_sign_phrase` verbatim: "USD/INR is INR per 1 USD; a positive return means the rupee weakens."

## 3. Files

### 3.1 `facts.json`, `facts.lock.json`, `meta.json`

| File | Built from | Mapping |
|---|---|---|
| `facts.json` | `build/facts/facts.json` | Byte-for-byte copy. `meta.facts_sha256` is the sha256 of these bytes. |
| `facts.lock.json` | `build/facts/facts.lock.json` | Copy when it exists (after `crn facts finalize` at H3); absent before. Optional in `files.json`. |
| `meta.json` | `build/facts/facts.json`, `build/facts/facts.lock.json`, `build/results/cutoffs.json`, `config/sources.yaml`, `config/study.yaml`, `crn.gitinfo` | See below. |

`meta.json` fields:
- `title`: the dashboard title.
- `data_source`: `real` | `fixture`.
- `watermark`: null when real.
- `frozen`: `facts.lock.json` exists **and** its sha256 equals sha256(facts.json).
- `facts_sha256`, `facts_lock` (the lock copy or null), `n_facts`.
- `build_time_ist`: ISO time with +05:30 from `crn.logging_utils.now_ist_iso`.
- `git_commit` (`crn.gitinfo.head_commit()`), `git_dirty`.
- `analysis_start`, `dev_end`, `holdout_start`: from study.yaml.
- `analytical_cutoff`: from cutoffs.json. `cutoff_fact_id` is `data.analytical_cutoff.daily.core`.
- `native_latest[]`: one row per series in cutoffs.json `native_latest`, with `fact_id = data.native_latest.daily.<series>`.
- `sources[]`: one row per core series (brent_usd, usdinr, n50, n500, brent_inr derived) from sources.yaml: publisher, source ID, URL, timestamp note, unit, licence note, R-IDs.
- `licence_notes[]`: from LICENSING.md, one sentence per publisher.
- `placeholders[]`: data files exported as placeholders.
- `fx_sign_phrase`: constant.
- `annual_caveat`: from the annual facts (`q1.corr.annual_fy.*` n and critical r). Example: "n = 10 years; |r| must exceed 0.63 to be significant at 5%" (invariant 10).

### 3.2 `returns_daily.json` and `levels_daily.json`

| File | Built from | Rows | Columns |
|---|---|---|---|
| `returns_daily.json` | `data/final/dataset_daily.parquet` (in_sample rows) + `build/results/regimes/flags.parquet` | every aligned in-sample date, 2016-04-01 … cutoff | `r_brent_usd ← r_brent_usd`, `r_brent_inr ← r_brent_inr`, `r_usdinr ← r_usdinr`, `r_n50 ← r_n50_tri`, `r_n500 ← r_n500_tri` (no nulls); `r_n50_overnight/intraday`, `r_n500_overnight/intraday ← r_*_overnight/intraday` (null where `*_open_valid` is false); `regime_oil_trend` (+1 rising, −1 falling), `regime_fx_trend` (+1 rupee weakening, −1 strengthening), `regime_vol` (1 high, 0 low), `regime_shock_type` (null on every exported date). Other regime columns are null where undefined |
| `levels_daily.json` | `data/final/dataset_daily.parquet` | the seed date 2016-03-31 plus every in-sample date | `brent_usd`, `brent_inr`, `usdinr`, `n50_tri`, `n500_tri`, `n50_pri`, `n500_pri` with their units |

`regimes/flags.parquet` is the point-in-time regime-flag table P05 writes with `crn.stats.regimes` (one row per aligned date). It carries the oil trend, rupee trend and volatility flags. Daily shock-type labels and shares stay under `data/final/local/` and outside the submission package [D-058, D-088]. Retain `regime_shock_type` as an all-null column for schema compatibility. Add the note “Daily shock-type data is unavailable. See Regimes for bucket-level results.” to `returns_daily.json` metadata. Disable the shock-type filter in explore mode and keep the bucket aggregates in `results/regimes.json`.

### 3.3 `results/*.json`

Source tables are the P05, P07 and P08 outputs named in their pass prompts. Where a prompt left a file name open, the name below is binding on that pass.

| File | Built from (table: columns) | Shape |
|---|---|---|
| `results/q1_corr.json` | `build/results/q1/corr_long.parquet`: frequency, method, x, y, r, ci_lo, ci_hi, ci_method, n, sig, low_power, r_crit, fact_id | `frequencies.<daily\|weekly\|monthly\|annual_fy\|annual_cy>` with `n_periods`, `low_power`, `r_crit`, `caveat`, and 10 `cells` (each unordered pair once, x before y in the order brent_usd, brent_inr, usdinr, n50, n500). Cell fields: `r, ci_lo, ci_hi` from method=pearson with ci_method=fisher; `boot_lo/boot_hi` from method=pearson with ci_method=bootstrap (null for annual); `spearman` from method=spearman; `n`, `sig`, `fact_id` of the Pearson fact. |
| `results/q2_rolling.json` | `build/results/q2/rolling.parquet`: pair, window, date, rho, lo, hi | `dates` = returns_daily dates; `series[]` per (pair, window ∈ {60, 180}) for the seven key pairs: brent_usd–n50, brent_usd–n500, brent_inr–n50, brent_inr–n500, usdinr–n50, usdinr–n500, brent_usd–usdinr. Null until the window is full. |
| `results/q2_kpi.json` | `build/results/q2/kpi_corr60.parquet` + facts `kpi.corr60.*` | per pair: latest (with Fisher CI), historical mean, median, P10, P90, min, max, percentile rank of the latest, share of windows positive, sign regimes ≥ 60 sessions. Each is an estimate with `fact_id`. |
| `results/q2_anomalies.json` | `build/results/q2/anomalies.parquet`: pair, window, start, end, peak_date, peak_value, reference_mean, z_score, false_alarm_rate_calibrated | one row per flagged window; `anomaly_id` = `A` + 2-digit order by start date; `threshold`, `false_alarm_rate` from the protocol facts. |
| `results/q3_leadlag.json` | `build/results/q3/leadlag.parquet`: x, y, freq, k, rho, band_pointwise_lo/hi, band_maxstat, n | one curve per (x ∈ {brent_usd, brent_inr, usdinr}, y ∈ {n50, n500}, freq): daily k = −20…+20, weekly k = −8…+8. `y_return`: `close_to_close` (TRI) for every curve, plus `open_to_close` for daily curves, with y = `r_<index>_intraday`, which has no gaps in sample [D-086]. The exporter must assert that every input passed to `crn.stats.leadlag` is gap-free (never the overnight or USD-broad columns; AIERR-022, FIX-LOOP-002). `fact_ids` maps k → fact for k ∈ {−1, 0, +1}. `maxstat_band` is the family-wise half-width. |
| `results/q3_tz_split.json` | `build/results/q3/tz_split.parquet` | rows `test=tz_split`: y ∈ {n50, n500} × component ∈ {overnight, intraday} × x ∈ {brent_usd, usdinr}, HAC beta, se, CI, n, r2, fact_id. Rows `test=fx_lag_minus1`: equity on t vs FBIL on t+1. |
| `results/q5_models.json` | `build/results/q5/models.parquet`, `q5/tests.parquet`, `q5/oos_r2.parquet` | `models[]` per (y, freq ∈ {daily, weekly, monthly}, spec ∈ {brent_usd_only, brent_inr_only, usdinr_only, two_factor}): coefficients with HAC CI and fact_id, r2, adj_r2, aic, bic, oos_r2 (estimates), n. `tests[]`: wald_equal_betas (stat, p), f_nested, lr_nested. Facts named per engine_api.md (`q5.beta.daily.n500_tri.usdinr_two_factor`, `q5.wald_p.<freq>.n500_tri.two_factor`, `q5.aic.<freq>.n500_tri.<spec>`). |
| `results/q5_variance.json` | `build/results/q5/variance_anatomy.parquet` | daily var(Brent-USD), var(USD/INR), cov, var(Brent-INR), ratio, FX share, oil share, corr(Brent-INR, Brent-USD), all estimates with fact_id. |
| `results/q5_rolling_betas.json` | `build/results/q5/rolling_betas.parquet`: y, factor, date, beta, lo, hi | 252-session two-factor betas on the returns_daily dates. |
| `results/q4_spread.json` | `build/results/q4/betas.parquet`, `q4/spread_diff_boot.parquet`, `q4/spread_corr.parquet`, `q4/rolling_spread_betas.parquet`, `q4/sector_weights.parquet` | two-factor betas of n50, n500 and the spread r500 − r50; the joint-date bootstrap β500 − β50 (`q4.beta_diff.daily.n500_minus_n50.<factor>`); spread correlations at every frequency; the 180-session rolling spread betas; the sector context from the 30 Nov 2026 factsheets (`context.sector_weight.*`). |
| `results/regimes.json` | `build/results/regimes/regime_stats.parquet`, `regimes/diff_tests.parquet`, `regimes/h3.parquet`, `regimes/h6.parquet` | `splits[]` (oil_trend, fx_trend, vol, shock_type), each with two states and rows per (state, pair): n, raw ρ, Forbes–Rigobon ρ, HAC β, all with CI and fact_id; `diff_tests[]` per pair for ρ and β. `h3`: demand vs supply correlation and the difference (`h3.corr.*`, `h3.corr_diff.*`). `h6`: CY2022 vs CY2026 (to cutoff) betas and `h6.abs_beta_diff.*`. |
| `results/controls.json` | `build/results/controls/controls.parquet` | per pair: raw and partial correlation (controls ΔVIX t and t−1, Δlog USD broad), raw and controlled beta, survival ratio. |
| `results/robustness.json` | `build/results/robustness/robustness_matrix.parquet` + facts `robust.*` | one row per (statistic × variant): base, value, delta, same_sign, within_ci; `summary[]` per statistic with `n_variants`, `n_same_sign`. |
| `results/hypotheses.json` | `build/results/hypotheses.parquet` | H1–H6: claim, status (supported / not_supported / inconclusive / pending_P07), confirmatory or descriptive, fact IDs used. |
| `results/decision_shock.json` | `build/results/decision/holdout/shock_study.json` + `holdout/local/episodes_primary.csv` + facts `decision.holdout.*` | `status=complete` after P07; placeholder before. `summary[]` per (trigger, index ∈ {n50, n500, n500_minus_n50}) with trigger days, episodes, P(loss) after trigger and at baseline, risk difference (pp), risk ratio. `gate[]` one row per key of `gate.conditions` (G1_min_episodes … G6_loyo) with its deciding value from `gate.values` and pass flag. `gate_status.value` = `gate.outcome`, fact `decision.holdout.gate_code.n500.primary`. `events[]` from episodes_primary.csv. `per_year[]` from `gate.values.rd_loyo`. `robustness[]` from rd_q90 and rd_q975. |
| `results/decision_hedge.json` | `build/results/decision/holdout/hedge.json` (portfolios.n500_tri) + facts `decision.holdout.hedge_*` | `metrics[]` per strategy U, S, B, C from `metrics.base`; `diffs[]` from `diffs.cvar_C_minus_S`, `cvar_C_minus_U`, `vol_*`; `confirmatory.answer` from `verdict_c_vs_s`; `cost_sensitivity[]` from metrics low, base and high. `paths` and `hedge_ratio` are filled only if P07 writes them; otherwise they are empty arrays and the file is listed in `meta.placeholders` with note "paths not exported". |
| `results/decision_model.json` | `build/results/decision/holdout/downside_model.json` (n500) | `metrics[]` per model (logit, vol_only, climatology) from `evaluations.holdout.estimates`; `bss[]`; `verdict.value`; `calibration[]` from `evaluations.holdout.calibration`; `coefficients[]` from `coefficients`. `path` is filled only if P07 writes the out-of-sample probability path. |
| `results/decision_replay.json` | `build/results/decision/holdout/replay.json` + `holdout/local/replay_timeline.csv` | `episode` from `selected`; `timeline[]` with the four clocks (Brent close t; FBIL fix t+1 about 12:00–13:00 IST; NSE open t+1 09:15 IST; sessions t+1…t+5 at 15:30 IST); `path` realised cumulative N50 and N500 returns over sessions 0…5, with baseline quantiles p05, p25, p50, p75, p95 of the same-timing outcome on non-trigger days when the producer supplies those paths. Otherwise the path arrays are empty and the file carries an availability note. |
| `results/decision_costs.json` | `build/results/decision/cost_table.parquet` (P07 step 8), `docs/costs_and_regulation.md` | one row per instrument: round-trip cost at base assumptions (fact `context.cost.*`), constraint, domestic vs FPI applicability, source. |
| `results/data_audit.json` | `data/final/calendar_audit_summary.csv`, `data/final/outlier_log.csv`, `data/final/source_gap_explanations.csv`, `data/final/data_dictionary.csv`, P02 facts `data.*` | calendar by year with the total row; exclusion reasons with counts (facts); outlier rows and statuses; SOURCE_GAP explained and candidate counts; identity max |residual|; the full data dictionary. |

### 3.4 `events.json`, `narrative.json`, `parity_cases.json`

| File | Built from | Mapping |
|---|---|---|
| `events.json` | `build/results/events_display.json` (P08) | Accepted and modified-then-accepted events only. Each event: label ≤ 60 characters, category, source URL, source grade A, B or C (C labelled as context), coincident `window_id`. `selection_rule` is the D-entry text P08 records. Placeholder with an empty list before P08. |
| `narrative.json` | `docs/headline.md` (P09), `docs/commentary.md` (P10), `docs/limitations.md`, `docs/methodology.md`, `docs/ai_usage_note.md`, `docs/event_log.csv` | The exporter renders each doc in check mode (`crn.templating.render_string(..., check_mode=True)`), so every fact keeps its sentinel. It then splits the markdown into blocks: `## x` → `{type:h, level:2}`, paragraphs → `p`, `-` lists → `ul`, `1.` lists → `ol`, pipe tables → `table`. Inline markdown is reduced to plain text (no HTML). `headline` comes from YAML front matter in headline.md: branch, sentence, key_fact_id, action (ACT, REVIEW, MONITOR, NO-ACTION; PENDING before H3), action_sentence, confidence_line. `playbook` is the commentary's playbook table. `event_log` holds the columns event_id, proposed_date, proposed_title, category, status, change_or_rejection_reason, verifier. |
| `parity_cases.json` | computed by the exporter with numpy on the exported returns and levels, using the same definitions as the fixture generator (`fixtures/make_fixture.py`, function `parity_case`) and `crn.align.resample.resample` for weekly and monthly | About 20 cases: the four core pairs on the full sample; each preset; weekly and monthly; and tiny selections of exactly 5, 20, 30 and 59 sessions. Each case holds n, Pearson, Spearman, the Fisher CI, the OLS beta (one factor, and two factors where `ols_beta2` is set), ρ(k) for k ∈ {−1, 0, +1}, the last rolling-60 value, and `expect_insufficient`. Tolerance 1e-9. |

## 4. Cross-file rules (checked by `scripts/validate_data.mjs`)

1. Every file in `files.json` exists, except the optional `facts.lock.json`, and validates against its schema.
2. Every `fact_id`, `key_fact_id`, `cutoff_fact_id`, `fact_ids` and `ci_fact_ids` value exists in `facts.json`. Every sentinel's text equals its fact's `display`.
3. `levels_daily` has exactly one more date than `returns_daily` (the seed), with the same dates after it. Every core return equals `100 ln(L_t / L_{t−1})` of its level column within 1e-9. The Brent-INR identity holds within 1e-9.
4. `returns_daily` starts on or after `analysis_start` and ends on `analytical_cutoff`.
5. Every column array has the length of its `dates`.
6. `meta.facts_sha256` = sha256(facts.json); `meta.n_facts` = the number of facts; a lock, when present, carries the same hash; `frozen` implies a lock exists.
7. `_meta.fixture` agrees with `meta.data_source` in every file, and `watermark` is set exactly when the data is a fixture.
8. The total size of the data directory is at most **6 MB**. The fixture is 2.84 MB. The largest real contributors are expected to be q2_rolling (about 0.8 MB) and returns_daily (about 0.45 MB).

P05 adds one exporter-side check that the node validator cannot do: the weekly and monthly frames that `src/engine/series.ts` produces from `levels_daily` must equal the `in_sample` rows of `data/final/dataset_weekly.csv` and `dataset_monthly.csv` (the parity cases cover this numerically).

## 5. Budgets

- Data directory ≤ 6 MB uncompressed.
- `dist/index.html` ≤ 8 MB, enforced by `scripts/check_single_file.mjs`.
- First render < 1.5 s, measured by QA_SPEC.md §5.

## 6. Licence treatment of the built file [D-085]

`returns_daily.json`, `levels_daily.json` and therefore `dist/index.html` contain row-level values derived from NSE, FBIL and EIA data. LICENSING.md says mixed tables inherit the restrictions of their inputs. Therefore:
- `dashboard/dist/` is git-ignored.
- The real build is distributed only inside the private evaluator package (`config/package.yaml`).
- The fixture build is synthetic and may be shared freely.
- `.gitignore` gained `/dashboard/dist/` and `/build/dashboard_data/` in P04 (appended rules, CR-P04-02). Note that the line "dashboard/dist/ is NOT ignored" earlier in .gitignore predates this decision and is now overridden by the appended rule.
- P05 must check the same for any of its own row-level result tables under `build/results/` (for example q2 rolling series) before committing them; D-039 is the precedent.
