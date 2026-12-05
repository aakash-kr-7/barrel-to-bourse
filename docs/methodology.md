# Methodology

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

This document describes every estimator, interval, threshold and decision rule
behind the dashboard and the brief. The confirmatory subset (the decision tests,
their gates, the gate-to-language mapping, the headline rule and the hypotheses
table) is repeated, word for word in substance, in `docs/methodology_frozen.md`,
whose SHA-256 is sealed before any data dated after 2023-12-31 is read by a
decision experiment. Decisions are cited as [D-###], sources as [R-###].
Parameters live in `config/study.yaml`; the code that computes everything below
is in `src/crn/stats/` (estimators) and `src/crn/decision/` (decision tests); its
public surface is listed in `docs/engine_api.md`.

Numbers quoted from the development sample (2016-04-01 to 2023-12-31) are
in-sample reference values; each is registered as a fact whose ID is given in
parentheses, and none of them is a confirmatory result.

## a. Question framing

The user is an investment committee holding a domestic, INR-denominated equity
portfolio. Its question: **when crude or the rupee moves sharply, should we hedge
or rebalance?** For a domestic investor the rupee is a risk signal rather than a
currency exposure, and the realistic hedge is Nifty index futures or options
[D-001, D-032]. The five assignment questions are evidence beneath that decision.

| Question | Analysis | Engine | Label |
|---|---|---|---|
| Q1 How do crude (USD and INR) and the rupee co-move with Nifty 50 and Nifty 500? | Pearson (Spearman and winsorised as robustness) at daily, weekly, monthly and FY frequency, with Fisher-z and stationary-bootstrap intervals; controls (§e) | `stats.corr`, `stats.partial` | descriptive |
| Q2 Is the relationship stable? | 60- and 180-session rolling correlations with Fisher bands, point-in-time anomaly flags, regimes, Forbes-Rigobon sensitivity, rolling two-factor betas | `stats.rolling`, `stats.regimes`, `stats.regress.rolling_betas` | descriptive |
| Q3 Does crude or the rupee lead Nifty? | Cross-correlations at lags -20..+20 with a family-wise max-statistic band; overnight vs intraday split of lag +1 | `stats.leadlag` | descriptive |
| Q4 Does the broad market (Nifty 500) respond differently from large caps (Nifty 50)? | Paired spread r500 - r50 on both factors; joint-date bootstrap of beta500 - beta50 | `stats.spread` | descriptive |
| Q5 Is crude in rupees a better signal than crude in dollars? | Four nested OLS specs with HAC errors, Wald test of beta_oil = beta_fx, AIC/BIC, adjusted R², by frequency and regime; Brent-INR variance anatomy; expanding-window OOS R² | `stats.regress`, `stats.variance`, `stats.oos` | descriptive |
| Decision | Shock study, walk-forward hedge test, downside-risk model, decision replay, headline rule | `decision.*` | **confirmatory** (holdout only) |

## b. Data and alignment

The compiled dataset and its audit are documented in `docs/data_dictionary.md`,
`docs/data_sources.md`, `docs/source_timing.md`, `data/final/calendar_audit_summary.csv`
and `data/interim/validation_report.md`. In short: log returns x 100 [D-002];
inner join on common sessions with returns computed after alignment and no
forward fill [D-003]; end-of-period weekly (ISO week), monthly and FY levels
[D-004, D-040]; Nifty TRI for return analytics and PRI for open/close work
[D-005]; Brent-INR = Brent-USD x USD/INR, so r_brent_inr = r_brent_usd + r_usdinr
exactly (checked by `crn verify identity`) [D-011]. Decision experiments that
need the next NSE open use the native NSE session panel
(`dataset_daily_native_nse`), not the aligned panel [D-015, D-060]. The
analytical cutoff is the last date on which all core series exist [D-044].

Timestamps matter: NSE closes at 15:30 IST; the FBIL fixing is taken between
11:30 and 12:30 IST; EIA Brent is a European closing spot; VIX and the H.10
dollar index are US-time series. A day-t Brent move is therefore observable only
after the NSE close of day t (`docs/source_timing.md`).

## c. Descriptive layer (Q1-Q4)

### c.1 Correlations and intervals
* Pearson on pairwise-complete returns; Spearman and a 1%/99% winsorised Pearson
  are robustness variants [D-071].
* **Fisher-z interval:** tanh(atanh(r) ± z_{0.975} / sqrt(n - 3 - k)), k = number
  of partialled-out controls.
* **Stationary-bootstrap interval** [R-045]: arch's `StationaryBootstrap`, 5,000
  resamples, percentile interval, seed from `config/study.yaml`. The mean block
  length is the Politis-White (2004) automatic choice [R-046] computed on the
  demeaned standardised cross-product x·y (the series whose dependence drives the
  variance of r) and capped at n/4 [D-052].
* A coverage test confirms the method: across 500 simulated bivariate-normal
  samples, both intervals cover the true ρ in 93-97% of runs.

### c.2 HAC lag rule
Newey-West covariance with the Newey-West (1994) rule L = floor(4 (n/100)^(2/9))
[R-048, D-053]. With the sample sizes here this gives about 8 lags daily, 5-6
weekly and 4 monthly. No small-sample (n/(n-k)) correction is applied to the HAC
covariance; with it the daily standard errors would be about 0.04% larger and no
verdict changes (independent replication). Annual (FY) regressions are not run.

### c.3 Lead-lag and the max-statistic band
ρ(k) = corr(x_t, y_{t+k}) for k = -20..+20 on the common-session grid (k > 0: x
leads). **Null band:** each series is resampled with its own independent
stationary bootstrap (its own Politis-White block length), 5,000 times. Independent
resampling destroys all cross-dependence while keeping each series'
autocorrelation, which is what produces spurious cross-correlations. For each
resample we take M* = max over k of |ρ*(k)|; the band is the 95th percentile of
M*. Any |ρ(k)| above it is significant with 5% family-wise error across all 41
lags [D-013, D-054, R-049]. A pointwise 2.5/97.5% band per lag is drawn for
reference only. The single best lag is never headlined; lag +1 is decomposed
into the next day's overnight gap and intraday move [D-012].

Choice of null: circular-shift surrogates were the alternative; they preserve
autocorrelation exactly but produce only n distinct surrogates per pair and
wrap the series end to start. The independent stationary bootstrap is the same
family as every other interval here [D-054].

### c.4 Rolling correlations and the anomaly rule
Rolling Pearson over 60 and 180 sessions (full windows only), with pointwise
Fisher bands. **Anomaly rule (point-in-time)** [D-055]:

* z_t = atanh(ρ_60(t)), where ρ_60(t) uses sessions t-59..t;
* reference set R_t = { z_s : s ≤ t - 60 }, windows that share no session with t's;
* score_t = (z_t - mean(R_t)) / sd(R_t), defined once R_t has 250 values;
* flag when |score_t| > c.

Overlapping windows make z_t strongly autocorrelated and R_t's moments are
estimated, so c is not 1.96. It is calibrated on the development sample by
simulation under a stationary null: each pair is resampled jointly (same
indices for both series) with a stationary bootstrap, which keeps the average
dependence and autocorrelation but contains no break; c is the 99th percentile
of the pooled |score| (1% per-session false-alarm rate). Calibrated for six
pairs (Brent-USD, USD/INR, Brent-INR against Nifty 50 and Nifty 500 TRI), the
frozen c is the maximum over pairs (protocol.anomaly_threshold.daily.rolling60.pooled,
about 3.7). On the development data the frozen rule flags about 1% of sessions.
Nothing at t depends on data after t (perturbation test). Change-point detection
(PELT) is optional, on returns only, never on rolling correlations.

### c.5 Regimes
All regime flags at t use data dated ≤ t-1 [D-056]:
* oil trend: sign of the trailing 60-session sum of r_brent_usd;
* rupee trend: sign of the trailing 60-session sum of r_usdinr (+ = weakening);
* volatility: the trailing 20-session standard deviation of Nifty 50 TRI returns,
  "high" when above the expanding median of its own past values;
* shock type: trailing 60-session demand share ≥ 0.5 (§g).

Regime-conditional correlations carry Fisher intervals; regime-conditional
betas carry HAC intervals. **Difference tests** (high vs low volatility, for ρ
and for β): the whole sample is resampled with a stationary bootstrap, each row
keeps its regime label, the statistic is recomputed in each regime, and the
percentile interval and two-sided p-value of the difference are reported [D-057].
**Forbes-Rigobon** [R-014]: ρ* = ρ_high / sqrt(1 + δ(1 - ρ_high²)), δ =
var_high(source) / var_low(source) - 1. It assumes no omitted common shock and
no feedback from equities to the source; it is reported as a sensitivity, never
as the "true" correlation [D-057].

### c.6 Annual statistics
FY17-FY26 (n = 10) and CY2017-2025 (n = 9) are descriptive only, with Fisher
intervals and the caveat "n = 10 years; |r| must exceed 0.63 to be significant
at 5%" on every annual chart [D-006].

## d. Q5: is crude in rupees a better signal?

On the same rows, at daily, weekly and monthly frequency, full sample and by
regime, with HAC errors [D-011, D-053]:

| Spec | Regressors |
|---|---|
| 1 | Brent-USD only |
| 2 | Brent-INR only |
| 3 | USD/INR only |
| 4 | Brent-USD + USD/INR, unconstrained |

Because r_brent_inr = r_brent_usd + r_usdinr, spec 2 is spec 4 under
β_oil = β_fx. Reported: the HAC Wald test of β_oil = β_fx (χ², 1 df), the
classical F and likelihood-ratio comparison of spec 2 against spec 4, AIC, BIC
and adjusted R² of every spec, rolling 252-session two-factor betas with HAC
bands, and an expanding-window OOS R² per spec (re-estimated at the start of
every month on all earlier rows; benchmark = expanding mean). The OOS R²
measures the stability of same-day betas, not forecasting skill.

**Variance anatomy of Brent-INR** [D-076]: share_fx = [var(fx) + cov(oil, fx)] /
var(inr), its complement for oil, the oil/FX variance ratio, and
corr(Brent-INR, Brent-USD).

## e. Controls (H1 defence)

Partial correlations of each factor with Nifty given controls, and multi-factor
regressions adding the controls [D-075]:
* ΔVIX (log change x 100), contemporaneous and t-1;
* Δlog USD broad index (H.10).

Both controls are US-time series. The VIX close on US date t is set after the
NSE close of t, so the contemporaneous control overlaps the next Indian session
more than the current one; the t-1 version is the conservative timing. VIX is a
local-only input under its licence [D-027]: it is used for these descriptive
controls and the shock-type classifier, never as a model input, and only
aggregate statistics derived from it can become facts.

## f. Q4: broad market vs large caps

s_t = r500_t - r50_t (TRI) regressed on Brent-USD and USD/INR with HAC errors.
By linearity on identical rows, β(s) = β500 - β50; its interval comes from a
stationary bootstrap that resamples dates jointly, so both indices always share
the same resampled days [D-077]. Sector context is limited to the 30 Nov 2026
NSE factsheet weights (grade A) [R-012]. No causal claim about small caps is made.

## g. Shock-type classification (H3)

Rule-based and point-in-time [D-058]. Day t is
* **demand-dominated** when sign(r_brent_usd) = -sign(ΔVIX) (oil up as US implied
  volatility falls, or oil down as it rises);
* **supply/risk-off-dominated** when sign(r_brent_usd) = sign(ΔVIX);
* **flat** when |r_brent_usd| < 0.48 or |ΔVIX| < 1.46 (the development-sample
  20th percentiles of the absolute moves; protocol.shock_type_deadband.daily.brent_usd.q20)
  or either input is missing.

Window version: share of demand days among classified days over the trailing 60
sessions, defined once 20 days are classified. **Pre-registered expectation:** the
crude-Nifty correlation is positive in demand-dominated days and negative in
supply-dominated days [R-016]. Daily labels stay in local outputs (they are a
function of VIX); only bucket-level aggregates are published.

## h. Decision layer (confirmatory)

The three experiments below are the only confirmatory analyses. Their
parameters, the gates and the language are frozen in `docs/methodology_frozen.md`.
Each module reads data only through the guarded loader; the holdout phase runs
once, after sign-off.

### h.1 Shock study [D-060, D-061, D-062]
* **Trigger** on aligned session t: the one-day log return of the trigger series ≥
  its development-sample quantile. Primary (the only headline-eligible
  trigger): Brent-INR ≥ P95 (3.88; protocol.threshold.daily.brent_inr.q95).
  Secondary, reported: Brent-USD ≥ P95; USD/INR ≥ P95 (rupee weakening); joint
  (Brent-USD and USD/INR both ≥ their P95).
* **Timing:** day t's Brent close is set after the NSE close of t, so the
  earliest action is the NSE open of the next native session [D-015].
* **Outcome:** the simple % return of the Nifty price index from open(t+1) to
  close(t+5), counting native NSE sessions (special sessions included as
  published). The TRI has no open; the TRI close(t) → close(t+5) return is a
  robustness variant. The dividend drip over five sessions averages about 0.02 pp
  (decision.dev.drip_mean_pp.n500.h5), negligible against a 2% threshold.
* **Loss event:** outcome ≤ -2.0% (confirmatory). Secondary: outcome ≤ the
  development 10th percentile of the same outcome (about -2.4%).
* **Eligibility:** aligned in-sample sessions in the phase window whose outcome
  window ends on or before the phase end (2023-12-31 for development, the
  analytical cutoff for the holdout) and has a valid open, identical for both
  indices [D-073]. **Baseline:** all eligible non-trigger days.
* **Effect:** risk difference in pp and risk ratio, for Nifty 500 (primary) and
  Nifty 50, and the paired Nifty 500 - Nifty 50 difference on identical dates.
* **Episodes and intervals:** triggers whose outcome windows overlap (native start
  positions within 4 sessions) are chained into one episode. The interval
  resamples episodes (cluster bootstrap) for trigger days and blocks of 5
  consecutive baseline days, independently, 5,000 times, percentile interval;
  the same draws serve both indices [D-061, R-050].
* **Evidence gate** (holdout, primary trigger, Nifty 500) [D-062]:
  G1 ≥ 15 episodes; G2 risk difference ≥ +10 pp; G3 lower 95% bound > 0; G4
  risk difference > 0 at P90 and at P97.5; G5 > 0 after removing the largest
  episode (most trigger days, then largest magnitude); G6 > 0 when any single
  calendar year is left out.
* **Gate → language:** ACT = all six; REVIEW = not ACT but G2 and G4; MONITOR =
  neither but the risk difference > 0; NO-ACTION = otherwise. The sentence for
  each outcome is fixed in the frozen document.
* **Expected power, stated before the holdout is read.** Under stationarity the
  holdout (2024-01-01 to the cutoff, about 2.9 years) should contain about 34
  trigger days (decision.dev.expected_holdout_trigger_days.n500.primary) forming
  about 21 episodes (decision.dev.expected_holdout_episodes.n500.primary); the
  chance of at least 15 episodes is about 94%. With the development baseline
  loss rate (about 13%), the minimum detectable risk difference at 80% power is
  about 22 pp (decision.dev.mde_pp_80pct_power.n500.primary), and the power to
  detect exactly +10 pp is about 18% (decision.dev.power_at_min_rd.n500.primary).
  **The ACT outcome is therefore unlikely even if a real +10 pp effect exists.**
  On the development sample itself the primary trigger shows a risk difference of
  about +0.7 pp with an interval spanning roughly -8 to +8 pp
  (decision.dev.shock_rd.n500.primary): the development data give no
  in-sample support for the primary trigger. The rupee trigger shows a larger
  point estimate (about +6 pp, interval including 0). The primary trigger is
  kept because it was specified before any data were examined; switching to the
  better-looking development trigger would be selection on the development
  outcome.

### h.2 Walk-forward hedge test [D-063, D-064, D-066]
* **Portfolio:** Nifty 500 TRI (primary) and Nifty 50 TRI, NAV 1, native NSE
  sessions. **Hedge instrument:** Nifty 50 futures proxied by the Nifty 50 price
  index; basis, carry, margin and roll timing are not modelled (limitation).
* **β:** at each month-end, cov/var of daily portfolio vs futures-proxy returns
  over the 252 native sessions ending the session before the month's last
  session; applied from the first open of the next month. Both legs trade on NSE,
  so the native calendar is used rather than the aligned calendar.
* **Strategies:** U unhedged; B the rolling minimum-variance hedge (short β);
  C signal-conditioned: short h_on·β while the stress state is ON, else flat,
  with h_on = 1; S static: a constant short of s̄ = the development mean of C's
  notional (about 0.26 x NAV; protocol.hedge_s_bar.monthly.n500_tri.equal_notional).
  C and S therefore carry the same average hedge notional on the development
  sample (the fairness condition, checked by test). B is reported as the
  maximal-hedge reference.
* **Stress state ON** for session t if, at the last aligned date before t, the
  trailing 20-session USD/INR log return ≥ its development P90 (2.15;
  protocol.stress_fx20.daily.usdinr.q90) or the primary shock trigger fired on any
  of the last 5 aligned sessions. Position changes execute at the open of t.
* **Daily hedged return:** R_port(t) - [h(t-1)·R_fut,overnight(t) + h(t)·R_fut,intraday(t)].
* **Costs:** futures are rolled at the first session of every month (expiry
  approximation): the whole new short is a sell leg, other changes trade the
  difference. STT on every futures sell leg at the rate in force on the trade
  date (`config/stt_schedule.csv`) [D-033]. Non-STT costs (brokerage, exchange
  transaction charges, SEBI fee, stamp duty, spread and impact) are an
  **assumption**: 1.0 / 2.5 / 5.0 bp of traded notional per side (low/base/high);
  base is confirmatory, low and high are sensitivity [D-064].
* **Metrics:** annualised volatility, 5% CVaR of overlapping 5-session returns
  (mean of the worst ceil(5% · m) of the m windows), maximum drawdown, cost drag,
  turnover and average notional. Intervals for C - S, C - U and B - U come from a
  stationary bootstrap of sessions (mean block 10, all strategies resampled
  jointly, 5,000 resamples) [D-066].
* **Confirmatory question:** does C reduce 5-day CVaR relative to S on the
  holdout, net of base costs? Supported if the 95% interval of CVaR(C) - CVaR(S)
  lies below 0; not supported if the point estimate is ≥ 0; inconclusive
  otherwise. On development (in-sample, thresholds fitted there) the difference is
  about -0.6 pp with an interval including 0 (decision.dev.hedge_cvar_c_minus_s.n500_tri.base).

### h.3 Downside-risk model [D-065]
* **Target:** 1{Nifty 500 PRI open(t+1) → close(t+5) ≤ -2%} (Nifty 50 reported).
* **Features** (all public before the NSE open of t+1): trailing 1/5/20-session
  sums of Brent-USD and USD/INR returns, and the 20-session realised volatility of
  the index's TRI. **Deviation from the original plan:** ΔVIX and the VIX-based
  shock-type state are excluded because the VIX licence does not cover model
  training [D-027]; the broad-dollar index is excluded because its point-in-time
  release cannot be reconstructed (`docs/model_card.md`).
* **Model:** L2-regularised logistic regression on standardised features (scaler
  fitted inside each training fold). C from {0.001, 0.01, 0.1, 1, 10, 100} by
  expanding-window time-series CV inside development: 5 folds after the first 40%
  of rows, a 5-session gap between training and test, mean log loss, ties to the
  smaller C. **Baselines:** climatology (the development base rate) and a
  vol-only logistic model chosen the same way.
* **Holdout metrics:** Brier score, Brier skill score against both baselines,
  log loss, AUC and a 10-bin calibration table, each with a stationary-bootstrap
  interval (mean block 10, 5,000 resamples) [R-047].
* **Success criterion:** BSS against the vol-only model > 0 with its lower 95%
  bound > 0. Otherwise the result is reported as "no incremental skill".
* **Development reference:** CV chose the strongest penalty (C = 0.001) for both
  models, and the out-of-fold BSS against the vol-only model is slightly negative
  (decision.dev.downside_bss_vs_vol.n500.cv). The development sample shows no
  incremental skill; the holdout test is run as pre-registered regardless.

### h.4 Decision replay [D-067]
The holdout episode with the largest single-day primary-trigger magnitude
(maximum r_brent_inr within the episode; ties to the earlier episode) is
replayed session by session. The rule never looks at outcomes.

### h.5 Headline selection rule [D-068]
Applied mechanically by `crn.decision.headline` to named facts; the first
matching branch wins:

| Branch | Condition | Headline |
|---|---|---|
| A | H1 supported and H2 supported | "It's the rupee, not crude: a 1% rupee fall coincided with an [X]% Nifty 500 move (95% CI [a, b]); crude's effect changes sign with the type of shock, so [action]." |
| B | H3 supported | "The average crude-Nifty correlation of [r] hides two opposite regimes: [+x] in demand-led moves and [-y] in supply shocks. Classify the shock before you hedge; [action]." |
| C | shock gate = ACT, or the hedge test is supported | "A rupee-priced crude shock raised the chance of a 2% Nifty 500 loss over the next week by [RD] out of sample; act on the trigger with Nifty futures." |
| D | otherwise | "Correlations are real but unstable: the 60-day crude-Nifty correlation has ranged from [min] to [max], and a beta hedge cut variance by [z]% out of sample. Monitor; don't mechanically rebalance." |

The action in branches A and B is capped by the decision evidence: gate ACT or
hedge supported → hedge language; gate REVIEW → review language; otherwise →
monitor language. Branch C is the only branch that says "act".

## i. Robustness battery (pre-declared)

Each is reported next to its primary result and never replaces it [D-071]:
TRI vs PRI; inner join vs the quarantined forward-fill exhibit; FY vs CY;
Pearson vs Spearman vs 1/99% winsorised; ex-COVID (2020-02-15 to 2020-06-30
removed); pre-2026 sample (to 2025-12-31); Brent-INR built with the H.10 noon
USD/INR rate instead of the FBIL fixing (timestamp sensitivity); shock
thresholds P90 and P97.5; the hedge test at low and high cost assumptions; and a
holdout start of 2023-01-01 as a sensitivity only (never confirmatory).

## j. Hypotheses H1-H6

Scored mechanically by `crn.decision.hypotheses` from named facts (Nifty 500 TRI,
full sample, daily unless stated). Template for a directional claim with a 95%
interval: **supported** = point in the expected direction and the interval
excludes 0 on that side; **not supported** = point in the opposite direction
(or 0); **inconclusive** = expected direction but the interval includes 0.

| ID | Claim | Statistic (fact ID) | Rule | Label |
|---|---|---|---|---|
| H1 | USD/INR explains more Nifty variance than Brent-USD | R²(USD/INR only) - R²(Brent-USD only), stationary-bootstrap CI (h1.r2_diff.daily.n500_tri.fx_minus_oil) | template, expected > 0 | descriptive |
| H1b | ... and its share rises in stress | [R²_fx - R²_oil] in high-vol minus low-vol regime, bootstrap CI (h1.r2_diff_stress.daily.n500_tri.high_minus_low) | template, expected > 0 | descriptive |
| H2 | Crude in rupees is redundant | Wald p of β_oil = β_fx and AIC of spec 4 vs spec 2 at daily, weekly, monthly (q5.wald_p.*, q5.aic.*) | supported if p < 0.05 and AIC(4) < AIC(2) at all three; not supported if at none; else inconclusive | descriptive |
| H3 | The crude-Nifty sign flips with shock type | ρ_demand, ρ_supply and ρ_demand - ρ_supply with bootstrap CI (h3.corr.*, h3.corr_diff.*) | supported if the difference's interval > 0 and ρ_demand > 0 and ρ_supply < 0; not supported if the difference ≤ 0; else inconclusive | descriptive |
| H4 | No multi-day lead | max over k = 2..20 of |ρ(k)| vs the max-statistic band, for Brent-USD and USD/INR (q3.leadlag_maxabs.*, q3.leadlag_band.*) | supported if neither exceeds its band; else not supported | descriptive |
| H5 | The broad market responds differently from large caps | β500 - β50 for each factor, joint-date bootstrap CI (q4.beta_diff.*) | supported if either interval excludes 0; else inconclusive | descriptive |
| H6 | Policy dampening: the 2026 crude beta is smaller than 2022's | |β_2022| - |β_2026| (two-factor, CY2022 vs CY2026 to the cutoff), bootstrap CI (h6.abs_beta_diff.daily.n500_tri.brent_usd_2022_minus_2026) | template, expected > 0 | descriptive |

## k. Multiple comparisons

Confirmatory results are exactly three: the shock-study gate (primary trigger,
Nifty 500), the hedge test (CVaR of C vs S, Nifty 500 TRI, base costs) and the
downside model (BSS vs the vol-only model, Nifty 500). Each has one pre-specified
statistic and decision rule, so no multiplicity correction is applied across
them; they answer different questions and none is selected after the fact.
Everything else (secondary triggers, Nifty 50, cost scenarios, the whole
descriptive layer, H1-H6) is descriptive: intervals are shown, but no claim is
made from a p-value, and the lead-lag scan uses the family-wise band.

## l. Threats to validity

* **Researcher foreknowledge.** The people and the AI models that designed this
  protocol know the broad 2024-2026 market history (for example the 2026 oil
  spike and the rupee's weakness). The seal prevents tuning on holdout data; it
  cannot remove prior knowledge. The protocol choices were taken from the
  original plan where one existed, and every development-sample choice is
  recorded with its reason, but this limitation is real and is disclosed.
* **Low power.** About 21 expected holdout episodes give an MDE of about 22 pp
  (§h.1).
* **Asynchronous clocks.** Same-day correlations mix information windows; lags
  are interpreted with the timing table (`docs/source_timing.md`).
* **Instrument simplifications.** The futures proxy ignores basis, carry, margin
  and the exact expiry calendar; non-STT costs are assumptions.
* **Data vintage.** EIA and H.10 data are final vintages; the replay is a
  retrospective timing scenario, not a real-time record (`docs/source_timing.md`).
* **Policy and regime change.** Administered fuel prices, excise changes and the
  October 2026 FX measures may change relationships inside the holdout.
* **One seed level.** The Brent level of 2016-03-31 (36.75) is the last of three
  identical published values; it is the base of the first return only.
* **Correlation is not causation.** No result here is described as a cause;
  events are "coincident with" moves.
