{%- set H = "decision.holdout." -%}
# Limitations

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

This is the consolidated list of what the study cannot show. Each limit names the
evidence behind it and the decision that records it. The brief, the dashboard and the
slides carry the short form; this page is the full form.

## What the numbers are

- **Association, not causation.** Every result is a descriptive association on
  observed data. Rupee weakness and equity falls may share a cause, for example foreign
  risk-off flows; the study does not test that mechanism. On the dates with VIX data, adding the same-day VIX change shrinks the
  one-factor rupee slope from
  {{ f("controls.beta.daily.usdinr__n500.vix_t_beta_raw") }} to
  {{ f("controls.beta.daily.usdinr__n500.vix_t_beta_controlled") }}
  ({{ ci("controls.beta.daily.usdinr__n500.vix_t_beta_controlled") }}): global risk
  appetite explains part of the link, not all of it. The VIX control is itself
  descriptive, because VIX and the market move on the same day [D-075, D-093].
- **"Not crude" is a statement about the average.** Crude's same-day slope has an interval
  that includes zero once the rupee is in the model, so a small association in either
  direction is not ruled out; crude's association
  changes sign with the type of shock: the correlation was
  {{ f("h3.corr.daily.brent_usd__n500_tri.demand") }} on demand-led days and
  {{ f("h3.corr.daily.brent_usd__n500_tri.supply") }} on supply-led days. The two cancel
  on average; neither is zero [D-095].
- **The demand and supply labels are descriptive buckets.** They come from the same-day
  Brent and VIX moves, which are known only after the NSE close, so the split cannot be
  applied in real time [D-058, D-110].
- **A whole per cent is a large rupee day.** The headline slope is per one per cent of
  rupee weakening. In the development sample only one day in twenty saw the rupee weaken
  by {{ f("protocol.threshold.daily.usdinr.q95") }}% or more, so a typical day is much
  smaller and the associated equity move scales down in proportion.
- **Similar is not the same as equivalent.** The Nifty 500 minus Nifty 50 difference in
  rupee slope has an interval that includes zero
  ({{ ci("q4.beta_diff.daily.n500_minus_n50.usdinr") }}). The study found no difference
  between the broad market and large caps; it did not test that they are equivalent, and a
  small difference is not ruled out [D-059, D-077].

## Time and data

- **Three clocks.** FBIL sets the USD/INR reference rate near midday IST, NSE closes at
  15:30 IST and Brent is assessed at the London close, after the NSE close. Same-date
  returns are therefore not simultaneous. The lag +1 correlation of crude with equities
  ({{ f("q3.leadlag.daily.brent_usd__n500_tri.lag1") }}) is consistent with these
  asynchronous clocks; it does not show which market moved first, and it is not a tradable
  signal [D-012, D-086, `docs/source_timing.md`].
- **Observation dates, not release times.** The decision tests and the replay use
  observation dates. There is no timestamped evidence that the public Brent print was
  available before the next NSE open, so no result claims a signal that could have been
  traded at that open [D-110].
- **Brent ends at the last EIA observation** ({{ f("data.native_latest.daily.brent_usd") }}).
  The analysis stops at the common cutoff, {{ f("data.analytical_cutoff.daily.core") }},
  the last date on which all four core series exist [D-007, D-031, D-044].
- **Inner join, no fill.** Only dates on which every core series trades are used;
  {{ f("data.calendar.rows.daily.excluded") }} calendar rows were excluded with a recorded
  reason. Filling gaps forward would create artificial zero returns and bias the
  correlations, as the quarantined exhibit shows [D-003, D-045].
- **Final vintages.** EIA and Federal Reserve data are today's revised vintages, not what
  a desk saw on the day.
- **Annual statistics are descriptive only** [D-006].
  Fiscal years: n = 10 years; |r| must exceed 0.63 to be significant at 5%.
  Calendar years: n = 9 years, where |r| must exceed 0.67.

## Small samples and power

