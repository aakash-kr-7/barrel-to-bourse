# Frozen protocol: confirmatory decision tests

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

This document is the confirmatory subset of `docs/methodology.md`. Its SHA-256 is
recorded in `build_control/holdout_seal.json`; the decision code cannot read data
dated after the development end until the seal is signed off and this file is
unchanged. Any later change to this file, to the decision sections of
`config/study.yaml` or to `src/crn/stats/` and `src/crn/decision/` blocks the
holdout run.

## 0. Freeze record

| Item | Value |
|---|---|
| Development sample | 2016-04-01 to 2023-12-31 |
| Holdout | 2024-01-01 to the analytical cutoff (2026-11-27 in this data vintage) |
| Frozen on | 2026-12-04 (IST) |
| `config_hash()` of config/study.yaml (whole file, informational) | `bf3fe2a5c79eeddc54d2f6b0121bdb6522f64ccaae39ef126d7578b995c20207` |
| Decision-config hash (sections seed, sample, split, returns, bootstrap, regimes, shock_study, hedge, downside_model; enforced) | `606153c721d25a6868c510029f04238f18da3f997f3768f945dcf24c09708478` |
| `decision_code_sha256` (`crn verify code-hash`, src/crn/stats/ + src/crn/decision/, 26 files; enforced) | `d230540716c2e3184f76412f89550cf429c0d44c703aadee300ebe3787c81f7d` |
| Seed | 20261204, plus fixed offsets: shock 1, hedge 2, downside 3 |
| Bootstrap resamples | 5,000; 95% percentile intervals |

Every development-calibrated value below is stored in `config/study.yaml`
(`*.calibrated`). The holdout run recomputes each from development rows only
and stops if any differs by more than a relative 1e-9.

## 1. Confirmatory list

Exactly three confirmatory results, all on the holdout, all for Nifty 500:

1. **Shock study:** the evidence gate for the primary trigger (§2-§3).
2. **Hedge test:** 5-day CVaR of strategy C minus strategy S, net of base costs (§4).
3. **Downside model:** Brier skill score against the vol-only model (§5).

Everything else is descriptive.

## 2. Shock study

* **Trigger on aligned in-sample session t:** r_brent_inr(t) ≥ 3.877373182783749
  (development P95; log return x 100). Only this trigger is headline-eligible.
  Secondary, reported only: r_brent_usd ≥ 3.8529169205137896; r_usdinr ≥
  0.505947085991868 (rupee weakening); joint = both of those.
* **Robustness thresholds for the gate:** Brent-INR P90 = 2.653511137988331,
  P97.5 = 4.98089242297655.
* **Timing:** act no earlier than the NSE open of the next native session.
* **Outcome:** simple % return of the Nifty 500 price index from the open of
  native session t+1 to the close of native session t+5 (native NSE sessions as
  published, special sessions included); requires a valid open at t+1. Nifty 50
  is reported alongside.
* **Loss event:** outcome ≤ -2.0%. Secondary loss event: outcome ≤ the development
  10th percentile (Nifty 500 -2.403633584392544%, Nifty 50 -2.392451904899293%).
* **Eligible days:** aligned in-sample sessions from 2024-01-01 whose outcome
  window ends on or before the analytical cutoff, with a defined outcome for both
  indices. **Baseline:** eligible non-trigger days.
* **Effect:** risk difference RD = 100 x [P(loss | trigger) - P(loss | baseline)]
  in pp, and the risk ratio; paired Nifty 500 - Nifty 50 RD difference on
  identical dates.
* **Episodes:** sort trigger days by native session position; a new episode
  starts when the gap to the previous trigger exceeds 4 sessions.
* **Interval:** 5,000 draws; each draw resamples episodes with replacement (trigger
  side) and blocks of 5 consecutive baseline days with replacement (baseline
  side), independently; percentile 2.5/97.5. The same draws serve both indices.

## 3. Evidence gate and language

Conditions (primary trigger, Nifty 500, holdout):

| | Condition |
|---|---|
| G1 | number of episodes ≥ 15 |
| G2 | RD ≥ +10 pp |
| G3 | lower bound of the 95% interval of RD > 0 |
| G4 | RD > 0 with the trigger at P90 AND with the trigger at P97.5 |
| G5 | RD > 0 after removing the trigger days of the largest episode (most trigger days; ties: larger maximum magnitude, then earlier) |
| G6 | RD > 0 in every leave-one-calendar-year-out sample (years that contain a trigger) |

