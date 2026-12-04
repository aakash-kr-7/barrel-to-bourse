# Statistical engine and decision layer: API reference

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

Every function below is pure (no I/O unless stated), typed, seeded through an
explicit `seed` argument (pass `load_config().seed` plus the documented offset)
and tested in `tests/unit/test_stats_engine.py`, `tests/unit/test_decision.py`
and `tests/unit/test_decision_seal.py`. Section numbers refer to
`docs/methodology.md`. Inputs are log returns x 100 unless stated.

## Result types (`crn.stats._base`)

| Name | Description |
|---|---|
| `Estimate(point, ci_lo, ci_hi, n, method, extras)` | Frozen result. `ci_lo`/`ci_hi` are NaN when undefined. `excludes_zero` is True when the interval lies on one side of 0. `extras` holds p-values, block lengths, reps, seeds. |
| `as_float_array(x)`, `pairwise_complete(x, y)`, `percentile_ci(draws, level)` | Input and interval helpers. |

## Resampling (`crn.stats.bootstrap`) §c.1 [D-052]

| Function | Inputs → output | Used by |
|---|---|---|
| `pw_block_length(*series, minimum=1, maximum=None) -> int` | Politis-White stationary block length, max over series, ceiled, capped at n/4 | all bootstrap intervals |
| `stationary_indices(n, block, reps, rng) -> ndarray[reps, n]` | Stationary-bootstrap index matrix (geometric blocks, mean `block`, circular) | lead-lag, regimes, spread, hedge, downside |
| `block_indices(n_blocks, reps, rng)` | iid cluster labels | cluster bootstraps |

## Correlations (`crn.stats.corr`) §c.1 — Q1, Q2, annual tables

| Function | Inputs → output |
|---|---|
| `pearson(x, y)`, `spearman(x, y)` | float on finite equal-length arrays |
| `winsorize(x, lo=0.01, hi=0.99)` | clipped copy (robustness only) |
| `fisher_ci(r, n, level=0.95, k=0) -> (lo, hi)` | Fisher-z interval; `k` controls reduce the dof |
| `corr_ci(x, y, *, method="pearson"\|"spearman"\|"winsorized", ci="fisher"\|"bootstrap", level=0.95, reps=5000, seed=0, block=None, winsor=(0.01, 0.99)) -> Estimate` | Correlation with interval. Bootstrap uses arch `StationaryBootstrap` with the Politis-White length of the standardised cross-product. NaN rows dropped. |
| `corr_matrix(data: dict[str, array], method, level) -> dict[(a, b), Estimate]` | Fisher intervals for every pair (heatmap) |

## Regressions (`crn.stats.regress`) §c.2, §d — Q5, controls, rolling betas

| Function | Inputs → output |
|---|---|
| `nw_lags(n) -> int` | floor(4 (n/100)^(2/9)) [D-053] |
| `ols_hac(y: Series, X: DataFrame, *, lags=None, const=True, cov="hac") -> RegResult` | OLS + Newey-West covariance. `RegResult` has `params, se, pvalues, n, k, r2, adj_r2, aic, bic, ssr, hac_lags, cov, resid` and `.beta(name, level) -> Estimate`. `cov="classical"` is for tests. |
| `wald_equal(res, a, b) -> Estimate` | β_a − β_b with HAC interval; `extras["chi2"]`, `extras["p"]` |
| `nested_f_lr(restricted, unrestricted) -> dict` | q, F, F p, LR, LR p from SSRs (same rows) |
| `q5_specs(df, y, *, oil="r_brent_usd", fx="r_usdinr", inr="r_brent_inr", lags=None) -> Q5Result` | The four nested specs on identical rows; `.wald` (β_oil = β_fx), `.nested` (spec 2 vs 4), `.table()` (n, R², adj R², AIC, BIC per spec) |
| `rolling_betas(y, X, *, window=252, lags=None, level=0.95) -> DataFrame` | Rolling HAC betas with `<name>_lo/_hi`; row t uses rows t−window+1..t |

## Lead-lag (`crn.stats.leadlag`) §c.3 — Q3, H4 [D-054]

| Function | Inputs → output |
|---|---|
| `cross_corr(x, y, max_lag=20) -> Series` | ρ(k) = corr(x_t, y_{t+k}), index = lag |
| `leadlag_band(x, y, *, max_lag=20, reps=5000, seed=0, level=0.95, chunk=250, block_x=None, block_y=None) -> LeadLagResult` | `.rho`, `.pointwise_lo/.pointwise_hi`, `.max_band` (family-wise band on |ρ|), `.significant` (bool per lag), `n, reps, block_x, block_y` |

