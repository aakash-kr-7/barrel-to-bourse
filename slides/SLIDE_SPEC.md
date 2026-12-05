{%- set B = "q5.beta.daily.n500_tri.usdinr_two_factor" -%}
{%- set OIL = "q5.beta.daily.n500_tri.brent_usd_two_factor" -%}
{%- set H = "decision.holdout." -%}
{%- set E = "ai.events." -%}
# Slide specification: committee talk

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

Build spec for the deck. Ten main slides for a ten-minute talk, then an appendix. Keep
this file's fact tokens as they are: the deck build renders them from the frozen
registry with `crn.templating` (`f` value, `ci` interval, `nobs` sample size), and the
rendered deck text must pass `crn verify numcheck`. Never type a number into a slide.

## Rules for every slide

- **Title is the takeaway**: a full sentence, as written below. Do not shorten it into a
  topic label.
- **Wording** follows the signed-off headline [D-112]: "association", "moved with" or
  "coincided with", never a causal verb; the headline slope always carries its interval
  and the word "descriptive"; "not crude" is always followed by "crude's association
  changes sign with the type of shock"; the action is "no action; monitor rupee-led
  stress"; no signal is described as tradable at the next NSE open; the hedge comparator
  is "a static hedge matched to the conditioned hedge's average development notional".
- **Figures** are used as files, at their native aspect ratio. Static figures are in
  `build/figures/static/` (`uv run crn docs figures`); dashboard screenshots are in
  `build/figures/dashboard/` (built by the dashboard test run, kept out of git because
  they show licensed data). Every figure carries its own source line.
- **Footer** on every main slide: "Descriptive associations; USD/INR is INR per 1 USD."
- **Type**: IBM Plex Sans, the dashboard palette (`dashboard/src/styles/tokens.css`).
  Body text no smaller than eighteen points.
- **Timing**: seconds per slide are given; the main talk totals five hundred and eighty
  seconds, leaving a short buffer inside ten minutes. The speaker script is
  `slides/speaker_notes.md`.

## Main slides

### 1. Headline and action

- **Title:** It is the rupee, not crude, and the committee needs no action today.
- **Body:**
  - For every 1% the rupee weakens, the Nifty 500 moved {{ f(B) }}% on the same
    trading date ({{ ci(B) }}; {{ nobs(B) }} trading days). A descriptive association.
  - Crude's association changes sign with the type of shock.
  - Action chip: "No action; monitor rupee-led stress".
