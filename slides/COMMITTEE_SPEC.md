{%- set RD5 = "brent.rd.h5.n500.dual_vs_fx_only" -%}
{%- set RD50 = "brent.rd.h5.n50.dual_vs_fx_only" -%}
{%- set FX = "q5.beta.daily.n500_tri.usdinr_two_factor" -%}
{%- set OILB = "q5.beta.daily.n500_tri.brent_usd_two_factor" -%}
{%- set LOSS = "protocol.loss_threshold.h5.n500.outcome" -%}
{%- set GATE = "protocol.gate_min_rd.holdout.n500.primary" -%}
{%- set H = "decision.holdout." -%}
{%- set E = "ai.events." -%}
# Slide specification: Brent increment committee talk

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

Build spec for `slides/build_committee_deck.py`. Eight main slides, one question each, for
a ten-minute talk, then four appendix slides. The same evidence record feeds the A4 brief
(`brief/committee_brief.html.j2`): contract brent-increment-v1, `evidence.json` and
the frozen registry. Fact tokens render through
`crn.templating` (`f`, `ci`, `nobs`) and the rendered deck must pass
`crn verify numcheck`. Never type a number into a slide.

## Rules for every slide

- **Title is the takeaway**, a full sentence.
- **One question per slide**, named in the small label above the title.
- **Text size**: titles thirty points; body and exhibit labels at least sixteen points;
  only the footer and source line are smaller.
- **Footer**: "Descriptive associations. USD/INR is INR per 1 USD; a positive return
  means the rupee weakens." plus the publishers.
- **Thresholds**: the shock gate is a risk-difference estimate of at least the useful
  difference with a lower confidence bound above zero. The monitoring thresholds are the
  signed ones from the original monitoring policy and appear only on the review rule.
- **Timing**: the main talk totals five hundred and eighty seconds, including a two-minute dashboard walkthrough, leaving a short buffer
  inside ten minutes. The script is `slides/committee_notes.md`.

## Main slides

### 1. Decision

- **Question:** What should the committee do?
- **Title:** Keep the allocation and monitor the rupee
- **Body:**
  - When the rupee was already weaker, a Brent jump showed no clear increase in five-session loss risk. Keep the existing alerts, hedge and index mix.
  - {{ f(RD5) }}
  - Change in Nifty 500 five-session loss risk when Brent also jumped (pp means percentage points)
  - 95% CI {{ ci(RD5, "") }} · {{ f("brent.days.h5.cell.dual") }} days in {{ nobs(RD5) }} episodes against {{ f("brent.days.h5.cell.fx_only") }} rupee-only days
  - Review|At the next meeting if either existing alert fires
  - Main limit|Few episodes leave room for up to {{ f("brent.rd_hi.h5.n500.dual_vs_fx_only") }} for the Nifty 500
  - For every 1% the rupee weakened, the Nifty 500 moved {{ f(FX) }}% the same day: the clearer signal.
- **Seconds:** 75

### 2. Signals

- **Question:** What do the oil and FX signals measure?
- **Title:** The rupee carries the equity signal; rupee-priced Brent mostly measures oil
- **Body:**
  - Sensitivity per 1% factor move: same-date Nifty 500 move, other factor held fixed, {{ nobs(FX) }} days
  - {{ f("q5.var.daily.brent_inr.share_oil") }}|of the variance of Brent in rupees is oil, so the rupee is diluted
  - {{ f("q5.r2.daily.n500_tri.usdinr_only") }}|R² of Nifty 500 days on the rupee alone
  - {{ f("q5.r2.daily.n500_tri.brent_inr_only") }}|R² on Brent in rupees alone
- **Seconds:** 70

### 3. Indices

- **Question:** What did each index do?
- **Title:** Both indices had wide ranges for the added risk from Brent
- **Body:**
  - Share of days with a loss beyond {{ f(LOSS) }} (price index, next five sessions)
  - Added risk from a Brent jump, percentage points
  - With rupee stress: both vs rupee only
  - Brent only vs neither, volatility matched
  - Nifty 500 minus Nifty 50 on the same dates: {{ f("brent.rd_diff.h5.n500_minus_n50.dual_vs_fx_only") }} ({{ ci("brent.rd_diff.h5.n500_minus_n50.dual_vs_fx_only", "") }}), one loss day apart; the full-sample sensitivities show no index difference.