H4 facts: `q3.leadlag_maxabs.daily.<x>__n500_tri.lags_2_20` = max |ρ(k)| over k = 2..20 and `q3.leadlag_band.daily.<x>__n500_tri.max_stat` = `max_band`, for x in {brent_usd, usdinr}.

## Rolling correlation and anomalies (`crn.stats.rolling`) §c.4 — Q2 [D-055]

| Function | Inputs → output |
|---|---|
| `rolling_corr(x, y, window) -> Series` | full windows only |
| `fisher_band(r, n, level=0.95) -> DataFrame[rho, lo, hi]` | pointwise band |
| `anomaly_scores(roll, window, min_ref=250) -> Series` | point-in-time score (reference windows end ≤ t − window) |
| `anomaly_flags(scores, threshold) -> Series[bool]` | use `config.anomaly.calibrated.threshold` |
| `calibrate_threshold(x, y, *, window=60, min_ref=250, target_rate=0.01, sims=200, seed=0) -> AnomalyCalibration` | development calibration (already frozen in study.yaml) |

## Regimes (`crn.stats.regimes`) §c.5 — Q2, Q5 by regime, H1b [D-056, D-057]

| Function | Inputs → output |
|---|---|
| `trend_regime(r, window) -> Series(+1/−1/NaN)` | sign of trailing sum to t−1 |
| `realised_vol(r, window)`, `vol_regime(r, window) -> Series(1/0/NaN)` | high vs expanding median, both to t−1 |
| `regime_frame(df, *, oil, fx, equity, oil_trend_window=60, fx_trend_window=60, vol_window=20, demand_share=None) -> DataFrame` | all flags; `demand_share` from `shocktype.demand_share` (shifted to t−1 here) |
| `conditional_corr(x, y, mask, level) -> Estimate` | Fisher interval within a regime |
| `forbes_rigobon(rho_high, var_high, var_low) -> float` | sensitivity only |
| `regime_difference(x, y, in_a, *, stat="corr"\|"beta", reps=5000, seed=0, level=0.95, block=None) -> RegimeDiff` | `.in_a, .in_b, .diff (Estimate), .p_two_sided` |

## Shock type (`crn.stats.shocktype`) §g — H3 [D-058]

| Function | Inputs → output |
|---|---|
| `deadbands(r_oil, d_vix, q=0.20) -> DeadBands` | frozen values are in `config.shock_type.calibrated` |
| `classify(r_oil, d_vix, bands) -> Series["demand"\|"supply"\|"flat"]` | same-row inputs only |
| `demand_share(labels, window=60, min_classified=20) -> Series` | trailing share |

VIX is local-only: write labels and shares to local outputs; register only bucket aggregates.

## Simple estimators §d, §e, §f

| Function | Inputs → output | Analysis |
|---|---|---|
| `variance.brent_inr_anatomy(r_oil, r_fx, r_inr=None) -> VarianceAnatomy` | var/cov parts, `share_fx`, `share_oil`, `var_ratio_oil_to_fx`, `corr_inr_oil`, `identity_max_abs`, n | Q5 [D-076] |
| `partial.partial_corr(x, y, controls: DataFrame, level=0.95) -> Estimate` | residual correlation, Fisher dof n−3−k | controls, H1 defence [D-075] |
| `spread.spread_regression(r500, r50, factors, *, reps=5000, seed=0, level=0.95, lags=None) -> SpreadResult` | `.hac` (spread on factors), `.diff[factor]` (β500 − β50, joint-date bootstrap) | Q4, H5 [D-077] |
| `oos.oos_r2_expanding(y, X, *, min_train=252) -> Estimate` | expanding, monthly re-estimated OOS R² (no interval) | Q5 [D-078] |

## Decision layer (`crn.decision`) §h — confirmatory

All data access goes through `crn.decision.data.load(phase)` (wraps `crn.guard.load_for_decision`).