- **Few shock episodes.** The holdout held {{ f(H ~ "shock_episodes.n500.primary") }}
  primary-trigger episodes, and {{ f(H ~ "shock_trig_days_year.n500.y2026") }} of its
  {{ f(H ~ "shock_trig_days.n500.primary") }} trigger days fell in 2026. The shock test's
  power to detect a ten-point rise in loss risk was
  {{ f("decision.dev.power_at_min_rd.n500.primary") }}, so "no action" means the evidence
  bar was not met, not that crude shocks are harmless [D-060, D-061, D-103].
- **Regime splits cut the sample.** Regime estimates use a fraction of the days, and
  their differences are descriptive; only three tests are confirmatory [D-070].
- **The policy-dampening contrast is one pair of years.** The H6 contrast of crude's
  slope in 2022 against 2026 was
  {{ f("h6.abs_beta_diff.daily.n500_tri.brent_usd_2022_minus_2026") }}
  ({{ ci("h6.abs_beta_diff.daily.n500_tri.brent_usd_2022_minus_2026") }}), and its point
  estimate opposes dampening; the hypothesis was not supported [D-098].

## The decision tests

- **The hedge test simplifies the instrument.** Nifty futures are proxied by the
  Nifty 50 price index, with no basis, carry, margin or expiry calendar; non-STT costs
  are labelled assumptions. The conditioned hedge was worse than a static hedge matched
  to the conditioned hedge's average development notional under both the low-cost and
  the high-cost assumption ({{ f(H ~ "hedge_cvar_c_minus_s_point.n500_tri.low") }} and
  {{ f(H ~ "hedge_cvar_c_minus_s_point.n500_tri.high") }} pp) [D-063, D-064].
- **The cost schedule sat outside the hashed freeze inputs.** It was unchanged after the
  protocol was frozen; the red-team review recorded this as a disclosed limit [D-110].
- **The downside model has no skill beyond recent volatility.** Its ranking score on
  unseen data was {{ f(H ~ "downside_auc.n500.holdout") }}
  ({{ ci(H ~ "downside_auc.n500.holdout") }}); it is reported as a finding and is not used
  [D-065, D-103].
- **Monitoring is a review, not a trade.** The risk team checks the rupee-led stress state
  each trading day after the FBIL fixing and reports a trip to the committee, which reviews
  exposure and stress tests at its next meeting. Before any hedge is authorised the
  committee needs executable instrument terms (contract, basis, margin, roll) that the
  study did not model [D-126].
- **Domestic committee only.** The tests assume an INR portfolio hedged with Nifty
  derivatives. Currency hedging, and the foreign-investor case, were not tested
  [D-017, D-032].

## Foreknowledge and pre-registration

Tests, thresholds and the headline rule were frozen and hashed before any decision
experiment read data after 2023, and the code refuses otherwise. The seal prevents tuning
on the holdout; it cannot remove what the designers already knew of the period's broad
history, such as the 2026 oil spike and the rupee's weakness [D-014, D-072,
`docs/methodology.md`].

## Policy and regime change

RBI intervention damps rupee moves, administered fuel prices and excise changes damp
crude's pass-through, and the RBI foreign-exchange measures of 10 October 2026 fall
inside the holdout. The RBI raised the policy repo rate on 4 December 2026, after the
analytical cutoff, so the data cannot show how the relationships behave under the new
stance [R-039, R-041].

## AI-assisted parts

Event annotations are verified against primary sources but are coincident with moves,
not explanations of them. The event proposer had seen the seed list, so recall measures
coverage of that list; one event's publisher page could not be opened at re-check and is
in the owner's spot-check [D-105, D-107]. The commentary is drafted by an LLM under five
code gates; the edited final text passes the same gates, and every edit is listed in the
edit record [D-116]. How AI was used is set out in the
[AI usage note](ai_usage_note.md).

## Licences

Nifty index, FBIL and EIA data are licensed by their publishers and are not
redistributed; the public repository holds code, metadata and synthetic fixtures. The
built dashboard embeds derived returns and ships only in the private evaluator package.
VIX levels and changes stay in local storage [D-019, D-027, D-085, `LICENSING.md`].
