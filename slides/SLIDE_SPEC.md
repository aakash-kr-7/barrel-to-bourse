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
- **Wording** follows the signed-off finding [D-112] and the dashboard opening [D-138].
  Describe associations. Give the headline slope with its confidence interval, conditional
  on the fitted model, and label it descriptive. The action is "Monitor rupee stress.
  Keep the equity allocation in place." State the limits of next-open timing. The hedge
  comparator is "a static hedge matched to the conditioned hedge's average development
  notional".
- **Figures** are used as files, at their native aspect ratio. Static figures are in
  `build/figures/static/` (`uv run crn docs figures`); dashboard screenshots are in
  `build/figures/dashboard/` (built by the dashboard test run, kept out of git because
  they show licensed data). Every figure carries its own source line.
- **Footer** on every slide [D-136]: "Descriptive associations. USD/INR is INR per 1 USD; a positive return means the rupee weakens."
- **Type**: IBM Plex Sans, the dashboard palette (`dashboard/src/styles/tokens.css`).
  Body text no smaller than eighteen points.
- **Timing**: seconds per slide are given; the main talk totals five hundred and eighty
  seconds, leaving a short buffer inside ten minutes. The speaker script is
  `slides/speaker_notes.md`.

## Main slides

### 1. Headline and action

- **Title:** The Nifty 500 tended to fall when the rupee weakened
- **Body:**
  - For every 1% the rupee weakened, the Nifty 500 moved {{ f(B) }}% on the same
    trading date with Brent in dollars held fixed.
  - Descriptive association over {{ nobs(B) }} trading days ({{ ci(B) }}, conditional on the fitted model).
  - Crude's correlation changes sign across groups of days defined by Brent and VIX returns.
  - Monitor rupee stress. Keep the equity allocation in place.
- **Figure:** `build/figures/dashboard/1440_headline.png` (Answer and recommendation).
- **Speaker notes:** pose the committee's question, give the estimate and interval, and state the action.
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

### 3. Q5 Crude in rupees vs dollars

- **Title:** Brent shows no clear same-day link after accounting for the rupee
- **Body:**
  - Descriptive slopes over {{ nobs(B) }} trading days.
  - Rupee slope {{ f(B) }} ({{ ci(B) }}).
  - Brent in dollars {{ f(OIL) }} ({{ ci(OIL) }}). Its interval includes zero.
  - The rupee alone explains {{ f("q5.r2.daily.n500_tri.usdinr_only") }} of daily Nifty 500
    variance. Brent alone explains {{ f("q5.r2.daily.n500_tri.brent_usd_only") }} in dollars
    and {{ f("q5.r2.daily.n500_tri.brent_inr_only") }} in rupees.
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
- **Speaker notes:** the groups have opposite correlations. The pooled result masks this
  difference. The groups are defined by the observed signs of Brent and VIX returns.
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

- **Title:** Follow the recommendation and its evidence in the dashboard
- **Body:**
  - Open `index.html` offline.
  - In the sidebar follow Answer and recommendation, Q5 Crude in rupees vs dollars and
    Decision tests (unseen 2024–26).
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

- **Title:** Monitor rupee stress. Keep the equity allocation in place.
- **Body:**
  - For every 1% the rupee weakened, the Nifty 500 moved {{ f(B) }}% on the same
    trading date with Brent in dollars held fixed ({{ ci(B) }}, conditional on the fitted
    model). This is descriptive.
  - All three decision tests fell short of the thresholds set before the unseen data.
  - The risk team checks twenty-session rupee weakness after the FBIL fixing. At the
    development ninetieth percentile ({{ f("protocol.stress_fx20.daily.usdinr.q90") }}%),
    the committee reviews exposure at its next meeting.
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
