{%- set H = "decision.holdout." -%}
{%- set gate = fv(H ~ "gate_code.n500.primary") -%}
{%- set hedge = fv(H ~ "hedge_verdict_code.n500_tri.c_vs_s") -%}
{%- set skill = fv(H ~ "downside_verdict_code.n500.holdout") -%}
{%- macro pf(code) -%}{% if code == 1 %}pass{% else %}fail{% endif %}{%- endmacro -%}
{%- macro opt(fid, missing) -%}{% if has(fid) %}{{ f(fid) }}{% else %}{{ missing }}{% endif %}{%- endmacro -%}
# Decision tests on unseen data

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

These are the three confirmatory tests of the frozen protocol, run once on the
holdout (data from 2024-01-01 to the analytical cutoff) with
thresholds, model settings and decision rules fixed on 2016-04-01 to 2023-12-31
before any holdout data were read. Every other number in this note is
descriptive. A result that fails its gate is reported as a finding; no rule was
changed after the holdout was read.

## 1. Shock study: does a rupee-priced crude shock raise next-week loss risk?

**Test.** A trigger day is an aligned session whose Brent-INR log return is at
least {{ f("protocol.threshold.daily.brent_inr.q95") }} (the development
ninety-fifth percentile). The outcome is the Nifty 500 price return from the
next NSE open to the close five sessions later (t+1 open to t+5 close). A loss
is an outcome at or below {{ f("protocol.loss_threshold.h5.n500.outcome") }}.
The baseline is every eligible non-trigger day.

**Result.** The holdout had {{ f(H ~ "shock_trig_days.n500.primary") }} trigger
days in {{ f(H ~ "shock_episodes.n500.primary") }} independent episodes. The
loss share was {{ f(H ~ "shock_p_trig.n500.primary") }} after triggers and
{{ f(H ~ "shock_p_base.n500.primary") }} on baseline days, a risk difference of
{{ opt(H ~ "shock_rd.n500.primary", "undefined") }} (risk ratio
{{ opt(H ~ "shock_rr.n500.primary", "undefined") }}). The lower end of its
episode-bootstrap interval was {{ opt(H ~ "shock_rd_ci_lo.n500.primary", "undefined") }}.
For Nifty 50 on the same dates the risk difference was
{{ opt(H ~ "shock_rd.n50.primary", "undefined") }}; the paired Nifty 500 minus
Nifty 50 difference was {{ opt(H ~ "shock_rd_diff.n500_minus_n50.primary", "undefined") }}.

**Evidence gate, condition by condition.**

| Condition | Rule | Deciding number | Result |
|---|---|---|---|
| Episodes | at least {{ f("protocol.gate_min_episodes.holdout.n500.primary") }} | {{ f(H ~ "shock_episodes.n500.primary") }} | {{ pf(fv(H ~ "gate_pass.n500.g1")) }} |
| Size | risk difference at least {{ f("protocol.gate_min_rd.holdout.n500.primary") }} | {{ opt(H ~ "shock_rd.n500.primary", "undefined") }} | {{ pf(fv(H ~ "gate_pass.n500.g2")) }} |
| Interval | lower bound above zero | {{ opt(H ~ "shock_rd_ci_lo.n500.primary", "undefined") }} | {{ pf(fv(H ~ "gate_pass.n500.g3")) }} |
| Threshold robustness | above zero at the ninetieth and the ninety-seventh-and-a-half percentile triggers | {{ opt(H ~ "shock_rd_q90.n500.primary", "undefined") }} and {{ opt(H ~ "shock_rd_q975.n500.primary", "undefined (no trigger days)") }} | {{ pf(fv(H ~ "gate_pass.n500.g4")) }} |
| Largest episode removed | above zero | {{ opt(H ~ "shock_rd_excl_largest.n500.primary", "undefined") }} | {{ pf(fv(H ~ "gate_pass.n500.g5")) }} |
| Leave one year out | above zero for every trigger year | {% for y in ("y2024", "y2025", "y2026") %}{% if has(H ~ "shock_rd_loyo.n500." ~ y) %}{{ y[1:] }}: {{ f(H ~ "shock_rd_loyo.n500." ~ y) }}{% if not loop.last %}; {% endif %}{% endif %}{% endfor %} | {{ pf(fv(H ~ "gate_pass.n500.g6")) }} |

**Gate outcome:** {% if gate == 3 %}ACT{% elif gate == 2 %}REVIEW{% elif gate == 1 %}MONITOR{% else %}NO-ACTION{% endif %}.
The frozen mapping fixes the committee sentence for this outcome:

> {% if gate == 3 -%}
Act: when the primary trigger fires, cut equity beta with Nifty futures at the next NSE open, sized by the walk-forward beta.
{%- elif gate == 2 -%}
Review: the trigger marks a materially higher loss risk but the evidence is not strong enough for a mechanical rule; convene a review when it fires.
{%- elif gate == 1 -%}
Monitor: loss risk after triggers was higher in point terms only; no mechanical rebalancing.
{%- else -%}
No action: trigger days were not followed by higher loss risk out of sample.
{%- endif %}

