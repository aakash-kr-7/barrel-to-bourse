{%- set RD5 = "brent.rd.h5.n500.dual_vs_fx_only" -%}
{%- set RD50 = "brent.rd.h5.n50.dual_vs_fx_only" -%}
{%- set FX = "q5.beta.daily.n500_tri.usdinr_two_factor" -%}
{%- set OILB = "q5.beta.daily.n500_tri.brent_usd_two_factor" -%}
{%- set LOSS = "protocol.loss_threshold.h5.n500.outcome" -%}
{%- set GATE = "protocol.gate_min_rd.holdout.n500.primary" -%}
{%- set H = "decision.holdout." -%}
{%- set E = "ai.events." -%}
{%- set R = "brent.replay." -%}
# Speaker notes: Brent increment committee talk

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

Use the elapsed clock in Presenter View and advance at the end of each interval. The main
talk ends at 8:40, leaving a buffer inside ten minutes for one question. Timing was
recorded with a synthetic voice reading this script; no presenter rehearsal has taken place. The appendix
answers specification, assumption, robustness and ownership questions.

## 1. Decision (0:00–1:15)

The committee asked whether a sharp Brent move, on top of a weak rupee, should change the
equity book. Our recommendation: keep the allocation and the rupee monitoring you already
have. Do not add a Brent trigger, do not switch between the Nifty 50 and the Nifty 500,
and do not promote a hedge.

[Point to the large number.] On days when the rupee was already under stress, a Brent jump
on top changed the chance of a Nifty 500 loss beyond {{ f(LOSS) }} over the next week by
{{ f(RD5) }}. That is {{ f("brent.days.h5.cell.dual") }} days in {{ nobs(RD5) }} episodes.

The honest caveat is power. The interval runs from {{ ci(RD5, "") }}. We cannot rule out a
large effect; we simply have not seen one. The next six slides show why the rupee, not
Brent, carries the signal, and when we would look again.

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

## 4. Replay (3:55–5:05)

What would you have seen in real time? This is the latest dual-stress day,
{{ f(R ~ "daily.signal.date") }}, picked by date before we read its outcome.

[Walk left to right.] The rupee fixing came out around lunchtime, before the NSE close.
Brent’s London close came after Indian markets shut. Your existing alert had already
fired, because rupee-priced Brent rose {{ f(R ~ "daily.brent_inr.return") }}%.

If you could have traded at the next open, both indices rose over the week. But EIA
publishes Brent in weekly batches. The first public release came on
{{ f(R ~ "daily.alfred.vintage") }}, so the earliest provable entry was
{{ f(R ~ "daily.weekly_release.delay") }} sessions later. Neither path crossed the loss line.
One day is an illustration, not evidence.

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

[Point to the green card.] A useful one: the fuel excise cut on 27 March 2026, a
dual-stress day, confirmed by a government release. We show it as coincident, not causal.

[Point to the red card.] A rejected one: the 2017 US inauguration. The source confirmed the
date but showed no market link. A third claim kept its status only after we replaced a dead
NSE link with NSE’s own archive.

## 7. Review rule (7:00–8:40)

When does the committee look again? Keep the two signed alerts from the original monitoring
policy. The risk team checks them after the daily FBIL fixing. If either fires, review
exposure at the next meeting.

Re-test Brent only on fresh data after {{ f("data.analytical_cutoff.daily.core") }}, under
the same contract. It needs {{ f("brent.contract.h5.n500.min_episodes") }} episodes, and
the whole history gave us {{ nobs(RD5) }}, so that will take years.

**At 7:40, open the offline dashboard at Decision tests** (`dashboard/dist/index.html#decisions`).
This is where the committee can check the gates after the meeting. [Click Monitoring
playbook in the rail.] The playbook pairs each alert with its action. [Return to the slide
by 8:25. If the file is slow to open, stay on this slide.]

Until a fresh test says otherwise: keep the allocation, watch the rupee. Thank you.
