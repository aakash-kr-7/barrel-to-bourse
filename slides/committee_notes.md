{%- set RD5 = "brent.rd.h5.n500.dual_vs_fx_only" -%}
{%- set RD50 = "brent.rd.h5.n50.dual_vs_fx_only" -%}
{%- set FX = "q5.beta.daily.n500_tri.usdinr_two_factor" -%}
{%- set OILB = "q5.beta.daily.n500_tri.brent_usd_two_factor" -%}
{%- set LOSS = "protocol.loss_threshold.h5.n500.outcome" -%}
{%- set GATE = "protocol.gate_min_rd.holdout.n500.primary" -%}
{%- set H = "decision.holdout." -%}
{%- set E = "ai.events." -%}
# Speaker notes: Brent increment committee talk

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

Use the elapsed clock in Presenter View and advance at the end of each interval. The main
talk ends at 9:40, which leaves little spare time, so skip the simulation if running late. Slide times
are planned: this version has not been timed aloud and no presenter rehearsal has taken place. The appendix
answers specification, assumption, robustness and ownership questions.

## 1. Decision (0:00–1:15)

Keep the allocation and monitor the rupee. When the rupee was already weaker, a jump
in Brent crude showed no clear increase in five-session loss risk for either Nifty index.
Keep the existing alerts, hedge and index mix.

[Point to the large number.] On days when the rupee was already under stress, a Brent jump
on top changed the chance of a Nifty 500 loss beyond {{ f(LOSS) }} over the next week by
{{ f(RD5) }}. That is {{ f("brent.days.h5.cell.dual") }} days in {{ nobs(RD5) }} episodes.

The interval is {{ ci(RD5, "") }}. With so few episodes, a large increase remains possible.

## 2. Signals (1:15–2:25)

What do the two signals measure? For every 1% the rupee weakened, the Nifty 500
moved {{ f(FX) }}% with Brent held fixed, across {{ nobs(FX) }} trading days. Brent’s own
slope was {{ f(OILB) }}, and its interval includes zero.

[Point to the cards.] A natural shortcut is to price Brent in rupees. But
{{ f("q5.var.daily.brent_inr.share_oil") }} of that series’ variance is oil, so the rupee
gets washed out. On its own, the rupee explains an R² of
{{ f("q5.r2.daily.n500_tri.usdinr_only") }} of daily Nifty 500 moves; rupee-priced Brent
explains {{ f("q5.r2.daily.n500_tri.brent_inr_only") }}.

So the mechanism the data show is simple: watch the rupee directly. These are same-day
associations, not proof that one market moves the other.

## 3. Indices (2:25–3:55)

This is the main exhibit. Every eligible day falls in one of four boxes: neither moved
sharply, only Brent jumped, only the rupee weakened sharply, or both. Both indices use the
same dates, so the bars are directly comparable.

[Point to the left panel.] Rupee stress on its own came with more loss days. When Brent
also jumped, the Nifty 500 rate barely moved, and the Nifty 50 rate rose by
{{ f(RD50) }}.

[Point to the right panel.] Those differences carry wide intervals. For the Nifty 50 it is
{{ ci(RD50, "") }}. Both intervals cross zero and reach past the useful difference of
{{ f(GATE) }}, the dashed line. Without rupee stress, a Brent jump added almost nothing,
and those intervals are much tighter because there are more episodes.

[Pause.] Should we switch to the Nifty 50 or Nifty 500? The paired gap rests on one extra
loss day and disappears in the full-sample sensitivities. No index switch.

## 4. Timing (3:55–5:05)

[Walk left to right.] The rupee fixing is published around lunchtime in India. Brent’s
London assessment comes after the Indian market closes. The assessment date alone
doesn't tell us when the figure became available to the committee.

The headline test assumes the figure could be used at the next Indian open. EIA
publishes Brent in weekly batches. Waiting for that release moved entry a median
{{ f("brent.release_delay.daily.sessions.median") }} sessions later. The Nifty 500
estimate was then {{ f("brent.rd.h5.n500.dual_vs_fx_only_weekly") }}. The wide range
leaves both a decrease and an increase possible. The dashboard simulation shows how
the committee would review an alert once the inputs were available.

## 5. Trading checks (5:05–6:05)

What do the preset trading tests support? Three rules were fixed before we read 2024–26.

[Point to each gate line.] The crude-shock test needed an estimate of at least
{{ f(GATE) }} and a lower bound above zero. It came in at
{{ f(H ~ "shock_rd.n500.primary") }}. Switching a hedge on in stress gave worse tail losses
than a static hedge of the same average size. Adding oil and FX to a loss forecast gave no
skill over recent volatility.

[Point to the bottom line.] Timing makes it harder still. With the provable Brent entry, the
Nifty 500 difference turns to {{ f("brent.rd.h5.n500.dual_vs_fx_only_weekly") }}. The tests
support monitoring, not trading.

## 6. AI work (6:05–7:00)

How did we use AI? ChatGPT scanned stress windows and proposed
{{ f(E ~ "proposed") }} dated events. Each one had to pass a primary source.

[Point to the green card.] A useful one: a government release confirmed the fuel excise
cut on 27 March 2026. We use verified events as context for the market charts.

[Point to the red card.] A rejected one: the 2017 US inauguration. The source confirmed the
date but showed no market link. A third claim kept its status only after we replaced a dead
NSE link with NSE’s own archive.

## 7. Dashboard (7:00–9:00)

[Open the dashboard file from the extracted folder. It works without internet.]
This is the working dashboard. The first screen gives the decision, both index estimates with
their ranges, the rupee link and the review trigger.

[Choose Detailed analysis, then Q1 · Correlation heatmap.] All five series are here. The rupee
and Nifty 500 correlation is {{ f("q1.corr.daily.usdinr__n500_tri.pearson") }} daily.
[Switch the frequency to Monthly.] Monthly it is
{{ f("q1.corr.monthly.usdinr__n500_tri.pearson") }}. [Switch back to Daily.]

[Choose Q2 · Rolling and events.] The oil link swung from
{{ f("q2.rolling60_min.daily.brent_usd__n500_tri.full") }} to
{{ f("q2.rolling60_max.daily.brent_usd__n500_tri.full") }}, so its average is a poor guide.
The marked events are context, not causes.

[Choose Q3 · Lead–lag.] The clearest rupee link is on the same trading date. We found no
dependable early warning.

[Choose Run a simulation. Choose Keep the allocation, then Record decision and reveal the
outcome.] This replays one recorded alert. It is a single example, picked afterwards, and
not evidence on its own.

[Return to the slides by 8:55.]

## 8. Review rule (9:00–9:40)

When does the committee look again? Keep the two signed alerts from the original monitoring
policy. The risk team checks each when its inputs are available. If either fires, review
exposure at the next meeting.

Re-test Brent only on fresh data after {{ f("data.analytical_cutoff.daily.core") }}, under
the same contract. It needs {{ f("brent.contract.h5.n500.min_episodes") }} episodes, and
the whole study had {{ nobs(RD5) }}.

Until a fresh test says otherwise: keep the allocation, watch the rupee. Thank you.
