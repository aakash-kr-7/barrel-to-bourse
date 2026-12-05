{%- set B = "q5.beta.daily.n500_tri.usdinr_two_factor" -%}
{%- set H = "decision.holdout." -%}
{%- set E = "ai.events." -%}
# Panel questions: answers and traps

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

Likely panel questions, grouped by data, methods, insight, AI and product. Each answer
is at most sixty words and cites its facts and decisions; each trap says what not to say.
Every number is a fact token checked by the build. The
[explain-every-number sheet](explain_every_number.md) backs every value quoted here.

## Data

### 1. Why log returns?

**Answer.** Log returns add across days, so daily, weekly and monthly results agree, and
they treat rises and falls symmetrically. Every return is a log return times one hundred,
computed after aligning dates; simple percentage changes appear only in display KPIs
[D-002, D-003].

**Trap.** Do not say log and simple returns differ much on a normal day; they do not.

### 2. Why an inner join, and how many days did it drop?

**Answer.** A return needs both closes on the same date. Of {{ f("data.calendar.rows.daily.union") }}
calendar rows, {{ f("data.calendar.rows.daily.excluded") }} were excluded with a reason
(mostly weekends and holidays), leaving {{ f("data.panel.rows.daily.in_sample") }} sample
days. Filling forward would invent {{ f("data.ffill_exhibit.zeros.usdinr.artificial") }}
zero rupee returns [D-003, D-045].

**Trap.** Do not call the dropped rows "missing data"; each has a recorded cause.

### 3. Why the total-return index?

**Answer.** Investors earn dividends, and the price index understates what they earned.
Return analytics use the gross total-return index; the price index is used only where an
open or a level is needed, such as the next-open outcome in the shock test [D-005].

**Trap.** Do not imply the price and total-return results disagree; the choice is about
what the committee actually holds.

### 4. Why financial years?

**Answer.** Indian portfolios, budgets and the committee's reporting run April to March,
so financial years are primary and calendar years are a robustness view. Annual figures
are descriptive only [D-006].
Fiscal years: n = 10 years; |r| must exceed 0.63 to be significant at 5%.

**Trap.** Never quote an annual correlation as evidence; the sample is ten points.

### 5. Why FBIL and not the US Federal Reserve's rupee series?

**Answer.** FBIL (RBI before July 2018) is India's benchmark, set near midday in Mumbai.
The Federal Reserve series is a New York noon rate on a different clock: its daily
returns correlate only {{ f("data.fx_xcheck.corr.daily.usdinr__usdinr_fred") }} with the
benchmark's, though levels agree closely. It is used for validation only [D-008, D-028, D-050].

**Trap.** Do not call the US series wrong; it measures a different moment.

### 6. Why Brent spot and not futures?

**Answer.** EIA's daily Brent spot is a published, documented series with a long history
and no contract roll to splice. The cost is that it ends at the last EIA observation,
{{ f("data.native_latest.daily.brent_usd") }}, and its exact assessment minute is not
published [D-007, D-027].

**Trap.** Do not claim a precise London timestamp for the Brent print.

### 7. What is the analytical cutoff and why that date?

**Answer.** {{ f("data.analytical_cutoff.daily.core") }}: the last date on which all four
core series exist. The rupee reference-rate file ends first, so it sets the cutoff;
later index and Brent prints are kept as native data but not analysed [D-031, D-044].

**Trap.** Do not say the study runs to the download date.

### 8. How were outliers handled?

**Answer.** Every large move was audited against a second source or a dated event, and
real shocks were kept. No flagged value was excluded. Of {{ f("data.outliers.rows.daily.all") }}
flagged rows, {{ f("data.outliers.excluded.daily.all") }} were kept and tagged for review:
repeated Brent levels that EIA published. That fact counts review-tagged rows, despite
its ID [D-041, D-143].

**Trap.** Do not say outliers were winsorised in the main results; they were not.

### 9. Why does the sample start in April 2016?

**Answer.** It is the start of a financial year with every core series available, after
a warm-up from 2015 for trailing features. Reported statistics start there; earlier rows
feed only rolling windows [D-018].

**Trap.** Do not suggest the start date was chosen after looking at results.

### 10. Can I see the raw data?

**Answer.** The dataset workbook and the dashboard ship in the private evaluator package.
Nifty, FBIL and EIA terms do not allow public redistribution, so the public repository
holds code, metadata, synthetic fixtures and download instructions [D-019, D-027, D-085].

**Trap.** Do not promise a public copy of licensed series.

