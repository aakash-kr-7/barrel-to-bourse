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
- **Figures** are used as files, at their native aspect ratio. The main deck uses editable exhibits linked to the registered
  facts. The appendix splice uses a static chart. Every exhibit carries publisher credits.
- **Footer** on every slide [D-136]: "Descriptive associations. USD/INR is INR per 1 USD; a positive return means the rupee weakens."
- **Type**: Segoe UI on Windows, the dashboard palette (`dashboard/src/styles/tokens.css`).
  Body text no smaller than eighteen points.
- **Timing**: seconds per slide are given; the main talk totals five hundred and seventy
  seconds, leaving a short buffer inside ten minutes. The speaker script is
  `slides/speaker_notes.md`.

## Main slides

### 1. Headline and action

- **Title:** The Nifty 500 tended to fall when the rupee weakened
- **Body:**
  - For every 1% the rupee weakened, the Nifty 500 moved {{ f(B) }}% on the same trading date with Brent in dollars held fixed.
  - Descriptive association over {{ nobs(B) }} trading days. Likely range means the 95% confidence interval. Big rupee days are rare: before 2024, about one day in twenty reached {{ f("protocol.threshold.daily.usdinr.q95") }}%.
  - Keep the equity allocation and make no trade unless a fresh test clears its threshold, reviewing exposure at the next meeting if the rupee weakens {{ f("protocol.stress_fx20.daily.usdinr.q90") }}% over twenty sessions or rupee-priced Brent rises {{ f("protocol.threshold.daily.brent_inr.q95") }}% in a day within five sessions.
- **Figure:** none; editable interval bar.
- **Seconds:** 60

### 2. Three clocks

- **Title:** The market clocks complicate the lead–lag result
- **Body:**
  - Mumbai midday|RBI and FBIL set the USD/INR reference rate.
  - 15:30 IST|NSE records the Indian equity close.
  - Later in Europe|Brent’s daily spot assessment follows the NSE close.
  - Brent date vs next equity date|Correlation {{ f("q3.leadlag.daily.brent_usd__n500_tri.lag1") }} ({{ ci("q3.leadlag.daily.brent_usd__n500_tri.lag1", "likely range") }}, {{ nobs("q3.leadlag.daily.brent_usd__n500_tri.lag1") }} pairs). Consistent with different market clocks. The public Brent release time is unverified.
  - Equity date vs later Brent date|The larger Brent correlations put equities about three trading weeks earlier. The negative-lag pattern is descriptive and offers no Brent-first trading rule.
- **Figure:** none; editable observation sequence.
- **Seconds:** 55

### 3. Crude in rupees vs dollars

- **Title:** The daily rupee link is clearer than the Brent link
- **Body:**
  - Both slopes use the same {{ nobs(B) }} trading days and hold the other factor fixed.
  - On its own, Brent explains {{ f("q5.r2.daily.n500_tri.brent_usd_only") }} of daily variation in dollars and {{ f("q5.r2.daily.n500_tri.brent_inr_only") }} in rupees. The rupee alone explains {{ f("q5.r2.daily.n500_tri.usdinr_only") }}.
  - Monthly two-factor check: Brent in dollars {{ f("q5.beta.monthly.n500_tri.brent_usd_two_factor") }} ({{ ci("q5.beta.monthly.n500_tri.brent_usd_two_factor", "likely range") }}) alongside USD/INR {{ f("q5.beta.monthly.n500_tri.usdinr_two_factor") }} ({{ ci("q5.beta.monthly.n500_tri.usdinr_two_factor", "likely range") }}), across {{ nobs("q5.beta.monthly.n500_tri.brent_usd_two_factor") }} months. Exploratory, outside the pre-registered trading tests.
- **Figure:** none; editable daily slope intervals.
- **Seconds:** 65

### 4. Crude co-movement across horizons and stress

- **Title:** Brent looks more tied to equities over longer periods
- **Body:**
  - Daily co-movement is small. Monthly evidence is uncertain. Ten fiscal years are too few to trade on.
  - Daily and monthly likely ranges account for returns clustered in time. Fiscal years: n = 10 years; |r| must exceed 0.63 to be significant at 5%.
  - On days Brent and US VIX moved in opposite directions, daily Brent–Nifty 500 correlation was {{ f("h3.corr.daily.brent_usd__n500_tri.demand") }} ({{ ci("h3.corr.daily.brent_usd__n500_tri.demand", "likely range") }}, {{ nobs("h3.corr.daily.brent_usd__n500_tri.demand") }} days). When they moved together, it was {{ f("h3.corr.daily.brent_usd__n500_tri.supply") }} ({{ ci("h3.corr.daily.brent_usd__n500_tri.supply", "likely range") }}, {{ nobs("h3.corr.daily.brent_usd__n500_tri.supply") }} days).
- **Figure:** none; editable horizon interval chart.
- **Seconds:** 55

