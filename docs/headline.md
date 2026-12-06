{%- set B = "q5.beta.daily.n500_tri.usdinr_two_factor" -%}
{%- set LO = "headline.key_ci_lo.daily.n500_tri.usdinr_two_factor" -%}
{%- set HI = "headline.key_ci_hi.daily.n500_tri.usdinr_two_factor" -%}
{%- set D = "decision.holdout." -%}
---
branch: "A rupee_not_crude"
sentence: "It is the rupee, not crude. For every 1% the rupee weakens, the Nifty 500 moved {{ f(B) }}% on the same trading date with Brent in dollars held fixed, while crude's correlation with the market changed sign between days sorted by the signs of Brent and the US VIX (H3 held; descriptive)."
key_fact_id: "{{ B }}"
ci_fact_ids: ["{{ LO }}", "{{ HI }}"]
action: "NO-ACTION"
action_sentence: "No action. The rupee association above is same-date, not a trading signal. After crude shocks in rupees, next-week loss risk on 2024–26 data we had not looked at changed by {{ f(D ~ 'shock_rd.n500.primary') }} ({{ ci(D ~ 'shock_rd.n500.primary', 'likely range') }}), a range spanning harm and benefit, so it neither supports a trade nor rules out harm. Monitor rupee-led stress; the decision tests do not support a mechanical rebalance."
confidence_line: "Descriptive association, not a causal estimate: likely range (95% confidence interval) {{ f(LO) }}% to {{ f(HI) }}% over {{ f('data.panel.rows.daily.in_sample') }} daily observations."
---
# Headline

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

**It is the rupee, not crude.** For every 1% the rupee weakens, the Nifty 500
moved {{ f(B) }}% on the same trading date with Brent in dollars held fixed (likely
range, meaning the 95% confidence interval, runs from {{ f(LO) }}% to {{ f(HI) }}%
over {{ f('data.panel.rows.daily.in_sample') }} daily observations; it does not
adjust for choosing this headline). This is a
descriptive association, not a causal estimate. Crude's own
coefficient in the same model is {{ f('q5.beta.daily.n500_tri.brent_usd_two_factor') }}
and its likely range includes zero. Crude's correlation with the market
changed sign between two kinds of day, sorted by the signs of Brent and the
US-close VIX: {{ f('h3.corr.daily.brent_usd__n500_tri.demand') }}
({{ ci('h3.corr.daily.brent_usd__n500_tri.demand', 'likely range') }}, {{ nobs('h3.corr.daily.brent_usd__n500_tri.demand') }} days)
when they moved in opposite directions (the demand proxy) and
{{ f('h3.corr.daily.brent_usd__n500_tri.supply') }}
({{ ci('h3.corr.daily.brent_usd__n500_tri.supply', 'likely range') }}, {{ nobs('h3.corr.daily.brent_usd__n500_tri.supply') }} days)
when they moved together (the supply or risk-off proxy). This sign-change
clause rests on H3, which held on these data (row B below); the frozen branch A
sentence does not itself test H3. The VIX sign is known only after the US close,
so the proxy describes past days and does not identify an oil supply shock.

**Action: no action; monitor rupee-led stress.** The decision tests on 2024–26
data we had not looked at do not support a mechanical hedge or rebalance. After crude shocks in
rupees, next-week loss risk changed by {{ f(D ~ 'shock_rd.n500.primary') }}
({{ ci(D ~ 'shock_rd.n500.primary', 'likely range') }}): the range spans harm and benefit,
so declining a trade rests on the evidence bar not being met, not on harm being
ruled out.

## Where the number comes from

The headline number is the USD/INR sensitivity from a two-factor regression of
daily Nifty 500 total-return index log returns on Brent-USD and USD/INR log returns,
on common trading dates from the analysis start to the analytical cutoff of
{{ f('data.analytical_cutoff.daily.core') }}. Returns are log returns times one
hundred, computed after the inner join. The likely range uses Newey–West standard
errors. It comes from the Q5 nested-model table, and the fact is
`{{ B }}` [D-005, D-011, D-053]. It is a descriptive, full-sample result.

## How the pre-registered rule chose this headline

The rule in the frozen protocol tests four branches in order and takes the first
that holds [D-068].

| Branch | Condition | Evidence | Result |
|---|---|---|---|
| A rupee, not crude | H1 and H2 supported | USD/INR-only R² exceeds Brent-USD-only R² by {{ f('h1.r2_diff.daily.n500_tri.fx_minus_oil') }}, likely range above zero (H1). The two-factor model beats Brent-INR alone on the Wald test and on AIC at daily, weekly and monthly frequency (H2). | **Chosen** |
| B classify the shock | H3 supported | Demand-minus-supply correlation difference {{ f('h3.corr_diff.daily.brent_usd__n500_tri.demand_minus_supply') }}, likely range above zero, opposite signs. | Holds; ranked after A |
| C signal passed | threshold ACT or hedge supported | Test-period threshold outcome is no action; the stress-conditioned hedge's tail loss exceeded the static hedge's by {{ f(D ~ 'hedge_cvar_c_minus_s.n500_tri.base') }} percentage points. | Does not hold |
| D monitor | otherwise | Fallback. | Not reached |

The action attached to branch A is capped by the decision tests: neither the
shock threshold nor the hedge test passed, so the action is "monitor rupee-led stress; the
decision tests do not support a mechanical rebalance".

## The decision tests on 2024–26 data we had not looked at

These three tests were fixed before the 2024–26 data were read and were run once.

- **Shock study.** {{ f(D ~ 'shock_trig_days.n500.primary') }} trigger days in
  {{ f(D ~ 'shock_episodes.n500.primary') }} episodes. The risk difference in
  next-week loss was {{ f(D ~ 'shock_rd.n500.primary') }}, with a likely range whose
  lower end is {{ f(D ~ 'shock_rd_ci_lo.n500.primary') }}. Outcome: **no
  action**. The protocol's sentence for this outcome is "No action: trigger days
  were not followed by higher loss risk out of sample."
- **Hedge test.** The stress-conditioned hedge did not reduce five-session tail
  loss relative to a static hedge matched to the conditioned hedge's average
  development notional.
- **Downside model.** No better than a simple baseline of recent volatility.

## Reading limits

- The headline is a same-date association, not a cause. Rupee weakness and
  equity losses can both reflect the same risk-off flows. On the dates with
  VIX data, controlling for the same-day change in VIX shrinks the one-factor
  rupee coefficient from
  {{ f('controls.beta.daily.usdinr__n500.vix_t_beta_raw') }} to
  {{ f('controls.beta.daily.usdinr__n500.vix_t_beta_controlled') }}, and its
  interval still excludes zero; global risk appetite explains part of the
  link, not all of it.
- The four series close at different times of day (FBIL near midday IST, NSE at
  the close, Brent at the London close). Same-date returns are not simultaneous.
- "Not crude" means crude's linear same-day coefficient is indistinguishable
  from zero once the rupee is in the model. It does not mean crude never
  matters: its correlation is positive on days when Brent and the VIX move in
  opposite directions and negative when they move together, and the two cancel
  on average.
- The demand and supply labels are descriptive buckets built from same-day
  market moves, not identified shocks.
- The trigger tests and replay use observation dates. There is no evidence that
  the public Brent print was available before the next NSE open.
- A day on which the rupee weakens by a whole per cent is rare; the coefficient
  scales a typical move down in proportion.