## Methods

### 11. What does the interval on the headline mean?

**Answer.** It is a ninety-five per cent Newey–West interval, {{ ci(B) }}, which allows for
autocorrelation and changing volatility in daily returns. The automatic lag rule depends
only on sample size, so it was not tuned [D-053].

**Trap.** Do not say there is a ninety-five per cent chance the true value is inside.

### 12. How wide is the interval on a sixty-day correlation?

**Answer.** Wide. The latest sixty-session rupee correlation is
{{ f("kpi.corr60.latest.usdinr__n500_tri") }} ({{ ci("kpi.corr60.latest.usdinr__n500_tri") }}).
With sixty points, swings of that size are normal, so the dashboard shows the band and
the latest value's rank in its own history, {{ f("kpi.corr60.pctile.usdinr__n500_tri") }}
[D-047, D-055].

**Trap.** Do not read a move inside the band as a regime change.

### 13. Why does crude appear to lead equities by a day?

**Answer.** Brent for day t is assessed in London after the NSE close of day t. The lag +1
correlation, {{ f("q3.leadlag.daily.brent_usd__n500_tri.lag1") }}, is consistent with those
asynchronous clocks, and the overnight and intraday split fits that reading. It does not
show which market moved first [D-012, D-086].

**Trap.** Do not call lag +1 a lead or a signal.

### 14. Then why is lag +1 not tradable?

**Answer.** There is no timestamped evidence that the public Brent print was available
before the next NSE open, and the association is small. The tests use observation
dates, so no result claims a signal that could have been traded at that open [D-110].

**Trap.** Never say "buy or sell at the next open on the Brent print".

### 15. Why is Brent in rupees not the better crude measure?

**Answer.** Pricing crude in rupees forces the crude and rupee legs to carry equal
weight, but they point in opposite directions. Brent-INR alone explains
{{ f("q5.r2.daily.n500_tri.brent_inr_only") }} of daily variance against
{{ f("q5.r2.daily.n500_tri.two_factor") }} for the two-factor model; the Wald test rejects
equal weights (p {{ f("q5.wald_p.daily.n500_tri.two_factor") }}) [D-011, D-094].

**Trap.** Do not say rupee crude is irrelevant for importers' costs; this is about equities.

### 16. How do you defend against "this is just risk-off"?

**Answer.** It is stated as an association. Adding the same-day VIX change shrinks the
rupee slope from {{ f("controls.beta.daily.usdinr__n500.vix_t_beta_raw") }} to
{{ f("controls.beta.daily.usdinr__n500.vix_t_beta_controlled") }}, and its interval still
excludes zero: global risk appetite explains part of the link, not all [D-075, D-093].

**Trap.** Never say the rupee causes equity falls.

### 17. How did you handle multiple testing?

**Answer.** Exactly three confirmatory tests were registered, each with one statistic and
one rule: the shock gate, the hedge test and the downside model. Everything else is
descriptive, with intervals but no claims from p-values, and the lead-lag scan uses a
family-wise bootstrap band [D-013, D-070].

**Trap.** Do not cite a regime p-value as a finding.

### 18. Why does the holdout start in 2024, and what is the foreknowledge caveat?

**Answer.** Development ran to the end of 2023; tests, thresholds and the headline rule
were frozen and hashed before 2024 data were read, and the code refused otherwise. The
seal stops tuning; it cannot erase what the designers knew of 2024–26, such as the 2026
oil spike [D-014, D-072].

**Trap.** Do not claim the holdout is a clean real-time test.

### 19. Why bootstrap intervals for differences?

**Answer.** Differences between regimes or indices have no simple formula once returns
are autocorrelated. A stationary block bootstrap resamples blocks of days, keeping that
dependence, and the percentile interval comes from the resampled differences
[D-052, D-057, D-077].

**Trap.** Do not quote the bootstrap draw count as precision.

### 20. How are regimes defined without hindsight?

**Answer.** Each day's regime flag uses information to the day before: trailing
volatility, trailing trends and the trailing demand share. Same-day data never decide a
day's regime [D-056].

**Trap.** The shock-type labels in H3 are the exception: they use same-day moves and are
descriptive buckets.

### 21. What exactly is a crude shock day?

**Answer.** A day whose Brent-in-rupees log return reaches the development ninety-fifth
percentile, {{ f("protocol.threshold.daily.brent_inr.q95") }}. The outcome is the Nifty 500
price return from the next open to the close five sessions later; overlapping windows are
chained into episodes [D-060, D-061].