| Outcome | Rule | Code | Sentence |
|---|---|---|---|
| ACT | G1-G6 all hold | 3 | "Act: when the primary trigger fires, cut equity beta with Nifty futures at the next NSE open, sized by the walk-forward beta." |
| REVIEW | not ACT; G2 and G4 hold | 2 | "Review: the trigger marks a materially higher loss risk but the evidence is not strong enough for a mechanical rule; convene a review when it fires." |
| MONITOR | not ACT or REVIEW; RD > 0 | 1 | "Monitor: loss risk after triggers was higher in point terms only; no mechanical rebalancing." |
| NO-ACTION | RD ≤ 0 or undefined | 0 | "No action: trigger days were not followed by higher loss risk out of sample." |

**Expectation stated before the holdout is read.** Under stationarity the
holdout should hold about 34 trigger days in about 21 episodes (probability of at
least 15 episodes about 94%). With the development baseline loss rate of about
13%, the minimum detectable RD at 80% power is about 22 pp and the power at
+10 pp is about 18%. On the development sample the primary trigger's RD was
about +0.7 pp (interval about -8 to +8 pp). An ACT outcome is unlikely; a
MONITOR, REVIEW or NO-ACTION outcome will be reported as the finding, without
changing any rule.

## 4. Walk-forward hedge test

* Portfolio Nifty 500 TRI (confirmatory; Nifty 50 TRI reported), NAV 1, native
  NSE sessions. Hedge: Nifty 50 futures proxied by the Nifty 50 price index
  (overnight = open(t)/close(t-1) - 1, intraday = close(t)/open(t) - 1).
* β_m at each month-end m = cov/var of daily simple portfolio and proxy returns
  over the 252 native sessions ending the session before m's last session; used
  from the first open of month m+1.
* Stress state for session t, read at the last aligned date d < t: ON if the sum
  of r_usdinr over the 20 aligned sessions ending d ≥ 2.150718651675957
  (development P90) OR r_brent_inr ≥ 3.877373182783749 on any of the 5 aligned
  sessions ending d.
* Strategies (h = short notional / NAV): U h = 0; B h = β_m; C h = 1.0 x β_m when
  ON, else 0; S h = 0.25695595604392285 (Nifty 500 TRI; 0.2620367725118902 for
  Nifty 50 TRI), the development mean of C's h (equal average notional).
  A target changes at the open of t; with no valid open the previous position is kept.
* Daily hedged return: R_port(t) - [h(t-1) x overnight(t) + h(t) x intraday(t)].
* Costs per session: futures rolled at the first session of each calendar month
  (sold = new h, bought = old h); otherwise sold = max(h(t) - h(t-1), 0) and
  bought = max(h(t-1) - h(t), 0). Cost = STT(trade date, index future sell) x
  sold + 2.5 bp x (sold + bought) (base assumption; 1.0 and 5.0 bp reported).
* CVaR: over the overlapping 5-session compounded net returns of the holdout
  sessions, the mean of the worst ceil(0.05 x m), sign flipped, in %.
* Interval: 5,000 stationary-bootstrap resamples of holdout sessions (mean block
  10), all strategies resampled jointly; percentile interval of
  CVaR(C) - CVaR(S).
* **Verdict:** supported if the interval's upper bound < 0; not supported if the
  point estimate ≥ 0; inconclusive otherwise.

## 5. Downside-risk model

* Target: 1{Nifty 500 PRI open(t+1) → close(t+5) simple return ≤ -2%} on eligible
  aligned in-sample sessions (same eligibility as §2).
* Features at t: sums of r_brent_usd and r_usdinr over the last 1, 5 and 20
  aligned sessions; the standard deviation of the last 20 native daily Nifty 500
  TRI returns. No VIX-based input and no broad-dollar input.
* Model: logistic regression with L2 penalty on standardised features,
  C = 0.001 (chosen by expanding-window CV inside development: 5 folds after the
  first 40% of rows, a 5-session gap, mean log loss, ties to the smaller C).
  Vol-only baseline: logistic regression on the volatility feature, C = 0.001
  (same procedure). Climatology: 0.13460490463215258 (development base rate).
  All fitted once on all eligible development rows.
* Holdout metrics: Brier, BSS vs climatology, BSS vs vol-only, log loss, AUC, a
  10-bin equal-count calibration table; intervals from 5,000 stationary-bootstrap
  resamples (mean block 10) of holdout rows.
