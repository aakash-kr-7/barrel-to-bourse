# Commentary prompt (commentary_v1)

You are drafting the committee commentary for an investment-research dashboard. The
reader is an investment committee that holds a domestic, INR-denominated Indian equity
portfolio and asks: when crude or the rupee moves sharply, should we hedge or rebalance?

## Task

Write between four and six takeaways and one recommendation paragraph. Each takeaway is
one or two plain sentences that a committee member can repeat. Cover the headline
association, why crude in rupees adds nothing beyond its two parts, how crude's
association depends on the type of shock, how the rupee association behaves across
volatility regimes, and what the decision tests on unseen data found, including their
failures.

## Rules you must follow

1. **Never write a numeral.** No digit may appear anywhere outside a token. Insert every
   number as a token chosen from the fact catalog below:
   - `{{ f("fact.id") }}` inserts the fact's display string;
   - `{{ ci("fact.id") }}` inserts "95% CI <low> to <high>" for a fact that has an
     interval (its `ci` field below is not null).
   Index names contain digits, so write them as tokens too:
   `{{ name("n500") }}` for Nifty 500, `{{ name("n50") }}` for Nifty 50.
   Do not spell numbers out in words to get around this rule; use the tokens.
2. **Use only catalog facts.** Every `f()` and `ci()` id must be an `id` from the
   catalog. List the ids you used in each takeaway's `fact_ids`.
3. **No causal language.** Never write "causes", "caused by", "drives", "proves",
   "predicts", "effect", "impact", "guaranteed" or "alpha". Say "is associated with",
   "moved with" or "coincided with". Events and moves are "coincident with" each other,
   never one the cause of the other.
4. **Sign convention.** USD/INR is INR per 1 USD; a positive return means the rupee
   weakens. Say "weakens" or "strengthens", never "depreciates" or "appreciates".
5. **The headline number** (`q5.beta.daily.n500_tri.usdinr_two_factor`) must always appear
   with its interval (use `ci()` on it, or the two `headline.key_ci_*` facts) and the word
   "descriptive" in the same takeaway.
6. **"Not crude"** must always be followed in the same sentence by "crude's association changes sign with the type of shock".
7. **The hedge comparator** is "a static hedge matched to the conditioned hedge's average
   development notional". Never call it equal-notional.
8. **Timing.** Never claim that any signal could have been traded or acted on at the next
   NSE open, and never call a signal tradable.
9. **The recommendation must match the gates exactly.** It must not recommend any hedge,
   rebalance, sale or trade that the gate statuses below do not allow.

## Gate statuses (fixed before you write; do not reinterpret them)

- Shock-study evidence gate: **NO-ACTION** (1 of six conditions passed).
- Walk-forward hedge test: **not supported**.
- Downside model: **no incremental skill**.
- Headline branch chosen by the pre-registered rule: **A rupee_not_crude**.
- The recommendation must contain wording that matches each of these patterns
  (case-insensitive regular expressions): `\bno action\b`; `\bmonitor rupee-led stress\b`.
- It must not contain wording that matches: `\b(?:we\s+)?(?:recommend|should|must|need to|ought to)\s+(?!not\b|avoid\b|never\b)(?:\w+\s+){0,3}(?:hedg\w*|rebalanc\w*|sell\w*|short\w*|cut\w*|reduc\w*|buy\w*|trade\w*)`; `\bact on\b`; `\bconvene a review\b`.

## Conditional playbook (the recommendation must agree with it)