- **Seconds:** 90

### 4. Timing

- **Question:** When would the committee have the Brent figure?
- **Title:** The Brent assessment and its release happen at different times
- **Body:**
  - Rupee fixing|The exchange rate is published around lunchtime in India, before the equity market closes.
  - Brent assessment|Brent is assessed later in the European trading day. The date alone gives us no firm time of publication.
  - Next Indian open|The headline scenario assumes the figure was already available. The Nifty 500 estimate was {{ f(RD5) }}.
  - Weekly release|Median entry delay: {{ f("brent.release_delay.daily.sessions.median") }} sessions. Nifty 500 estimate: {{ f("brent.rd.h5.n500.dual_vs_fx_only_weekly") }}.
  - Both estimates are uncertain. Try the dashboard simulation to see how an alert becomes a committee decision.
- **Seconds:** 70

### 5. Trading checks

- **Question:** What do the trading checks support?
- **Title:** None of the three preset trading tests cleared its gate
- **Body:**
  - Rupee-priced crude shock|Change in next-week loss risk, {{ f(H ~ "shock_episodes.n500.primary") }} episodes, 2024–26|Gate: estimate at least {{ f(GATE) }} and lower bound above zero
  - Stress-switched hedge|Worst-week loss versus a static hedge of matched average size|Gate: the whole interval below zero
  - Loss forecast|Skill of oil and FX inputs over recent volatility alone|Gate: lower bound above zero
  - With the provable weekly Brent entry, a median {{ f("brent.release_delay.daily.sessions.median") }} sessions later, the Nifty 500 difference is {{ f("brent.rd.h5.n500.dual_vs_fx_only_weekly") }} ({{ ci("brent.rd.h5.n500.dual_vs_fx_only_weekly", "") }}).
- **Seconds:** 60

### 6. AI work

- **Question:** How was AI used and checked?
- **Title:** AI widened the event search, and a primary source decided every claim
- **Body:**
  - {{ f(E ~ "proposed") }} proposed · {{ f(E ~ "accepted") }} verified · {{ f(E ~ "displayed") }} shown|ChatGPT proposed dated events for each stress window. The verifier opened supplied links and checked each claim against primary records.
  - Useful and verified|India cut petrol and diesel excise duties on 27 March 2026. A government release on PIB confirmed the date and policy change.
  - Rejected, with source|The US inauguration of 20 January 2017. The AI supplied no link; the Senate inaugural record confirmed the date but showed no dated policy action or market link, so the claim was rejected.
  - Source corrected|The supplied NSE archive link for the October 2024 derivatives tax change failed; the claim stood only after NSE’s alternate archive confirmed it.
- **Seconds:** 55

### 7. Dashboard

- **Question:** How does the committee check this for itself?
- **Title:** The offline dashboard answers each question and shows its source
- **Body:**
  - Overview|The finding, its range and the review trigger
  - Heatmap|All five series; switch daily, weekly, monthly or financial year
  - Rolling and lead–lag|Where the link broke down, and which market moved first
  - Simulation|Decide on a recorded alert, then see the outcome
- **Seconds:** 120

### 8. Review rule

- **Question:** When does the committee look again?
- **Title:** Review exposure when an existing rupee alert fires; re-test Brent only on fresh data
- **Body:**
  - USD/INR up {{ f("protocol.stress_fx20.daily.usdinr.q90") }}% or more over 20-session windows|Signed threshold from the original monitoring policy
  - Rupee-priced Brent up {{ f("protocol.threshold.daily.brent_inr.q95") }}% or more on any of the last five sessions|Signed threshold from the original monitoring policy
  - The risk team checks each alert when its inputs are available. The committee reviews exposure at its next meeting.
  - Re-test the Brent increment only on fresh dual-stress episodes, under the unchanged contract. The data end {{ f("data.analytical_cutoff.daily.core") }}; the test needs {{ f("brent.contract.h5.n500.min_episodes") }} episodes and the whole history held {{ nobs(RD5) }}.