* **Success:** BSS vs the vol-only model > 0 AND its lower 95% bound > 0.
  Otherwise the result is "no incremental skill". (Development reference: the
  out-of-fold BSS vs vol-only was slightly negative.)

## 6. Decision replay

Replay the holdout primary-trigger episode with the largest single-day
r_brent_inr; ties go to the earlier episode. Outcomes play no part in the choice.

## 7. Headline rule

Inputs are named facts. H1, H2, H3 are scored by §8. Gate code:
`decision.holdout.gate_code.n500.primary`. Hedge test:
`decision.holdout.hedge_cvar_c_minus_s.n500_tri.base` (verdict rule of §4).
The first matching branch wins.

| Branch | Condition | Template |
|---|---|---|
| A | H1 supported AND H2 supported | "It's the rupee, not crude: a 1% rupee fall coincided with a [q5.beta.daily.n500_tri.usdinr_two_factor]% Nifty 500 move (95% CI shown with the fact); crude's effect changes sign with the type of shock, so [action]." |
| B | H3 supported | "The average crude-Nifty correlation of [q1.corr.daily.brent_usd__n500_tri.pearson] hides two opposite regimes: [h3.corr.daily.brent_usd__n500_tri.demand] in demand-led moves and [h3.corr.daily.brent_usd__n500_tri.supply] in supply shocks. Classify the shock before you hedge; [action]." |
| C | gate = ACT OR hedge supported | "A rupee-priced crude shock raised the chance of a 2% Nifty 500 loss over the next week by [decision.holdout.shock_rd.n500.primary] out of sample; act on the trigger with Nifty futures." |
| D | otherwise | "Correlations are real but unstable: the 60-day crude-Nifty correlation has ranged from [q2.rolling60_min.daily.brent_usd__n500_tri.full] to [q2.rolling60_max.daily.brent_usd__n500_tri.full], and a beta hedge cut variance by [decision.holdout.hedge_var_reduction.n500_tri.b_vs_u] out of sample. Monitor; don't mechanically rebalance." |

[action] in A and B: if gate = ACT or the hedge test is supported → "hedge
rupee-led drawdowns with Nifty futures when the stress signal fires, not oil
headlines"; else if gate = REVIEW → "treat rupee-led stress as a trigger to
review exposure, not as a mechanical rule"; else → "monitor rupee-led stress;
the decision tests do not support a mechanical rebalance".

## 8. Hypotheses (descriptive, scored mechanically)

Template for a directional claim with a 95% interval: supported = point in the
expected direction and the interval excludes 0 on that side; not supported =
point opposite (or 0); inconclusive = expected direction, interval includes 0; a
missing fact = inconclusive.

| ID | Fact(s) | Rule |
|---|---|---|
| H1 | `h1.r2_diff.daily.n500_tri.fx_minus_oil` (R² USD/INR-only minus R² Brent-USD-only) | template, expected > 0 |
| H1b | `h1.r2_diff_stress.daily.n500_tri.high_minus_low` | template, expected > 0 |
| H2 | `q5.wald_p.{daily,weekly,monthly}.n500_tri.two_factor`, `q5.aic.{freq}.n500_tri.two_factor`, `q5.aic.{freq}.n500_tri.brent_inr_only` | supported if at all three frequencies p < 0.05 and AIC(two-factor) < AIC(Brent-INR only); not supported if at none; else inconclusive |
| H3 | `h3.corr.daily.brent_usd__n500_tri.demand`, `.supply`, `h3.corr_diff.daily.brent_usd__n500_tri.demand_minus_supply` | template on the difference (expected > 0), downgraded to inconclusive unless demand > 0 and supply < 0 |
| H4 | `q3.leadlag_maxabs.daily.{brent_usd,usdinr}__n500_tri.lags_2_20`, `q3.leadlag_band.daily.{...}.max_stat` | supported if neither maximum exceeds its band; else not supported |
| H5 | `q4.beta_diff.daily.n500_minus_n50.{brent_usd,usdinr}` | supported if either interval excludes 0; else inconclusive |
| H6 | `h6.abs_beta_diff.daily.n500_tri.brent_usd_2022_minus_2026` | template, expected > 0 |

## 9. Disclosure

The people and models who wrote this protocol know the broad 2024-2026 market
history. The seal prevents tuning on holdout data, not prior knowledge.
