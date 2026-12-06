{%- set H = "decision.holdout." -%}
{%- set gate = fv(H ~ "gate_code.n500.primary") -%}
{%- set hedge = fv(H ~ "hedge_verdict_code.n500_tri.c_vs_s") -%}
{%- set skill = fv(H ~ "downside_verdict_code.n500.holdout") -%}
{%- set gate_name = {3: "act", 2: "review", 1: "monitor", 0: "no action"}[gate] -%}
{%- macro act(passed, text) -%}{% if passed %}{{ text }}{% else %}Monitor and stress-test; no mechanical action{% endif %}{%- endmacro -%}
{%- macro gate_act() -%}{% if gate == 3 %}Cut equity beta with Nifty futures at the next NSE open, sized by the walk-forward beta{% elif gate == 2 %}Convene a review when it fires; no mechanical rule{% else %}Monitor and stress-test; no mechanical action{% endif %}{%- endmacro -%}
# Conditional playbook

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

This playbook turns the pre-registered decision tests into what the committee
does when each alert turns on. It is built only from the three confirmatory tests
on 2024–26 data we had not looked at (2024-01-01 to the analytical cutoff,
{{ f("data.analytical_cutoff.daily.core") }}) and the cost and regulatory table.
A row whose test did not clear its threshold says "monitor and stress-test"; it does not
prescribe a trade [D-062, D-068, D-112].

**Standing recommendation: no action; monitor rupee-led stress.** The decision
tests do not support a mechanical hedge or rebalance.

**Who watches, and when.** The risk team owns the check. The monitoring rule has
two alerts, and they arrive at different times [D-063, D-126]:

- **Rupee alert.** The twenty-session USD/INR log return against its development
  ninetieth percentile ({{ f("protocol.stress_fx20.daily.usdinr.q90") }}%). It is
  known each trading day once FBIL publishes the reference rate, near 13:00 IST.
- **Crude alert.** Whether the Brent-INR daily log return reached its development
  ninety-fifth percentile ({{ f("protocol.threshold.daily.brent_inr.q95") }}%) on
  any of the last five aligned sessions. It needs EIA's London-close Brent print
  for each of those sessions. Those prints come after the NSE close, sometimes
  days later, and the study has no evidence of when each was public. Until all
  five are in, the crude alert is **pending**.

Each trading day after the fixing the risk team reports three things: the rupee
alert (on or off), the crude alert (on, off or pending, with the latest EIA date it
used), and the last combined alert status with both checks complete, with its date. The
historical rule is unchanged; only the reporting separates what is known from
what is still pending. The committee reviews exposure and stress tests at its
next meeting when either alert is on; nothing is traded mechanically. What
would change this instruction: a new registered test on fresh data that clears
its threshold.

**Worked example: 27 November 2026.** At the FBIL fixing the twenty-session USD/INR
return was below its {{ f("protocol.stress_fx20.daily.usdinr.q90") }}% threshold,
so the rupee alert was off. Brent for 27 November is set at the London close, after
the NSE close, so the crude alert was pending. Once the 25 November print was in,
Brent in rupees had risen {{ f("protocol.threshold.daily.brent_inr.q95") }}% or
more that day, so the crude alert—and with it the combined alert—turned on for
25 November to 27 November. The report reads "Rupee alert off; crude alert on from
25 November; review alert on". The committee reviews exposure at its next meeting and does not
trade: after such shocks, next-week loss risk changed by
{{ f(H ~ "shock_rd.n500.primary") }} ({{ ci(H ~ "shock_rd.n500.primary", "likely range") }}),
a range that spans harm and benefit. (Checked on the aligned daily panel,
`data/final/dataset_daily.parquet`, rows dated 2026-11-25 to 2026-11-27.)

## Playbook

| Alert status | Evidence on 2024–26 data we had not looked at | Action | Instrument | Cost and regulatory note |
|---|---|---|---|---|
| Rupee-priced crude shock: the Brent-INR daily log return reaches the development ninety-fifth percentile ({{ f("protocol.threshold.daily.brent_inr.q95") }}%) | Next-week loss risk changed by {{ f(H ~ "shock_rd.n500.primary") }} versus ordinary days ({{ ci(H ~ "shock_rd.n500.primary", "likely range") }}; {{ f(H ~ "shock_episodes.n500.primary") }} episodes). Threshold outcome: {{ gate_name }} | {{ gate_act() }} | None triggered. The test proxied Nifty 50 index futures by the Nifty 50 price index, with no basis, carry, margin or expiry; it is not evidence that a live futures hedge is executable at these terms | Futures STT on the sell leg is {{ f("context.cost.stt_sell_pct.index_future.from_2026_04_01") }}% of turnover from 2026-04-01; base round trip {{ f(H ~ "cost_roundtrip_bps.index_future.base") }} bp including a labelled non-STT assumption |
| Rupee-led stress alert: the twenty-session USD/INR log return reaches its development ninetieth percentile ({{ f("protocol.stress_fx20.daily.usdinr.q90") }}%), or a crude shock fired in the last five sessions | A hedge switched on when this alert was on had a worse five-session tail than a static hedge matched to the conditioned hedge's average development notional, by {{ f(H ~ "hedge_cvar_c_minus_s.n500_tri.base") }} percentage points ({{ ci(H ~ "hedge_cvar_c_minus_s.n500_tri.base", "likely range") }}); the alert was on for {{ f(H ~ "hedge_stress_share.n500_tri.eval") }} of 2024–26 test sessions | {{ act(hedge == 1, "Hedge rupee-led drawdowns with Nifty futures while the alert is on") }} | None triggered. Watch USD/INR alongside the portfolio | Cost drag of the conditioned hedge was {{ f(H ~ "hedge_cost_drag.n500_tri.c") }}% of NAV a year, against {{ f(H ~ "hedge_cost_drag.n500_tri.s") }}% for the static hedge |
| Elevated next-week loss probability from the crude-and-rupee model | Comparison against a simple volatility-only baseline {{ f(H ~ "downside_bss_vs_vol_pct.n500.holdout") }} ({{ ci(H ~ "downside_bss_vs_vol_pct.n500.holdout", "likely range") }}); ranking score {{ f(H ~ "downside_auc.n500.holdout") }} | {% if skill == 1 %}Use the probability as a review trigger{% else %}Ignore the flag on its own: no analyst work and no trade{% endif %} | None. The model is no better than a simple baseline of recent volatility | None |