- **Figure:** `build/figures/dashboard/1440_headline.png` (the dashboard's headline card).
- **Speaker notes:** the committee's question in one line; the answer; the action; "the
  rest of the talk is why, and when not to trust it".
- **Seconds:** 60

### 2. Three clocks

- **Title:** The three markets close at different times, so same-date returns are not
  simultaneous.
- **Body:**
  - FBIL fixes USD/INR near midday IST; NSE closes at 15:30 IST; Brent is assessed at the
    London close, after NSE has shut.
  - Crude appears to lead equities by a day: lag +1 correlation
    {{ f("q3.leadlag.daily.brent_usd__n500_tri.lag1") }}, consistent with the asynchronous
    clocks. It does not show which market moved first, and it is not a signal.
- **Figure:** `build/figures/static/three_clocks.png`; optional inset
  `build/figures/static/leadlag.png`.
- **Speaker notes:** this is why every lead-lag claim is read through a clock; no result
  is tradable at the next open because the Brent print's release time is not evidenced.
- **Seconds:** 60

### 3. Finding one: the rupee, not crude

- **Title:** Once the rupee is in the model, crude in dollars shows no clear same-day
  association.
- **Body:**
  - Rupee slope {{ f(B) }} ({{ ci(B) }}); crude slope {{ f(OIL) }} ({{ ci(OIL) }}), an
    interval that includes zero: a small association either way is not ruled out.
  - The rupee alone explains {{ f("q5.r2.daily.n500_tri.usdinr_only") }} of daily Nifty 500
    variance; crude in dollars alone, {{ f("q5.r2.daily.n500_tri.brent_usd_only") }}.
  - Brent priced in rupees is not the better measure: alone it explains
    {{ f("q5.r2.daily.n500_tri.brent_inr_only") }}.
- **Figure:** `build/figures/static/headline_betas.png`.
- **Speaker notes:** Brent-INR adds two legs that point opposite ways; the two-factor model
  separates them; same-day VIX control shrinks the rupee slope but its interval still
  excludes zero.
- **Seconds:** 60

### 4. Finding two: crude depends on the shock

- **Title:** Crude's correlation changes sign with the Brent and VIX sign proxy, and the rupee
  link is stronger in stress.
- **Body:**
  - Correlation of crude and the Nifty 500: {{ f("h3.corr.daily.brent_usd__n500_tri.demand") }}
    ({{ ci("h3.corr.daily.brent_usd__n500_tri.demand") }}) when Brent and the US VIX moved in
    opposite directions, {{ f("h3.corr.daily.brent_usd__n500_tri.supply") }}
    ({{ ci("h3.corr.daily.brent_usd__n500_tri.supply") }}) when they moved together (H3 held).
  - Rupee slope more negative on high-volatility days by {{ f("regime.diff.vol.usdinr__n500.beta") }}
    ({{ ci("regime.diff.vol.usdinr__n500.beta") }}).
  - Labels are descriptive sign buckets known after the US close, not identified oil shocks
    and not a real-time classifier.
- **Figure:** `build/figures/static/shock_type.png`. The volatility-regime figure stays in
  the dashboard regimes section; a half-width companion was illegible when projected.
- **Speaker notes:** the two sign buckets have opposite correlations; averaged together they
  cancel, which is why "not crude" needs this clause. The buckets are a proxy, not a shock
  identification.
- **Seconds:** 55

### 5. Finding three: broad market and large caps

- **Title:** The study found no difference between the Nifty 500 and the Nifty 50, though
  a small one is not ruled out.
- **Body:**
  - Difference in rupee slope, Nifty 500 minus Nifty 50:
    {{ f("q4.beta_diff.daily.n500_minus_n50.usdinr") }}
    ({{ ci("q4.beta_diff.daily.n500_minus_n50.usdinr") }}).
  - No detected difference, not proof of equivalence: the finding is not a mid-cap story.
- **Figure:** `build/figures/static/n500_vs_n50.png`.
- **Speaker notes:** paired daily spread with a joint-date bootstrap; sector weights differ,
  and the interval on the difference includes zero.
- **Seconds:** 40

### 6. Live dashboard (cue slide)

- **Title:** The dashboard holds every number in this talk, and each one is checked.
- **Body:** a single line, "Live demo", and the file name `index.html`. Clicks: headline
  card; model comparison (rupees section); decision tests.
- **Figure:** none on the slide; fallback screenshots in order:
  `build/figures/dashboard/1440_headline.png`, `build/figures/dashboard/1440_rupees.png`,
  `build/figures/dashboard/1440_decisions.png`.
- **Speaker notes:** the three rehearsed clicks in `slides/speaker_notes.md`; if the demo
  fails, switch to the three screenshots without comment.
- **Seconds:** 90

### 7. Decision tests on unseen data

- **Title:** All three tests fixed before the unseen 2024–26 data failed their gates.
- **Body:**
  - Shock study: next-week loss risk after a crude shock changed by
    {{ f(H ~ "shock_rd.n500.primary") }} ({{ ci(H ~ "shock_rd.n500.primary") }});
    {{ f(H ~ "shock_episodes.n500.primary") }} episodes. Gate: no action.
  - Hedge: switching a hedge on in rupee stress gave a worse tail than a static hedge
    matched to the conditioned hedge's average development notional, by
    {{ f(H ~ "hedge_cvar_c_minus_s.n500_tri.base") }} pp
    ({{ ci(H ~ "hedge_cvar_c_minus_s.n500_tri.base") }}).
  - Loss model: no skill beyond recent volatility (Brier skill
    {{ f(H ~ "downside_bss_vs_vol_pct.n500.holdout") }}).
- **Figure:** `build/figures/static/decision_tests.png`; backup
  `build/figures/static/conditional_loss.png`.
- **Speaker notes:** the tests and thresholds were frozen and hashed before the holdout
  was read; power was low ({{ f("decision.dev.power_at_min_rd.n500.primary") }}), so "no
  action" means the evidence bar was not met.
- **Seconds:** 70

### 8. How AI was used, and checked

- **Title:** I set the rules; AI proposed and drafted; code checked it and I read it; no AI wrote a number.
- **Body:**
  - Events: {{ f(E ~ "proposed") }} proposed, {{ f(E ~ "accepted") }} confirmed at primary
    sources, {{ f(E ~ "displayed") }} shown as coincident with moves.
  - Commentary: the model wrote fact tokens only; five code gates, rechecked after every edit.
  - Cross-checks: each model family audited the other's work; every committed decision
    output replicated.
- **Figure:** none. A full-page screenshot of the commentary panel is illegible when
  projected; the live dashboard (slide 6) shows it.
- **Speaker notes:** one caught error as an example (failed links first counted as
  invented); the full table is in the AI usage note.
- **Seconds:** 60

### 9. When not to trust this

- **Title:** Trust the direction, not a trade: few episodes, three clocks and a new policy
  stance limit what this shows.
- **Body:**
  - Association, not cause; global risk-off may move both.
  - Few shock episodes on unseen data; low power.
  - RBI raised rates on 4 December 2026, after the data end.
  - Domestic committee: read the rupee as a signal; the hedge test proxied Nifty futures with
    no basis, carry or margin. Foreign investor: a currency hedge is a separate, untested
    decision (SEBI rule of 5 November 2026).
- **Figure:** none; a two-column table, domestic against foreign investor.
- **Speaker notes:** say what would reverse the recommendation: a new registered test on
  fresh data that clears the gate.
- **Seconds:** 55

### 10. Recap and action

- **Title:** No action today; watch rupee-led stress, because that is where the risk
  showed up.
- **Body:**
  - The rupee, not crude ({{ f(B) }}%, {{ ci(B) }}, descriptive); crude's association
    changes sign with the type of shock.
  - The tests set before unseen data do not support a hedge or a rebalance.
  - Monitor: twenty-session rupee weakness at its development ninetieth percentile
    ({{ f("protocol.stress_fx20.daily.usdinr.q90") }}); the risk team checks it daily and
    the committee reviews a trip at its next meeting.
- **Figure:** none.
- **Speaker notes:** close on the action; invite questions.
- **Seconds:** 30

## Appendix

### A1. Data provenance and calendar audit

- **Title:** Every series comes from its original publisher, and every dropped date has a
  recorded reason.
- **Body:** Sources, with research IDs: EIA Brent [R-025, R-026]; RBI and FBIL USD/INR
  [R-028, R-029]; NSE Indices [R-030]; Federal Reserve Board [R-027]; Cboe VIX [R-032].
  {{ f("data.calendar.rows.daily.excluded") }} calendar rows excluded with reasons;
  {{ f("data.panel.rows.daily.in_sample") }} common trading days analysed; cutoff
  {{ f("data.analytical_cutoff.daily.core") }}.
- **Figure:** `build/figures/fx_splice_returns.png` for the RBI-to-FBIL splice. The calendar
  audit table is in the dashboard audit drawer.

### A2. Methods

- **Title:** Simple, pre-registered methods, with intervals that respect autocorrelation.
- **Body:** log returns on common dates [D-002, D-003]; Newey–West intervals [D-053];
  block-bootstrap differences [D-052]; regime flags from the day before [D-056]; three
  confirmatory tests, everything else descriptive [D-070]; holdout sealed until the
  protocol was frozen [D-014, D-072].
- **Figure:** none.

### Backup slides, one per likely question

Each backup slide takes its title and text from the numbered answer in
`docs/qa_bank.md`; keep the trap note in the speaker notes.

| Backup | Question | Q&A bank answer | Figure |
|---|---|---|---|
| B1 | Is this just risk-off? | 16 | none |
| B2 | Why does crude lead by a day? | 13, 14 | `build/figures/static/leadlag.png` |
| B3 | Why not Brent in rupees? | 15 | `build/figures/static/headline_betas.png` |
| B4 | Did you see the holdout period coming? | 18 | none |
| B5 | Did the tests have power? | 29 | `build/figures/static/conditional_loss.png` |
| B6 | What if we are a foreign investor? | 32 | none |
| B7 | What about the RBI rate rise? | 31 | none |
| B8 | How was the AI checked? | 33, 35 | none |
| B9 | What would reverse the recommendation? | 28 | `build/figures/static/decision_tests.png` |