**Trap.** Do not say the threshold was set on the holdout.

## Insight

### 22. What is the headline in one sentence?

**Answer.** It is the rupee, not crude. For every 1% the rupee weakens, the Nifty 500 moved
{{ f(B) }}% on the same trading date ({{ ci(B) }}), a descriptive association, while crude's
association changes sign with the type of shock [D-068, D-112].

**Trap.** Never quote the slope without its interval and the word "descriptive".

### 23. Is that a big number?

**Answer.** It is per one per cent of rupee weakening, a rare day: before 2024 only one
day in twenty saw the rupee weaken by {{ f("protocol.threshold.daily.usdinr.q95") }}% or
more. A typical move is a fraction of a per cent, and the associated equity move scales
down in proportion.

**Trap.** Do not present the slope as a typical daily loss.

### 24. So crude does not matter?

**Answer.** Not on average. Crude's association changes sign with the type of shock: the
correlation was {{ f("h3.corr.daily.brent_usd__n500_tri.demand") }} on demand-led days and
{{ f("h3.corr.daily.brent_usd__n500_tri.supply") }} on supply-led days, and the two cancel
in the average [D-095].

**Trap.** Never say "not crude" without the sign-change clause.

### 25. Does the broad market behave differently from large caps?

**Answer.** Not detectably. The rupee slope of the Nifty 500 minus the Nifty 50 is
{{ f("q4.beta_diff.daily.n500_minus_n50.usdinr") }}
({{ ci("q4.beta_diff.daily.n500_minus_n50.usdinr") }}), an interval that includes zero.
That is no detected difference, not proof of equivalence [D-059, D-077].

**Trap.** Do not claim mid-caps are more rupee-sensitive.

### 26. Is the rupee link stable?

**Answer.** It kept its sign in every volatility, trend and demand split, and it was
stronger on high-volatility days, by {{ f("regime.diff.vol.usdinr__n500.beta") }}
({{ ci("regime.diff.vol.usdinr__n500.beta") }}). Regime differences are descriptive
[D-056, D-091].

**Trap.** Do not call the stress difference a confirmed finding.

### 27. Why is the recommendation "no action"?

**Answer.** All three tests on unseen data failed their gates. After crude shocks, loss
risk changed by {{ f(H ~ "shock_rd.n500.primary") }} ({{ ci(H ~ "shock_rd.n500.primary") }});
the conditioned hedge was worse than the static one; the loss model had no skill. So: no
action; monitor rupee-led stress [D-062, D-103, D-112].

**Trap.** Never present hedging or rebalancing as recommended.

### 28. What would reverse the recommendation?

**Answer.** Fresh unseen data in which the shock gate's interval clears its pre-set
minimum risk difference, {{ f("protocol.gate_min_rd.holdout.n500.primary") }}, with enough
episodes; or a conditioned hedge whose tail-loss interval sits below the static hedge's;
or a loss model with positive skill. Each needs a newly registered test [D-062, D-068].

**Trap.** Do not suggest relaxing the gate after seeing results.

### 29. Did the tests have enough power?

**Answer.** Not much. The holdout held {{ f(H ~ "shock_episodes.n500.primary") }} episodes,
and power to detect a ten-point rise in loss risk was
{{ f("decision.dev.power_at_min_rd.n500.primary") }}. "No action" means the evidence bar
was not met, not that crude shocks are harmless [D-061, D-103].

**Trap.** Do not say the tests proved shocks are safe.

### 30. What should the committee monitor?

**Answer.** Rupee-led stress: the twenty-session USD/INR return reaching its development
ninetieth percentile, {{ f("protocol.stress_fx20.daily.usdinr.q90") }}, or a recent crude
shock in rupees. The risk team checks it daily after the FBIL fixing and reports a trip;
the committee reviews exposure at its next meeting, with no mechanical trade [D-126].

**Trap.** Do not call the stress state a sell signal.

### 31. What does the RBI rate rise of 4 December 2026 change?

**Answer.** It came after the analytical cutoff, so the data cannot show how the
relationships behave under the new stance. Policy moves can damp rupee volatility; the
study would need fresh data under the new policy before its numbers apply [R-041].

**Trap.** Do not predict the market's response to the hike.

### 32. What if the committee is a foreign portfolio investor?

**Answer.** Then the INR equity holding is an underlying exposure, so a currency hedge is
an eligible, separate decision, within the SEBI rule of 5 November 2026. The study tested
only the equity-index hedge for a domestic committee [D-017, D-032, R-040].