### 5. Broad market and large caps

- **Title:** We found no clear difference between the indices
- **Body:**
  - Daily slope difference: Nifty 500 minus Nifty 50, across {{ nobs("q4.beta_diff.daily.n500_minus_n50.usdinr") }} common trading days.
  - Both likely ranges cross zero. Small differences remain possible.
- **Figure:** none; editable paired-difference intervals.
- **Seconds:** 40

### 6. Live dashboard

- **Title:** Follow the decision from headline to evidence
- **Body:**
  - Answer and recommendation|Read the estimate and likely range, then point to the committee decision.
  - Q5 Crude in rupees vs dollars|Compare the two factors. Open Method for the model and the data behind it.
  - Decision tests|Check the trading rules against 2024–26 data we had not looked at. Open Monitoring playbook to show who reviews an alert.
- **Figure:** none; editable walk-through cards double as the offline fallback.
- **Seconds:** 85

### 7. Decision tests on 2024–26 data we had not looked at

- **Title:** None of the trading tests cleared its threshold
- **Body:**
  - Crude shock|Change in next-week loss risk across {{ f(H ~ "shock_episodes.n500.primary") }} shock episodes.|Lower bound must exceed {{ f("protocol.gate_min_rd.holdout.n500.primary") }}.
  - Rupee-stress hedge|Extra tail loss versus a static hedge of matched average development size.|The likely range must be below zero.
  - Loss forecast|Improvement over recent volatility alone.|The lower bound must be above zero.
  - We set three trading tests in advance on 2024–26 data we had not looked at.
- **Figure:** none; editable intervals and preset thresholds.
- **Seconds:** 65

### 8. How AI was used and checked

- **Title:** Every event claim had to pass a source check
- **Body:**
  - ChatGPT proposed|{{ f(E ~ "proposed") }}|event candidates
  - Source checks|{{ f(E ~ "accepted") }}|claims with primary evidence after review
  - Human reads|{{ f(E ~ "displayed") }}|verified events shown as coincident with moves
  - Relevance check|A real inauguration had no specific link to the tracked markets and was left out.
  - Coverage check|The proposal missed a fuel-duty announcement that the reference list contained.
  - Link check|A re-check opened genuine UN and NSE links, correcting the initial interpretation of access failures.
- **Figure:** none; editable verification funnel and checks.
- **Seconds:** 60

### 9. Limits for the committee

- **Title:** Common risk and sparse data limit the findings
- **Body:**
  - Global risk-off can move both the rupee and equities. The study compares associations.
  - A few shock episodes make the decision test imprecise. RBI raised rates on 4 December 2026, after the study cutoff.
  - Domestic committee: read the rupee as a monitoring input. The equity hedge test used an index proxy without futures basis, carry or margin. Foreign investor: a currency hedge is a separate, untested decision.
- **Figure:** none; a two-column table, domestic against foreign investor.
- **Seconds:** 55

### 10. Recap and action

- **Title:** Keep the equity allocation and monitor rupee stress
- **Body:**
  - Keep the equity allocation and make no trade unless a fresh test clears its threshold, reviewing exposure at the next meeting if the 20-session rupee return reaches {{ f("protocol.stress_fx20.daily.usdinr.q90") }}% or rupee-priced Brent rises {{ f("protocol.threshold.daily.brent_inr.q95") }}% on any of the last five trading sessions.
  - The risk team checks the rupee alert after the daily FBIL fixing and sets the crude alert from published Brent data.
  - A change in allocation would need a fresh registered test that clears its threshold.
- **Figure:** none.
- **Seconds:** 30

## Appendix

### A1. Data provenance and calendar audit

- **Title:** The source and calendar trail covers every row
- **Body:** Sources, with research IDs: EIA Brent [R-025, R-026]; RBI and FBIL USD/INR
  [R-028, R-029]; NSE Indices [R-030]; Federal Reserve Board [R-027]; Cboe VIX [R-032].
  {{ f("data.calendar.rows.daily.excluded") }} calendar rows excluded with reasons;
  {{ f("data.panel.rows.daily.in_sample") }} common trading days analysed; cutoff
  {{ f("data.analytical_cutoff.daily.core") }}.
- **Figure:** `build/figures/fx_splice_returns.png` for the RBI-to-FBIL splice. The calendar
  audit table is in the dashboard audit drawer.

### A2. Methods

- **Title:** The intervals account for related returns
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
| B2 | What does the next-session correlation mean? | 13, 14 | none |
| B3 | Why not Brent in rupees? | 15 | none |
| B4 | Did you see the holdout period coming? | 18 | none |
| B5 | Did the tests have power? | 29 | none |
| B6 | What if we are a foreign investor? | 32 | none |
| B7 | What about the RBI rate rise? | 31 | none |
| B8 | How was the AI checked? | 33, 35 | none |
| B9 | What would reverse the recommendation? | 28 | none |