Secondary triggers are reported, not gated. Brent in dollars:
{{ opt(H ~ "shock_rd.n500.brent_usd", "undefined") }} over
{{ f(H ~ "shock_episodes.n500.brent_usd") }} episodes. USD/INR (rupee
weakening): {{ opt(H ~ "shock_rd.n500.usdinr", "undefined") }} over
{{ f(H ~ "shock_episodes.n500.usdinr") }} episodes. Both together:
{{ opt(H ~ "shock_rd.n500.joint", "undefined") }} over
{{ f(H ~ "shock_episodes.n500.joint") }} episodes. With the total-return index
measured close to close the primary risk difference was
{{ opt(H ~ "shock_rd_tri.n500.primary", "undefined") }}; with the loss line at the
development tenth percentile it was {{ opt(H ~ "shock_rd_q10loss.n500.primary", "undefined") }}.

## 2. Walk-forward hedge: does the stress-conditioned hedge cut tail loss?

**Test.** Strategy C shorts Nifty futures equal to the walk-forward beta while a
rupee or crude stress state is on and is flat otherwise. Strategy S holds a
constant short of the same average size as C had in development. The test compares the average loss on the worst five-session
outcomes (CVaR, also called expected shortfall) after trading costs. It uses the
worst twentieth of overlapping five-session returns. The switched hedge passes
only if the entire range for its extra loss lies below zero.

**Result.** For a Nifty 500 total-return portfolio, CVaR(C) minus CVaR(S) was
{{ f(H ~ "hedge_cvar_c_minus_s.n500_tri.base") }} percentage points, with the
upper end of its interval at {{ f(H ~ "hedge_cvar_c_minus_s_ci_hi.n500_tri.base") }}.
**Answer to the confirmatory question:**
{% if hedge == 1 %}yes, supported: the stress-conditioned hedge reduced five-session tail loss relative to a static hedge matched to the conditioned hedge's average development hedge size.{% elif hedge == -1 %}no, not supported: the stress-conditioned hedge did not reduce five-session tail loss relative to a static hedge matched to the conditioned hedge's average development hedge size.{% else %}inconclusive: the point estimate favours the stress-conditioned hedge but the interval includes zero.{% endif %}

The stress state was on for {{ f(H ~ "hedge_stress_share.n500_tri.eval") }} of
holdout sessions. Expected shortfall was {{ f(H ~ "hedge_cvar.n500_tri.u") }} unhedged,
{{ f(H ~ "hedge_cvar.n500_tri.s") }} for S, {{ f(H ~ "hedge_cvar.n500_tri.b") }}
for the full beta hedge B and {{ f(H ~ "hedge_cvar.n500_tri.c") }} for C (percent
of NAV). CVaR(C) minus CVaR(U) was {{ f(H ~ "hedge_cvar_c_minus_u.n500_tri.base") }}.
The full beta hedge cut return variance by {{ f(H ~ "hedge_var_reduction.n500_tri.b_vs_u") }}
percent relative to holding the portfolio unhedged. Cost drag per year was
{{ f(H ~ "hedge_cost_drag.n500_tri.c") }} for C and {{ f(H ~ "hedge_cost_drag.n500_tri.s") }}
for S (percent of NAV). Under the low and high non-STT cost assumptions the
C minus S difference was {{ f(H ~ "hedge_cvar_c_minus_s_point.n500_tri.low") }}
and {{ f(H ~ "hedge_cvar_c_minus_s_point.n500_tri.high") }}. STT follows the
dated statutory schedule; the non-STT cost is an assumption, giving a base
round trip of {{ f(H ~ "cost_roundtrip_bps.index_future.base") }} basis points
on one futures position at the rate in force at the cutoff.

## 3. Downside model: does crude and rupee information add skill?

**Test.** A ridge-penalised logistic model predicts a Nifty 500 loss over the
next week from trailing Brent-USD and USD/INR returns and recent index
volatility. It was trained once on development rows and scored on the holdout.
Incremental skill requires a Brier skill score against a volatility-only model
above zero with the lower end of its interval above zero.

**Result.** The holdout held {{ f(H ~ "downside_events.n500.holdout") }} loss
events. The Brier skill score against the volatility-only model was
{{ f(H ~ "downside_bss_vs_vol_pct.n500.holdout") }} (lower end
{{ f(H ~ "downside_bss_vs_vol_ci_lo_pct.n500.holdout") }}) and against the
development base rate {{ f(H ~ "downside_bss_vs_clim_pct.n500.holdout") }}. The Brier
score was {{ f(H ~ "downside_brier.n500.holdout") }}, log loss
{{ f(H ~ "downside_log_loss.n500.holdout") }} and AUC
{{ f(H ~ "downside_auc.n500.holdout") }}.
**Verdict:** {% if skill == 1 %}incremental skill.{% else %}no incremental skill.{% endif %}
The model is described in `docs/model_card_downside.md`.

## 4. Shock-type classifier out of sample (descriptive)

