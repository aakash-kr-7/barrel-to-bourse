{%- set RD5 = "brent.rd.h5.n500.dual_vs_fx_only" -%}
{%- set RD50 = "brent.rd.h5.n50.dual_vs_fx_only" -%}
{%- set FX = "q5.beta.daily.n500_tri.usdinr_two_factor" -%}
{%- set OILB = "q5.beta.daily.n500_tri.brent_usd_two_factor" -%}
{%- set LOSS = "protocol.loss_threshold.h5.n500.outcome" -%}
{%- set GATE = "protocol.gate_min_rd.holdout.n500.primary" -%}
{%- set H = "decision.holdout." -%}
{%- set E = "ai.events." -%}
{%- set R = "brent.replay." -%}
# Slide specification: Brent increment committee talk

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

Build spec for `slides/build_committee_deck.py`. Seven main slides, one question each, for
a ten-minute talk, then four appendix slides. The same evidence record feeds the A4 brief
(`brief/committee_brief.html.j2`): contract brent-increment-v1, `evidence.json` and the
descriptive `replay.json`, plus the frozen registry. Fact tokens render through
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
- **Timing**: the main talk totals five hundred and twenty seconds, including a one-minute dashboard check on the review slide, leaving a buffer
  inside ten minutes. The script is `slides/committee_notes.md`.

## Main slides

### 1. Decision

- **Question:** What should the committee do?
- **Title:** Keep the allocation: a Brent jump added no demonstrated risk once the rupee was known
- **Body:**
  - Keep the equity allocation and the rupee-led monitoring. Add no Brent trigger, no index switch and no hedge.
  - {{ f(RD5) }}
  - Extra chance of a Nifty 500 loss beyond {{ f(LOSS) }} in the next week when Brent also jumped on a rupee-stress day
  - 95% CI {{ ci(RD5, "") }} · {{ f("brent.days.h5.cell.dual") }} days in {{ nobs(RD5) }} episodes against {{ f("brent.days.h5.cell.fx_only") }} rupee-only days
  - Review|At the next meeting if an existing rupee alert fires
  - Caveat|Too few episodes to rule out up to {{ f("brent.rd_hi.h5.n500.dual_vs_fx_only") }} for the Nifty 500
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
- **Title:** Neither index showed a demonstrated Brent increment under rupee stress
- **Body:**
  - Share of days with a loss beyond {{ f(LOSS) }} (price index, next five sessions)
  - Added risk from a Brent jump, percentage points
  - With rupee stress: both vs rupee only
  - Calm rupee: Brent only vs neither (vol-matched)
  - Nifty 500 minus Nifty 50 on the same dates: {{ f("brent.rd_diff.h5.n500_minus_n50.dual_vs_fx_only") }} ({{ ci("brent.rd_diff.h5.n500_minus_n50.dual_vs_fx_only", "") }}), one loss day apart; the full-sample sensitivities show no index difference.
- **Seconds:** 90

### 4. Replay

- **Question:** What would the committee have seen in real time?
- **Title:** On the latest dual-stress day the existing alert fired, and neither index crossed the loss line
- **Body:**
  - {{ f(R ~ "daily.signal.date") }}|Rupee fixing published about 13:00 IST: USD/INR {{ f(R ~ "daily.usdinr.return") }}%. NSE closes at 15:30. Brent’s London close follows: {{ f(R ~ "daily.brent_usd.return") }}%.
  - Existing alert|Rupee-priced Brent {{ f(R ~ "daily.brent_inr.return") }}%, above {{ f("protocol.threshold.daily.brent_inr.q95") }}%: review at the next meeting.
  - Next open {{ f(R ~ "daily.next_open.entry") }}|Retrospective scenario. Nifty 50 {{ f(R ~ "h5.n50.next_open") }}, Nifty 500 {{ f(R ~ "h5.n500.next_open") }}.
  - First public Brent {{ f(R ~ "daily.alfred.vintage") }}|Provable entry {{ f(R ~ "daily.weekly_release.entry") }}, {{ f(R ~ "daily.weekly_release.delay") }} sessions later. Nifty 50 {{ f(R ~ "h5.n50.weekly_release") }}, Nifty 500 {{ f(R ~ "h5.n500.weekly_release") }}.
  - One episode, chosen by date before its outcome was read. It illustrates the clocks; it is not evidence.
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
  - Useful and verified|India cut petrol and diesel excise duties on 27 March 2026, a dual-stress day. A government release on PIB confirmed it; it is shown as coincident with the move, not as its cause.
  - Rejected, with source|The US inauguration of 20 January 2017. The AI supplied no link; the Senate inaugural record confirmed the date but showed no dated policy action or market link, so the claim was rejected.
  - Source corrected|The supplied NSE archive link for the October 2024 derivatives tax change failed; the claim stood only after NSE’s alternate archive confirmed it.
- **Seconds:** 55

### 7. Review rule

- **Question:** When does the committee look again?
- **Title:** Review exposure when an existing rupee alert fires; re-test Brent only on fresh data
- **Body:**
  - USD/INR up {{ f("protocol.stress_fx20.daily.usdinr.q90") }}% or more over 20-session windows|Signed threshold from the original monitoring policy
  - Rupee-priced Brent up {{ f("protocol.threshold.daily.brent_inr.q95") }}% or more on any of the last five sessions|Signed threshold from the original monitoring policy
  - The risk team checks both after the daily FBIL fixing; the committee reviews exposure at its next meeting.
  - Re-test the Brent increment only on fresh dual-stress episodes, under the unchanged contract. The data end {{ f("data.analytical_cutoff.daily.core") }}; the test needs {{ f("brent.contract.h5.n500.min_episodes") }} episodes and the whole history held {{ nobs(RD5) }}.
- **Seconds:** 100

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
  - Risk team|Checks the rupee and rupee-priced Brent alerts after the daily FBIL fixing.
  - Analyst and owner|Set the question, hashed the contract, signs off decisions; recording this study as a ledger decision is pending.
  - AI tools|Claude and ChatGPT drafted code and text; unit tests, an independent recompute and the fact checker verified the numbers.