Thresholds in the first two rows are log returns in per cent, daily for Brent-INR
and over twenty sessions for USD/INR. **Model row:** a model flag on its own triggers no analyst work and no
trade, because the model is no better than a simple baseline of recent volatility; the brief says
the same. Routine monitoring and stress tests continue under the stress-alert
row.

## What each row rests on

- **Crude shock row.** Facts `decision.holdout.shock_rd.n500.primary`,
  `decision.holdout.shock_episodes.n500.primary`,
  `decision.holdout.gate_code.n500.primary` and the six
  `decision.holdout.gate_pass.n500.*` conditions. Only the episode-count
  condition passed. A stated-in-advance power calculation gave the test a
  {{ f("decision.dev.power_at_min_rd.n500.primary") }} chance of detecting a
  true ten-point rise, so "no action" means the evidence was not met, not that
  crude shocks are harmless [D-060, D-061, D-062, D-103].
- **Rupee stress row.** Facts `decision.holdout.hedge_cvar_c_minus_s.n500_tri.base`,
  `decision.holdout.hedge_stress_share.n500_tri.eval` and the cost-drag facts.
  The result held under the low and high non-STT cost assumptions
  ({{ f(H ~ "hedge_cvar_c_minus_s_point.n500_tri.low") }} and
  {{ f(H ~ "hedge_cvar_c_minus_s_point.n500_tri.high") }} pp) [D-063, D-064, D-066].
- **Model row.** Facts `decision.holdout.downside_bss_vs_vol_pct.n500.holdout`
  and `decision.holdout.downside_auc.n500.holdout`; the model card is in
  `docs/model_card_downside.md` [D-065].
- **Timing.** The tests use observation dates. The study has no evidence that
  the public Brent print was available before the next NSE open, so no row
  claims a signal that could have been traded at that open [D-110].

## Domestic committee or foreign portfolio investor

| Committee type | Instrument for equity risk | Currency instruments | Rule that applies |
|---|---|---|---|
| Domestic, INR-denominated portfolio (the study's assumption) | Nifty index futures or options hedge the equity beta directly | The rupee is a risk signal, not a currency exposure. Exchange-traded or OTC USD/INR positions above the documentation threshold need an underlying exposure that a domestic equity portfolio does not have | RBI circulars of 10 October 2026 and SEBI circular of 5 November 2026 [D-032, R-039, R-040] |
| Foreign portfolio investor holding Indian equities | The same Nifty derivatives for equity beta | The INR equity holding is an underlying exposure, so a currency hedge is a separate, eligible decision. FPI short USD/INR positions are capped and larger long positions need underlying exposure | SEBI circular of 5 November 2026 [D-032, R-040] |

**What the currency rule covers.** The SEBI and RBI rule is about INR currency
contracts, not equity-index futures. It applies to domestic clients and to
foreign portfolio investors alike: above five million US dollars of outstanding
INR currency-pair notional, aggregated across recognised exchanges, a position
needs a documented underlying exposure. A domestic equity portfolio does not
have one. For a foreign portfolio investor the Indian equity holding is that
exposure; FPI short USD/INR positions are capped, and larger long positions need
underlying Indian debt or equity exposure [D-032, R-039, R-040].

The study tested only the equity-index hedge for a domestic committee. Currency
hedging was not tested and is outside this playbook [D-017, D-032].

Costs: the {{ f("context.cost.stt_sell_pct.index_future.from_2026_04_01") }}% futures STT applies to the sell leg only and is statutory. The round-trip basis points include labelled assumptions for non-STT frictions. The table is not an executable order cost; basis, carry, margin and contract sizing are untested.

## Regulatory dates the committee should know

- RBI foreign-exchange measures of 10 October 2026, and the cash FX risk reserve clarified on 12 October 2026 [R-039].
- SEBI currency-derivatives exposure rule: 5 November 2026 [R-040].
- STT on index futures and options rose on 1 April 2026 [R-037].
- RBI raised the policy repo rate on 4 December 2026, after the analytical cutoff,
  so the study's data cannot show how the relationships behave under the new
  policy stance [R-041].