The rule that labels a day demand-led or supply-led uses fixed development
dead-bands, so there is nothing to train. On development rows the crude-Nifty 500
correlation was {{ f(H ~ "shocktype_corr_demand.n500_tri.dev") }} on demand days
and {{ f(H ~ "shocktype_corr_supply.n500_tri.dev") }} on supply days (difference
{{ f(H ~ "shocktype_corr_diff.n500_tri.dev") }}). On holdout rows the same
correlations were {{ f(H ~ "shocktype_corr_demand.n500_tri.holdout") }} and
{{ f(H ~ "shocktype_corr_supply.n500_tri.holdout") }} (difference
{{ f(H ~ "shocktype_corr_diff.n500_tri.holdout") }}).
{%- set st = fv(H ~ "shocktype_code.n500_tri.holdout") %}
{% if st == 1 %}By the rule stated before the holdout was read, the sign difference held out of sample for Nifty 500: the difference is positive with its interval above zero and the two correlations have opposite signs.{% elif st == 0 %}For Nifty 500 the difference kept its direction out of sample but did not meet the full rule (an interval above zero and opposite-signed correlations).{% else %}For Nifty 500 the sign difference did not hold out of sample.{% endif %}
{%- set dem = H ~ "shocktype_corr_demand.n500_tri.holdout" %}
{%- set sup = H ~ "shocktype_corr_supply.n500_tri.holdout" %}
{% if lo(dem) <= 0 <= hi(dem) %}On holdout demand days the correlation's interval includes zero, so the out-of-sample contrast rests mainly on supply days.
{% endif %}{% if lo(sup) <= 0 <= hi(sup) %}On holdout supply days the correlation's interval includes zero.
{% endif %}
{%- set st50 = fv(H ~ "shocktype_code.n50_tri.holdout") %}
For Nifty 50 the holdout correlations were {{ f(H ~ "shocktype_corr_demand.n50_tri.holdout") }}
and {{ f(H ~ "shocktype_corr_supply.n50_tri.holdout") }} (difference
{{ f(H ~ "shocktype_corr_diff.n50_tri.holdout") }}); {% if st50 == 1 %}the rule holds there too.{% elif st50 == 0 %}the direction is the same but the full rule is not met{% if lo(H ~ "shocktype_corr_diff.n50_tri.holdout") <= 0 %}: the interval of the difference includes zero{% endif %}{% if not (fv(H ~ "shocktype_corr_demand.n50_tri.holdout") > 0 > fv(H ~ "shocktype_corr_supply.n50_tri.holdout")) %}; the two correlations do not have opposite signs{% endif %}.{% else %}the sign difference did not hold.{% endif %}
This check is descriptive; the registered H3 score is unchanged and uses the full sample.

## 5. Decision replay

The replay episode is fixed by rule: the holdout episode with the largest single
Brent-INR move, without regard to outcomes. It began on
{{ f(H ~ "replay_start.primary.episode") }}; its largest move,
{{ f(H ~ "replay_magnitude.primary.episode") }} (daily log return, percent), came on
{{ f(H ~ "replay_trigger_date.primary.max_day") }}. The replay uses observation
dates; there is no record that the public Brent print was available before the
next NSE open, so it is a retrospective scenario [D-110]. For the next NSE open the
downside model put the chance of a loss at {{ f(H ~ "replay_prob.n500.t") }}, the
stress state was {% if fv(H ~ "replay_stress_on.n500_tri.t1") == 1 %}on{% else %}off{% endif %}
and strategy C held a short of {{ f(H ~ "replay_h_c.n500_tri.t1") }} times NAV.
Over the next five sessions the Nifty 500 returned {{ f(H ~ "replay_outcome.n500.t5") }}
and the Nifty 50 {{ f(H ~ "replay_outcome.n50.t5") }}. Non-trigger days had a
median of {{ f(H ~ "replay_baseline_p50.n500.t5") }} for the same timing, with a
fifth percentile of {{ f(H ~ "replay_baseline_p05.n500.t5") }} and a ninety-fifth of
{{ f(H ~ "replay_baseline_p95.n500.t5") }}.

## 6. What the committee language must be

The protocol caps the action wording by the decision evidence:
{% if gate == 3 or hedge == 1 -%}
"hedge rupee-led drawdowns with Nifty futures when the stress signal fires, not oil headlines".
{%- elif gate == 2 -%}
"treat rupee-led stress as a trigger to review exposure, not as a mechanical rule".
{%- else -%}
"monitor rupee-led stress; the decision tests do not support a mechanical rebalance".
{%- endif %}
The headline sentence itself is chosen by the pre-registered rule from the
descriptive hypothesis scores and these decision results, and is signed off by
the owner.

## Limits

The futures leg is proxied by the Nifty 50 price index, without basis, carry or
expiry timing. Non-STT costs are an assumption. The holdout covers under three
years, so the shock study had low power to meet the size condition even if a
real effect existed, as stated before the holdout was read. The authors knew
the broad market history of the holdout period; the seal prevents tuning on
holdout data, not that knowledge.
