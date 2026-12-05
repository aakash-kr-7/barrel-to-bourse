{%- set H = "decision.holdout." -%}
{%- set skill = fv(H ~ "downside_verdict_code.n500.holdout") -%}
{%- macro coef(feat) -%}{{ f(H ~ "downside_coef.n500." ~ feat) }}{%- endmacro -%}
{%- macro side(feat) -%}{%- set i = H ~ "downside_coef.n500." ~ feat -%}{% if lo(i) > 0 %}above zero{% elif hi(i) < 0 %}below zero{% else %}includes zero{% endif %}{%- endmacro -%}
{%- macro sign(feat) -%}{% if fv(H ~ "downside_coef.n500." ~ feat) > 0 %}+{% elif fv(H ~ "downside_coef.n500." ~ feat) < 0 %}−{% else %}0{% endif %}{%- endmacro -%}
# Model card: next-week downside-risk model

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

This is the study's simple forecasting model tested on unseen data. Its
settings were frozen before the holdout was read [D-065]; it was fitted once and
scored once.

## Purpose and target

The model estimates the probability that the Nifty 500 price index falls by at
least as much as the loss line ({{ f("protocol.loss_threshold.h5.n500.outcome") }})
from the NSE open of the next session to the close five sessions later (t+1
open to t+5 close). A Nifty 50 version is fitted the same way and reported
alongside. The question it answers for the committee: does knowing recent crude
and rupee moves improve a next-week loss estimate beyond what recent equity
volatility already says?

## Data

* Aligned daily panel of Brent spot (EIA), the USD/INR reference rate (RBI,
  then FBIL) and the Nifty 500 and Nifty 50 indices (NSE), log returns in
  percent on common trading dates [D-002] [D-011].
* Training rows: eligible aligned sessions from 2016-04-01 to 2023-12-31 whose
  five-session outcome window ends inside development.
* Holdout rows: eligible aligned sessions from 2024-01-01 whose outcome window
  ends on or before the analytical cutoff.

## Features (observation-dated)

Each feature uses data dated on or before the trigger date t. The study has no
record that the EIA Brent print for date t was public before the NSE open of t+1,
so the holdout scores describe a retrospective timing scenario, not a signal that
could have been traded at that open [D-110, R-057].

* Brent-USD log return summed over the last 1-session, 5-session and
  20-session windows to t.
* USD/INR log return summed over the same three windows (positive = rupee
  weakening).
* Standard deviation of the last 20-session window of daily Nifty total-return
  log returns (the volatility feature).

Deliberately excluded: VIX levels and changes and the VIX-based shock-type
label (the VIX licence does not cover model training [D-027]), and the broad
dollar index (its point-in-time release cannot be reconstructed).

## Training and validation

* Ridge-penalised logistic regression on standardised features; the scaler is
  fitted inside each training window.
* The penalty was chosen inside development only by expanding-window
  time-series cross-validation with a 5-session gap between training and test
  windows and mean log loss as the score; ties go to the stronger penalty. Both
  the full model and the volatility-only baseline chose the strongest penalty
  on the grid (the smallest inverse penalty C; facts
  `protocol.downside_c.cv.n500.full` and `protocol.downside_c.cv.n500.vol_only`).
* Baselines: the development loss rate (climatology) and a volatility-only
  logistic model chosen the same way.
* Development reference: the out-of-fold Brier skill score against the
  volatility-only model was {{ f("decision.dev.downside_bss_vs_vol_pct.n500.cv") }},
  so development already showed no incremental skill.

## Fitted coefficients (standardised, development fit)

Each coefficient is the change in log-odds of a loss per standard deviation of
the feature, shown to two decimals; the strong penalty makes all of them small.
Intervals come from a stationary block bootstrap of development rows
(descriptive); exact values and bounds are in
`build/results/decision/holdout/downside_coefficients.parquet`.

| Feature | Sign | Coefficient | Bootstrap interval |
|---|---|---|---|
{% for feat, label in (("brent_usd_ret_1", "Brent-USD, 1-session sum"), ("brent_usd_ret_5", "Brent-USD, 5-session sum"), ("brent_usd_ret_20", "Brent-USD, 20-session sum"), ("usdinr_ret_1", "USD/INR, 1-session sum"), ("usdinr_ret_5", "USD/INR, 5-session sum"), ("usdinr_ret_20", "USD/INR, 20-session sum"), ("equity_rvol_20", "Equity volatility, 20-session")) -%}
| {{ label }} | {{ sign(feat) }} | {{ coef(feat) }} | {{ side(feat) }} |
{% endfor %}

Stability: across the cross-validation training windows the smallest share of
windows in which a feature kept the sign of the full development fit was
{{ f(H ~ "downside_fold_sign_agree_min.n500.cv") }}. The strong penalty keeps
every coefficient small, so the fitted probabilities stay close to the base rate.

## Holdout result

* Loss events in the holdout: {{ f(H ~ "downside_events.n500.holdout") }}.
* Brier score {{ f(H ~ "downside_brier.n500.holdout") }}; log loss
  {{ f(H ~ "downside_log_loss.n500.holdout") }}; AUC {{ f(H ~ "downside_auc.n500.holdout") }}{% if fv(H ~ "downside_auc.n500.holdout") < 0.5 %}
  (below one half: on the holdout the model ranked loss days slightly below
  other days, the opposite of what it is for){% endif %}.
* Brier skill score against the volatility-only model
  {{ f(H ~ "downside_bss_vs_vol_pct.n500.holdout") }}, lower end of its interval
  {{ f(H ~ "downside_bss_vs_vol_ci_lo_pct.n500.holdout") }}; against the development
  base rate {{ f(H ~ "downside_bss_vs_clim_pct.n500.holdout") }}.
* **Verdict under the frozen rule:** {% if skill == 1 %}incremental skill.{% else %}no incremental skill.{% endif %}
* A ten-bin equal-count calibration table with bootstrap intervals for each
  bin's observed loss rate is in `build/results/decision/holdout/downside_calibration.parquet`.

## Intended use

A transparent benchmark for the committee's question, and a check on whether
crude and rupee moves carry next-week downside information that volatility
does not. It supports discussion of a stress signal; it is not a trading
signal.

## Limitations

* One fit on under eight years of data with few loss events; the strong
  penalty means the model is close to a constant forecast.
* Overlapping five-session targets make neighbouring rows dependent; the
  intervals use a block bootstrap for that reason, but they remain approximate.
* No VIX or global risk input; regime changes after 2023 are not learned.
* Calibration was checked on the holdout but not adjusted.

## Do not use it to

* size positions or place trades mechanically;
* forecast horizons, indices or loss lines other than the one it was fitted for;
* claim that crude or the rupee moves the market: the coefficients are
  associations in a penalised fit, not effects;
* refit or retune on holdout data and then report the holdout scores as unseen.

Fitted artefact (scaler means and scales, coefficients, intercept and penalty,
stored as plain numbers): `build/results/decision/holdout/downside_model_artefact.json`.