**Trap.** Do not extend the domestic result to currency hedging.

## AI

### 33. How was every AI output checked?

**Answer.** No AI wrote a reported number. Events needed a primary source: {{ f(E ~ "accepted") }}
of {{ f(E ~ "proposed") }} claims held. The commentary passed five code gates, and its
edited text passed them again. Every document passes the number check, and each model's work was audited by the
other model family [D-105, D-109, D-116]. I also read the commentary and
event log myself.

**Trap.** Do not say AI "verified itself", and do not describe my review as a logged
per-row audit: the ledger holds my gate decisions, not a line-by-line review record.

### 34. What did AI get wrong?

**Answer.** The error log records each caught mistake, the checker and the consequence if
missed; for example, two genuine links that failed to open at review were counted under a
metric named for invented links, until the re-check opened both. The AI usage note tabulates the most instructive cases.

**Trap.** Do not claim the AI made no errors.

### 35. Can the dashboard's commentary hallucinate a number?

**Answer.** No. The model wrote only fact tokens, never digits; code rejected any digit,
unknown token, wrong action, banned causal phrase or numcheck failure, with at most two
retries. Numbers are filled from the frozen registry at build time [D-010, D-116].

**Trap.** Do not say an LLM runs in the dashboard; nothing runs at view time.

### 36. Why no deep learning?

**Answer.** The confirmatory test had {{ f(H ~ "shock_episodes.n500.primary") }} episodes and
the loss model showed no skill beyond recent volatility (ranking score
{{ f(H ~ "downside_auc.n500.holdout") }}). A deeper model would fit noise. The allowed models
were chosen for interpretability before any data were read [D-016, D-065].

**Trap.** Do not dismiss deep learning in general; it is wrong for this sample.

### 37. Did AI pick the headline?

**Answer.** No. A four-branch rule written before the holdout chose it mechanically, and
two reviewers from different model families applied it independently and agreed.
Aakash signed off the wording [D-068, D-110, D-112].

**Trap.** Do not imply the wording was chosen for impact.

### 38. Which AI tools were used, and what did you decide yourself?

**Answer.** Coding, checking and source-research assistants, plus two offline LLM sessions
whose transcripts ship with the package; the AI usage note lists each. I chose the question,
wrote the rules, directed every stage and made the gate decisions. Within a stage the tool
made many detailed choices; the decision ledger names who made each one.

**Trap.** Do not understate the AI's role in writing the code, and do not claim a ledger
decision as mine when it names a tool.

## Product

### 39. Why a static offline dashboard?

**Answer.** It opens from one file with no server, network or account, so a committee
member can open it anywhere and every number matches the signed-off registry. The trade
is no live data, which the study does not need [D-009, D-079].

**Trap.** Do not call it real-time.

### 40. What is explore mode?

**Answer.** Changing the period or frequency recomputes correlations and slopes in the
browser and labels the view as exploratory. The latest-level cards stay fixed: in the COVID
preset they still show the latest published values, and a label beside them says so. The
signed-off view returns with one click [D-081, D-083].

**Trap.** Do not quote an explore-mode number as a finding, or a fixed card as recomputed.

### 41. How does someone rebuild everything?

**Answer.** Install the locked environment, place the licensed raw files where the
download log says, then run the full pipeline and the dashboard build. Each stage fails
loudly if a check fails; the START_HERE page lists the commands [D-025, D-072].

**Trap.** Do not promise a rebuild without the licensed files.

### 42. How would a committee member use this in two minutes?

**Answer.** Read the headline card and its action, check the latest rupee correlation in
the metric cards, and
open the playbook row that matches today's state. Every number on the signed-off view
has a card in the explain sheet.

**Trap.** Do not suggest the dashboard issues trade signals.

### 43. Is the dashboard accessible?

**Answer.** Colours were validated for colour-vision differences, the correlation scale
is stepped and lightness-matched, every series also has a text label, and an automated
accessibility scan (axe-core) runs against the built file [D-082].

**Trap.** Do not claim formal certification.

### 44. What would you do with more time?

**Answer.** Find release-time evidence for the Brent print to test a real-time version;
let post-hike data accumulate for a fresh holdout; register the audit metrics as facts;
and test the foreign-investor currency hedge as its own pre-registered experiment.

**Trap.** Do not present these as results.

### 45. What is the single biggest weakness?

**Answer.** Few independent shock episodes on unseen data: the decision tests had low
power, so the honest conclusion is "evidence not met", not "no relationship".

**Trap.** Do not hide it behind the headline's precision.