| Module / function | Purpose |
|---|---|
| `data.load(phase, *, final_dir=None, ctx=None, env=None, cfg=None, check_frozen=True) -> DecisionData` | Guarded loading. Holdout first checks the code hash and the decision-config hash against the seal. |
| `data.decision_config_hash(path=None)`, `data.frozen_input_problems(...)` | Hash of the decision sections of study.yaml; problems vs the seal |
| `data.load_local_vix(phase)` | local VIX through the guard (descriptive only) |
| `calibrate.compute(data, cfg)`, `calibrate.problems(cfg, computed)` | Development calibration and its comparison with the frozen values |
| `shock_study.native_outcomes(native, index, horizon)`, `eligible_days(...)`, `cluster_episodes(positions, max_gap)`, `shock_effect(elig, trig, losses, *, magnitude, max_gap, base_block, reps, seed, level) -> ShockEffect`, `robustness_points(...)`, `trigger_mask(...)`, `power_summary(...)` | Shock study §h.1 |
| `gate.evaluate_shock_gate(rd, n_episodes, robustness, gate_cfg) -> GateResult`, `gate.hedge_verdict(est)`, `gate.downside_verdict(est)`, `gate.LANGUAGE`, `gate.OUTCOME_CODES` | Gates and language |
| `hedge_oos.stress_state`, `state_at_sessions`, `legs`, `monthly_betas`, `target_positions`, `simulate`, `metrics`, `bootstrap_diffs`, `s_bar_from_dev`, `run_portfolio` | Hedge test §h.2 |
| `costs.SttSchedule.load()`, `.rate(dates)`, `costs.non_stt_rate(cfg, scenario)`, `costs.trade_costs(...)` | Dated STT plus the assumption block |
| `downside_model.build_features`, `build_target`, `model_frame`, `make_model`, `ts_folds`, `select_c`, `evaluate`, `calibration_table`, `brier`, `log_loss` | Downside model §h.3 |
| `replay.select_episode(episodes)`, `replay.replay_window(native, start, end)` | Replay §h.4 |
| `hypotheses.REQUIRED`, `hypotheses.score_all(facts)`, `hypotheses.views_from_store(store)` | H1-H6 scoring §j |
| `headline.choose(facts) -> Headline`, `headline.run(facts_path=None)` | Headline rule §h.5 |
| `runner.run_phase(phase, ...)` | Everything above for one phase; `crn decision --phase ...` |

## Fact-ID contract for the descriptive layer

The hypothesis scorer and the headline rule read these IDs; the analysis layer
must register them with these exact names (kind in brackets; every one with a
95% interval unless marked).

| Fact ID | Value |
|---|---|
| `h1.r2_diff.daily.n500_tri.fx_minus_oil` [statistic] | R²(USD/INR only) − R²(Brent-USD only), stationary-bootstrap CI (resample rows jointly; refit both specs per resample) |
| `h1.r2_diff_stress.daily.n500_tri.high_minus_low` [statistic] | the same gap in high-vol minus low-vol regime (`vol_regime`), bootstrap CI |
| `q5.wald_p.<daily\|weekly\|monthly>.n500_tri.two_factor` [pvalue, no CI] | `q5_specs(...).wald.extras["p"]` |
| `q5.aic.<freq>.n500_tri.two_factor`, `q5.aic.<freq>.n500_tri.brent_inr_only` [aic, no CI] | AIC of spec 4 and spec 2 |
| `q5.beta.daily.n500_tri.usdinr_two_factor` [beta] | β_fx of spec 4 with HAC CI (headline branch A) |
| `q1.corr.daily.brent_usd__n500_tri.pearson` [correlation] | full-sample Pearson (headline branch B) |
| `h3.corr.daily.brent_usd__n500_tri.demand`, `.supply` [correlation] | bucket correlations, Fisher CI |
| `h3.corr_diff.daily.brent_usd__n500_tri.demand_minus_supply` [statistic] | `regime_difference(..., stat="corr")` with in_a = demand days among classified days |
| `q3.leadlag_maxabs.daily.<x>__n500_tri.lags_2_20`, `q3.leadlag_band.daily.<x>__n500_tri.max_stat` [statistic, no CI] | H4 |
| `q4.beta_diff.daily.n500_minus_n50.<brent_usd\|usdinr>` [beta] | `spread_regression(...).diff` |
| `h6.abs_beta_diff.daily.n500_tri.brent_usd_2022_minus_2026` [statistic] | |β_oil,2022| − |β_oil,2026| from the two-factor spec on CY2022 and CY2026 (to the cutoff); CI from independent stationary bootstraps of the two years |
| `q2.rolling60_min.daily.brent_usd__n500_tri.full`, `q2.rolling60_max.daily.brent_usd__n500_tri.full` [correlation, no CI] | range of the 60-session rolling correlation (headline branch D) |

The holdout run registers `decision.holdout.*` itself, including
`decision.holdout.gate_code.n500.primary`, `decision.holdout.shock_rd.n500.primary`,
`decision.holdout.hedge_cvar_c_minus_s.n500_tri.base` and
`decision.holdout.hedge_var_reduction.n500_tri.b_vs_u`.