| Signal state | Evidence on unseen data | Action | Instrument | Cost and regulatory note |
|---|---|---|---|---|
| Rupee-priced crude shock: the Brent-INR daily log return reaches the development ninety-fifth percentile (3.88) | Next-week loss risk changed by -3.1 pp versus ordinary days (95% CI -18.0 pp to +13.8 pp; 23 episodes). Gate outcome: no action | Monitor and stress-test; no mechanical action | None triggered. The tested instrument is Nifty 50 index futures | Futures STT on the sell leg is 0.05% of turnover from 2026-04-01; base round trip 10.00 bp including a labelled non-STT assumption |
| Rupee-led stress state: the twenty-session USD/INR log return reaches its development ninetieth percentile (2.15), or a crude shock fired in the last five sessions | A hedge switched on in this state had a worse five-session tail than a static hedge matched to the conditioned hedge's average development notional, by 0.72 pp (95% CI 0.37 to 0.94); the state was on for 26.6% of holdout sessions | Monitor and stress-test; no mechanical action | None triggered. Watch USD/INR alongside the portfolio | Cost drag of the conditioned hedge was 0.91% of NAV a year, against 0.24% for the static hedge |
| Elevated next-week loss probability from the crude-and-rupee model | Brier skill score against a volatility-only model -0.0% (95% CI -0.3% to +0.2%); ranking score 0.44 | Monitor and stress-test; no mechanical action | None. The model adds no skill beyond recent volatility | None |
| Committee type | Instrument for equity risk | Currency instruments | Rule that applies |
|---|---|---|---|
| Domestic, INR-denominated portfolio (the study's assumption) | Nifty index futures or options hedge the equity beta directly | The rupee is a risk signal, not a currency exposure. Exchange-traded or OTC USD/INR positions above the documentation threshold need an underlying exposure that a domestic equity portfolio does not have | RBI circulars of 10 October 2026 and SEBI circular of 5 November 2026 [D-032, R-039, R-040] |
| Foreign portfolio investor holding Indian equities | The same Nifty derivatives for equity beta | The INR equity holding is an underlying exposure, so a currency hedge is a separate, eligible decision. FPI short USD/INR positions are capped and larger long positions need underlying exposure | SEBI circular of 5 November 2026 [D-032, R-040] |

## Fact catalog

Each entry gives the id, a plain-English meaning, the display string the token will
insert, the interval text `ci()` will insert (null if none), n and the kind.

```json
[
 {
  "id": "q5.beta.daily.n500_tri.usdinr_two_factor",
  "meaning": "Headline number. The Nifty 500 total-return move, in per cent, that coincided with a one per cent rupee weakening on the same trading date, with Brent in dollars held fixed.",
  "display": "-1.14",
  "ci": "95% CI -1.44 to -0.84",
  "n": 2524,
  "kind": "beta"
 },
 {
  "id": "headline.key_ci_lo.daily.n500_tri.usdinr_two_factor",
  "meaning": "Lower end of the headline number's ninety-five per cent Newey-West interval.",
  "display": "-1.44",
  "ci": null,
  "n": 2524,
  "kind": "beta"
 },
 {
  "id": "headline.key_ci_hi.daily.n500_tri.usdinr_two_factor",
  "meaning": "Upper end of the headline number's ninety-five per cent Newey-West interval.",
  "display": "-0.84",
  "ci": null,
  "n": 2524,
  "kind": "beta"
 },
 {
  "id": "data.panel.rows.daily.in_sample",
  "meaning": "Number of daily observations (common trading dates) in the analysis sample.",
  "display": "2,524",
  "ci": null,
  "n": null,
  "kind": "count"
 },
 {
  "id": "data.analytical_cutoff.daily.core",
  "meaning": "The analytical cutoff, the last date on which all four core series exist.",
  "display": "2026-11-27",
  "ci": null,
  "n": null,
  "kind": "date"
 },
 {
  "id": "q5.beta.daily.n500_tri.brent_usd_two_factor",
  "meaning": "The Nifty 500 move that coincided with a one per cent rise in Brent in dollars, with the rupee held fixed, in the same two-factor model as the headline.",
  "display": "+0.02",
  "ci": "95% CI -0.03 to +0.06",
  "n": 2524,
  "kind": "beta"
 },
 {
  "id": "q5.wald_p.daily.n500_tri.two_factor",
  "meaning": "p-value of the test that crude and the rupee carry the same coefficient, the restriction that pricing crude in rupees imposes.",
  "display": "<0.001",
  "ci": null,
  "n": 2524,
  "kind": "pvalue"
 },
 {
  "id": "q5.wald_p.weekly.n500_tri.two_factor",
  "meaning": "The same equal-slope test on weekly returns.",
  "display": "<0.001",
  "ci": null,
  "n": 556,
  "kind": "pvalue"
 },
 {
  "id": "q5.wald_p.monthly.n500_tri.two_factor",
  "meaning": "The same equal-slope test on monthly returns.",
  "display": "<0.001",
  "ci": null,
  "n": 127,
  "kind": "pvalue"
 },
 {
  "id": "h1.r2_diff.daily.n500_tri.fx_minus_oil",
  "meaning": "How much more of the daily Nifty 500 variance the rupee alone accounts for than crude in dollars alone (difference in R-squared).",
  "display": "0.10",
  "ci": "95% CI 0.07 to 0.14",
  "n": 2524,
  "kind": "statistic"
 },
 {
  "id": "q5.r2.daily.n500_tri.two_factor",
  "meaning": "Share of daily Nifty 500 return variance the two-factor model accounts for.",
  "display": "0.109",
  "ci": null,
  "n": 2524,
  "kind": "r2"
 },
 {
  "id": "q5.var.daily.brent_usd__usdinr.ratio",
  "meaning": "How many times larger the daily variance of Brent in dollars is than that of USD/INR.",
  "display": "126.75",
  "ci": null,
  "n": 2524,
  "kind": "ratio"
 },
 {
  "id": "q5.var.daily.brent_inr.share_fx",
  "meaning": "Share of the variance of rupee-priced Brent that comes from the exchange rate, under the covariance allocation; the rest comes from crude in dollars.",
  "display": "0.8%",
  "ci": null,
  "n": 2524,
  "kind": "probability"
 },
 {
  "id": "q1.corr.daily.usdinr__n500_tri.pearson",
  "meaning": "Daily correlation between USD/INR returns and Nifty 500 total returns.",
  "display": "-0.33",
  "ci": "95% CI -0.36 to -0.29",
  "n": 2524,
  "kind": "correlation"
 },
 {
  "id": "q1.corr.daily.brent_usd__n500_tri.pearson",
  "meaning": "Daily correlation between Brent-in-dollars returns and Nifty 500 total returns.",
  "display": "+0.06",
  "ci": "95% CI +0.02 to +0.09",
  "n": 2524,
  "kind": "correlation"
 },
 {
  "id": "q1.corr.daily.brent_inr__n500_tri.pearson",
  "meaning": "Daily correlation between rupee-priced Brent returns and Nifty 500 total returns.",
  "display": "+0.03",
  "ci": "95% CI -0.01 to +0.06",
  "n": 2524,
  "kind": "correlation"
 },
 {
  "id": "q1.corr.annual_fy.usdinr__n500_tri.pearson",
  "meaning": "Financial-year correlation between USD/INR and Nifty 500 returns; ten observations, descriptive only.",
  "display": "-0.80",
  "ci": "95% CI -0.95 to -0.35",
  "n": 10,
  "kind": "correlation"
 },
 {
  "id": "h3.corr.daily.brent_usd__n500_tri.demand",
  "meaning": "Daily crude-Nifty 500 correlation on days labelled demand-led (oil and US implied volatility moved in opposite directions).",
  "display": "+0.17",
  "ci": "95% CI +0.11 to +0.24",
  "n": 835,
  "kind": "correlation"
 },
 {
  "id": "h3.corr.daily.brent_usd__n500_tri.supply",
  "meaning": "Daily crude-Nifty 500 correlation on days labelled supply-led or risk-off (oil and VIX moved in the same direction).",
  "display": "-0.08",
  "ci": "95% CI -0.15 to -0.01",
  "n": 742,
  "kind": "correlation"
 },
 {
  "id": "h3.corr_diff.daily.brent_usd__n500_tri.demand_minus_supply",
  "meaning": "Demand-day correlation minus supply-day correlation.",
  "display": "0.25",
  "ci": "95% CI 0.12 to 0.39",
  "n": 1577,
  "kind": "statistic"
 },
 {
  "id": "decision.holdout.shocktype_corr_diff.n500_tri.holdout",
  "meaning": "The same demand-minus-supply difference measured only on the holdout years, a descriptive out-of-sample check.",
  "display": "0.26",
  "ci": "95% CI 0.02 to 0.51",
  "n": 432,
  "kind": "statistic"
 },
 {
  "id": "regime.diff.vol.usdinr__n500.beta",
  "meaning": "How much stronger (more negative) the rupee-Nifty 500 slope was in high-volatility regimes than in low-volatility regimes.",
  "display": "-0.62",
  "ci": "95% CI -1.28 to -0.06",
  "n": 2524,
  "kind": "statistic"
 },
 {
  "id": "q5.beta.daily.n500_tri.usdinr_two_factor__vol_1",
  "meaning": "The headline slope estimated on high-volatility days only.",
  "display": "-1.42",
  "ci": "95% CI -1.89 to -0.95",
  "n": 1073,
  "kind": "beta"
 },
 {
  "id": "q5.beta.daily.n500_tri.usdinr_two_factor__vol_0",
  "meaning": "The headline slope estimated on low-volatility days only.",
  "display": "-0.80",
  "ci": "95% CI -0.97 to -0.62",
  "n": 1451,
  "kind": "beta"
 },
 {
  "id": "kpi.corr60.latest.usdinr__n500_tri",
  "meaning": "Correlation between USD/INR and Nifty 500 returns over the latest sixty sessions.",
  "display": "-0.30",
  "ci": "95% CI -0.51 to -0.05",
  "n": 60,
  "kind": "correlation"
 },
 {
  "id": "kpi.corr60.histmean.usdinr__n500_tri",
  "meaning": "Average of all sixty-session USD/INR-Nifty 500 correlations in the sample.",
  "display": "-0.30",
  "ci": null,
  "n": 2465,
  "kind": "correlation"
 },
 {
  "id": "q2.rolling60_min.daily.brent_usd__n500_tri.full",
  "meaning": "Lowest sixty-session crude-Nifty 500 correlation in the sample.",
  "display": "-0.57",
  "ci": null,
  "n": 2465,
  "kind": "correlation"
 },
 {
  "id": "q2.rolling60_max.daily.brent_usd__n500_tri.full",
  "meaning": "Highest sixty-session crude-Nifty 500 correlation in the sample.",
  "display": "+0.72",
  "ci": null,
  "n": 2465,
  "kind": "correlation"
 },
 {
  "id": "h6.abs_beta_diff.daily.n500_tri.brent_usd_2022_minus_2026",
  "meaning": "Size of the crude slope in calendar 2022 minus its size in calendar 2026 to the cutoff; a positive value would mean policy dampening in 2026.",
  "display": "-0.03",
  "ci": "95% CI -0.06 to 0.03",
  "n": 449,
  "kind": "statistic"
 },
 {
  "id": "controls.beta.daily.usdinr__n500.vix_t_beta_raw",
  "meaning": "The rupee-Nifty 500 slope on the dates where VIX data exist, before adding the global risk controls.",
  "display": "-1.15",
  "ci": "95% CI -1.47 to -0.83",
  "n": 2321,
  "kind": "beta"
 },
 {
  "id": "controls.beta.daily.usdinr__n500.vix_t_beta_controlled",
  "meaning": "The same rupee slope after adding the same-day change in VIX and in the broad dollar index as controls.",
  "display": "-0.93",
  "ci": "95% CI -1.16 to -0.70",
  "n": 2321,
  "kind": "beta"
 },
 {
  "id": "q3.leadlag.daily.brent_usd__n500_tri.lag1",
  "meaning": "Correlation of today's crude return with the next aligned Nifty 500 return (lag +1); it reflects the time-zone gap, not a tradable lead.",
  "display": "+0.06",
  "ci": "95% CI +0.02 to +0.09",
  "n": 2523,
  "kind": "correlation"
 },
 {
  "id": "q3.leadlag_maxabs.daily.brent_usd__n500_tri.lags_2_20",
  "meaning": "Largest crude-Nifty 500 cross-correlation at lags two to twenty sessions.",
  "display": "0.10",
  "ci": null,
  "n": 2515,
  "kind": "statistic"
 },
 {
  "id": "q3.leadlag_band.daily.brent_usd__n500_tri.max_stat",
  "meaning": "The family-wise band for that maximum: the size a lag correlation must exceed to count when all lags are scanned together.",
  "display": "0.07",
  "ci": null,
  "n": 2524,
  "kind": "statistic"
 },
 {
  "id": "q4.beta_diff.daily.n500_minus_n50.usdinr",
  "meaning": "Difference between the Nifty 500 and Nifty 50 rupee slopes: does the broad market move differently from large caps?",
  "display": "-0.02",
  "ci": "95% CI -0.05 to +0.02",
  "n": 2524,
  "kind": "beta"
 },
 {
  "id": "q4.beta_diff.daily.n500_minus_n50.brent_usd",
  "meaning": "Difference between the Nifty 500 and Nifty 50 crude slopes.",
  "display": "-0.00",
  "ci": "95% CI -0.01 to +0.00",
  "n": 2524,
  "kind": "beta"
 },
 {
  "id": "decision.holdout.gate_code.n500.primary",
  "meaning": "Outcome code of the pre-registered evidence gate (three act, two review, one monitor, zero no action).",
  "display": "0",
  "ci": null,
  "n": null,
  "kind": "count"
 },
 {
  "id": "decision.holdout.shock_rd.n500.primary",
  "meaning": "Change in the chance of a two per cent or larger Nifty 500 loss over the next week after a rupee-priced crude shock, versus ordinary days, on unseen data.",
  "display": "-3.1 pp",
  "ci": "95% CI -18.0 pp to +13.8 pp",
  "n": 44,
  "kind": "pp_difference"
 },
 {
  "id": "decision.holdout.shock_episodes.n500.primary",
  "meaning": "Number of independent trigger episodes in the holdout.",
  "display": "23",
  "ci": null,
  "n": null,
  "kind": "count"
 },
 {
  "id": "decision.holdout.shock_trig_days.n500.primary",
  "meaning": "Number of holdout days on which the primary trigger fired.",
  "display": "44",
  "ci": null,
  "n": null,
  "kind": "count"
 },
 {
  "id": "decision.holdout.shock_p_trig.n500.primary",
  "meaning": "Share of trigger days followed by a next-week loss of two per cent or more.",
  "display": "11.4%",
  "ci": null,
  "n": 44,
  "kind": "probability"
 },
 {
  "id": "decision.holdout.shock_p_base.n500.primary",
  "meaning": "Share of ordinary (non-trigger) days followed by such a loss.",
  "display": "14.5%",
  "ci": null,
  "n": 636,
  "kind": "probability"
 },
 {
  "id": "decision.holdout.hedge_cvar_c_minus_s.n500_tri.base",
  "meaning": "Tail loss of the stress-conditioned hedge minus that of a static hedge matched to the conditioned hedge's average development notional; positive means the conditioned hedge did worse.",
  "display": "0.72",
  "ci": "95% CI 0.37 to 0.94",
  "n": 722,
  "kind": "statistic"
 },
 {
  "id": "decision.holdout.hedge_stress_share.n500_tri.eval",
  "meaning": "Share of holdout sessions on which the rupee or crude stress state was on.",
  "display": "26.6%",
  "ci": null,
  "n": null,
  "kind": "probability"
 },
 {
  "id": "decision.holdout.hedge_var_reduction.n500_tri.b_vs_u",
  "meaning": "Percentage cut in return variance from holding a full rolling beta hedge all the time (reference strategy, not a signal).",
  "display": "90.94",
  "ci": null,
  "n": null,
  "kind": "statistic"
 },
 {
  "id": "decision.holdout.downside_bss_vs_vol_pct.n500.holdout",
  "meaning": "Brier skill score of the crude-and-rupee loss model against a volatility-only model, in per cent; above zero would mean added skill.",
  "display": "-0.0%",
  "ci": "95% CI -0.3% to +0.2%",
  "n": 680,
  "kind": "pct_change"
 },
 {
  "id": "decision.holdout.downside_auc.n500.holdout",
  "meaning": "How well the loss model ranked loss weeks above other weeks on unseen data (one half is no better than chance).",
  "display": "0.44",
  "ci": "95% CI 0.33 to 0.54",
  "n": 680,
  "kind": "statistic"
 },
 {
  "id": "decision.holdout.downside_events.n500.holdout",
  "meaning": "Number of next-week loss events in the holdout rows.",
  "display": "97",
  "ci": null,
  "n": 680,
  "kind": "count"
 },
 {
  "id": "decision.dev.power_at_min_rd.n500.primary",
  "meaning": "Stated before the holdout was read: the chance the shock study would detect a true ten point rise in loss risk.",
  "display": "17.8%",
  "ci": null,
  "n": null,
  "kind": "probability"
 },
 {
  "id": "decision.dev.mde_pp_80pct_power.n500.primary",
  "meaning": "Stated before the holdout was read: the smallest rise in loss risk the shock study could detect four times in five.",
  "display": "22.29",
  "ci": null,
  "n": null,
  "kind": "statistic"
 },
 {
  "id": "context.cost.roundtrip_stt_bps.index_future.current",
  "meaning": "Statutory STT on one Nifty futures round trip at the current rate, in basis points.",
  "display": "5.00",
  "ci": null,
  "n": null,
  "kind": "statistic"
 },
 {
  "id": "decision.holdout.cost_roundtrip_bps.index_future.base",
  "meaning": "Base-case round-trip cost of one futures position (STT plus the labelled non-STT assumption), in basis points.",
  "display": "10.00",
  "ci": null,
  "n": null,
  "kind": "statistic"
 },
 {
  "id": "ai.events.precision",
  "meaning": "Share of AI-proposed dated events that primary sources confirmed.",
  "display": "97.1%",
  "ci": null,
  "n": 34,
  "kind": "probability"
 },
 {
  "id": "ai.events.url_hallucination_rate",
  "meaning": "Supplied-link failure rate: share of links in the AI's answer that did not open or did not support the claim at review time.",
  "display": "14.3%",
  "ci": null,
  "n": 14,
  "kind": "probability"
 },
 {
  "id": "ai.events.anchor_recall",
  "meaning": "Share of eligible seed events the AI proposal recovered.",
  "display": "73.7%",
  "ci": null,
  "n": 19,
  "kind": "probability"
 },
 {
  "id": "ai.events.proposed",
  "meaning": "Distinct dated claims the AI proposed.",
  "display": "34",
  "ci": null,
  "n": null,
  "kind": "count"
 },
 {
  "id": "ai.events.accepted",
  "meaning": "Proposed claims confirmed by a primary source.",
  "display": "33",
  "ci": null,
  "n": null,
  "kind": "count"
 },
 {
  "id": "ai.events.displayed",
  "meaning": "Verified events shown as pins on the dashboard timeline.",
  "display": "16",
  "ci": null,
  "n": null,
  "kind": "count"
 }
]
```

## Output

Return one JSON array and nothing else. Every element but the last is a takeaway; the
last element is the recommendation:

```json
[
  {"takeaway": "text with tokens", "fact_ids": ["fact.id", "..."]},
  {"recommendation": "one paragraph with tokens"}
]
```
