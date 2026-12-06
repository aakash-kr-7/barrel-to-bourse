{%- set B = "q5.beta.daily.n500_tri.usdinr_two_factor" -%}
{%- set H = "decision.holdout." -%}
{%- set E = "ai.events." -%}
# Speaker notes

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

Use the elapsed clock in Presenter View. Advance at the end of each interval. Give
the audience time to read the chart labels and pause at the highlighted cues. Switch
back from the dashboard by 6:00. The Q&A sheet and appendix are outside the main talk.

## 1. Headline and action (0:00–1:00)

Should sharp moves in Brent or the rupee change the Indian equity allocation?

[Point to the two periods.] USD/INR and the Nifty 500 had a same-date daily
correlation of {{ f("committee.corr.daily.fx_n500.current") }} in 2026 through
27 November ({{ nobs("committee.corr.daily.fx_n500.current") }} sessions) and
{{ f("committee.corr.daily.fx_n500.earlier") }} in 2024–2025
({{ nobs("committee.corr.daily.fx_n500.earlier") }} sessions). A higher USD/INR
means a weaker rupee. The range around the change includes zero, so a lasting
shift is uncertain.

Keep the allocation and monitor the rupee. The later slides explain how the
three trading tests led to that decision.

## 2. Three clocks (1:00–1:55)

RBI and FBIL set the rupee benchmark near midday. NSE closes at 15:30. Brent’s
spot assessment comes later in Europe. Each date covers different information windows.

Comparing a Brent date with the next equity date gives
{{ f("q3.leadlag.daily.brent_usd__n500_tri.lag1") }}. The larger Brent correlations
put equities about three trading weeks earlier in the aligned data.

[Point to the release caveat.] Without the public Brent release time, the next
Indian open is a timing scenario.

## 3. Crude in rupees vs dollars (1:55–3:00)

Both daily slopes hold the other factor fixed. The rupee association is negative.
Brent's range includes zero.

Why split the factors? Pricing Brent in rupees adds their log returns with equal
weight. In the model, the rupee and Brent slopes point in opposite directions.

[Point to the monthly check.] At a monthly horizon, Brent has a small positive
estimate even with the rupee in the model. That descriptive result is outside the
trading tests.

## 4. Crude co-movement across horizons and stress (3:00–3:55)

The chart compares Brent in dollars with Nifty 500 total-return index moves. [Point across
the horizons.] Daily co-movement is small. The monthly estimate rises, but its
likely range includes zero. The fiscal-year estimate uses only ten years, and the
calendar-year result is weaker. Neither annual view supports changing the allocation.

Crude’s daily association changes sign depending on whether Brent and the US VIX
moved together or in opposite directions. Those groups use the US close.

## 5. Broad market and large caps (3:55–4:35)

Does the broader market react differently from large caps? We estimated both
sensitivities on common dates. The rupee slope difference is
{{ f("q4.beta_diff.daily.n500_minus_n50.usdinr") }}. Both likely ranges cross zero. Modest
differences are possible, and the recommendation applies to the equity book.

[Point to the zero reference and pause.]

## 6. Live dashboard (4:35–6:00)

[Open the local HTML if it is already loaded. Otherwise stay on these cards.] Here’s
where the committee can check the evidence after the meeting.

**At 4:45, open Answer and recommendation.** Open Check source for the matched dates and the range on the change.

**At 5:10, open the five study answers.** Use the Q5 jump and open its source card. The card shows how the comparison was made and links to the publishers.

**At 5:35, open Decision tests.** Show the trading thresholds and point to Monitoring
playbook in the rail. The risk team checks the fixing and the committee owns the call.

[Return to the slides by 6:00. If the file takes too long, use these same checkpoints
on the slide.]

## 7. Decision tests on 2024–26 data we had not looked at (6:00–7:05)

We set three trading tests in advance on 2024–26 data reserved for testing.

[Point to each threshold line.] After a large crude move in rupees, the next-week risk
difference was {{ f(H ~ "shock_rd.n500.primary") }} (in percentage points). Its wide range comes from
{{ f(H ~ "shock_episodes.n500.primary") }} episodes and misses the pre-set minimum.

Switching a hedge on in rupee stress gave worse tail losses than a static hedge sized
to match its average hedge position on the development data. The forecast test also
fell short: it was no better than a simple baseline of recent volatility.

All three missed their threshold. The tests were imprecise enough that fresh
evidence could change the recommendation.

## 8. How AI was used and checked (7:05–8:05)

Claude and ChatGPT wrote most of the code and first drafts. I set the question and rules, made the gate decisions and reviewed outputs. ChatGPT proposed {{ f(E ~ "proposed") }} events. I used a workflow that checked their dates,
sources and market relevance. {{ f(E ~ "accepted") }} passed verification and
{{ f(E ~ "displayed") }} appear on the timeline as events coincident with moves.

[Point to the three checks.] One real inauguration had no specific market link and
was excluded. The reference list exposed a fuel-duty event the proposal missed.
A second reviewer opened genuine links that had failed at first. The error log
records those distinctions.

For the commentary the draft carried number placeholders; code supplied the numbers from
the checked registry. Claude and ChatGPT cross-reviewed selected work; independent replication checked the decision outputs. The downside model is statistical, not a language model.

## 9. Limits for the committee (8:05–9:00)

Global risk can affect both the rupee and stocks. The shock test had few episodes.
The RBI rate decision came after our data ended.

[Point to the two portfolios.] The domestic test used the price index as a proxy
for futures and left out basis, carry and margin. A currency hedge for an overseas
investor would need a separate test.

A fresh, registered test could change the recommendation.

## 10. Recap and action (9:00–9:30)

Keep the allocation. The risk team checks the rupee alert after the FBIL fixing. Review at the next meeting
if the 20-session USD/INR return reaches {{ f("protocol.stress_fx20.daily.usdinr.q90") }}%
or Brent in rupees rises {{ f("protocol.threshold.daily.brent_inr.q95") }}% in any of
the last five sessions. Thank you.