- **Seconds:** 40

## Appendix

### A1. Specification answers

- **Question:** Appendix: the five assignment questions
- **Title:** The five specification answers on the same data
- **Body:**
  - Q1 Co-movement|Daily USD/INR and Nifty 500 correlation {{ f("q1.corr.daily.usdinr__n500_tri.pearson") }} ({{ ci("q1.corr.daily.usdinr__n500_tri.pearson", "") }}); weekly {{ f("q1.corr.weekly.usdinr__n500_tri.pearson") }}; Brent {{ f("q1.corr.daily.brent_usd__n500_tri.pearson") }}.
  - Q2 Change over time|Daily rupee correlation {{ f("committee.corr.daily.fx_n500.current") }} in 2026 against {{ f("committee.corr.daily.fx_n500.earlier") }} in 2024–2025; the change interval {{ ci("committee.corr.daily.fx_n500.change", "") }} includes zero.
  - Q3 Who moves first|Brent date against the next equity date {{ f("q3.leadlag.daily.brent_usd__n500_tri.lag1") }} ({{ ci("q3.leadlag.daily.brent_usd__n500_tri.lag1", "") }}); the market clocks differ, so no Brent-first rule.
  - Q4 Broad vs large caps|Nifty 500 minus Nifty 50 rupee slope {{ f("q4.beta_diff.daily.n500_minus_n50.usdinr") }} ({{ ci("q4.beta_diff.daily.n500_minus_n50.usdinr", "") }}); no clear difference.
  - Q5 Rupee-priced Brent|R² {{ f("q5.r2.daily.n500_tri.brent_inr_only") }} alone against {{ f("q5.r2.daily.n500_tri.two_factor") }} with Brent and the rupee as separate terms.

### A2. Assumptions

- **Question:** Appendix: what the result assumes
- **Title:** The test fixes its thresholds, outcome and episodes in advance
- **Body:**
  - Thresholds|Top five percent of 2016–2023 days: Brent {{ f("protocol.threshold.daily.brent_usd.q95") }}%, USD/INR {{ f("protocol.threshold.daily.usdinr.q95") }}% on the same aligned date.
  - Outcome|Nifty price-index return from the next NSE open to the fifth close; loss at or below {{ f(LOSS) }}; identical dates for both indices.
  - Episodes|Stress days at most four sessions apart form one episode; intervals resample whole episodes.
  - Status|Exploratory: the contract was hashed before any outcome table, and 2024–26 had already been seen. Brent’s publication minute is unproven, so next-open timing is a scenario.

### A3. Robustness

- **Question:** Appendix: does the answer survive other cuts?
- **Title:** Every cut leaves the Brent increment undemonstrated
- **Body:**
  - Primary|{{ nobs(RD5) }} episodes
  - Volatility-matched|{{ nobs("brent.rd.h5.n500.dual_vs_fx_only_vol") }} episodes
  - Both crises excluded|{{ nobs("brent.rd.h5.n500.dual_vs_fx_only_ex_crises") }} episodes
  - Weekly-release entry|{{ nobs("brent.rd.h5.n500.dual_vs_fx_only_weekly") }} episodes
  - 2016–2023 only|{{ nobs("brent.rd.h5.n500.dual_vs_fx_only_dev") }} episodes
  - Dropping the two crises lifts the point estimates, but every interval still includes zero; the rule was fixed before the run and is not re-cut.

### A4. Ownership

- **Question:** Appendix: who owns each step?
- **Title:** The committee owns the call; the evidence trail names each owner
- **Body:**
  - Committee|Decides on allocation and any hedge; reviews exposure when an alert fires.
  - Risk team|Checks the rupee and rupee-priced Brent alerts when their inputs are available.
  - Analyst and owner|Set the question, hashed the contract, signs off decisions; recording this study as a ledger decision is pending.
  - AI tools|Claude and ChatGPT drafted code and text; unit tests, an independent recompute and the fact checker verified the numbers.
