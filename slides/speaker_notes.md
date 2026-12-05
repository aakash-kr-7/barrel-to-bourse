{%- set B = "q5.beta.daily.n500_tri.usdinr_two_factor" -%}
{%- set OIL = "q5.beta.daily.n500_tri.brent_usd_two_factor" -%}
{%- set H = "decision.holdout." -%}
{%- set E = "ai.events." -%}
# Speaker notes

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

A script to rehearse at about one hundred and thirty words a minute. Each section gives
the slide, its clock window and what I say. Numbers are read as shown on the slide.
Slide titles and figures are in `slides/SLIDE_SPEC.md`.

## 1. Headline and action (0:00–1:00)

The committee asked one question: when crude oil or the rupee moves sharply, should we
do something about our Indian equity book?

Here is the answer. It is the rupee, not crude. For every 1% the rupee weakens, the
Nifty 500 moved {{ f(B) }}% on the same trading date, with an interval from
{{ ci(B) }}, over {{ nobs(B) }} trading days. That is a descriptive association, not a
cause, and the interval is conditional on that model. And crude's correlation changes sign
between two kinds of day, which I will show you.

The action is short: no action; monitor rupee-led stress. The tests we set up in advance
do not support a hedge or a rebalance.

The rest of this talk is why, and when you should not trust it.

## 2. Three clocks (1:00–2:00)

Before any finding, one fact about time. These markets do not close together. FBIL sets
the rupee reference rate near midday in Mumbai. NSE closes at 15:30. Brent is assessed
at the London close, after our market has shut.

So a same-date return is not a same-moment return. And crude seems to lead Indian
equities by a day: the lag +1 correlation is
{{ f("q3.leadlag.daily.brent_usd__n500_tri.lag1") }}. That pattern is consistent with the
clocks: Brent's day ends after ours. It does not tell us which market moved first.

I do not claim it as a signal. I have no timestamped evidence that the public Brent price
was out before the next NSE open, so nothing here is a trade at the open.

## 3. Finding one: the rupee, not crude (2:00–3:00)

The first finding. Put crude in dollars and the rupee in the same model, and crude shows
no clear same-day association. Its slope is {{ f(OIL) }}, with an interval that includes
zero, so a small association either way is not ruled out. The rupee's slope is {{ f(B) }}.

On its own, the rupee explains {{ f("q5.r2.daily.n500_tri.usdinr_only") }} of daily
Nifty 500 variance. Crude in dollars explains {{ f("q5.r2.daily.n500_tri.brent_usd_only") }}.

You might ask: why not price crude in rupees, which is what an Indian importer pays?
Because that adds the two legs with equal weight, and they point in opposite
directions. On its own, Brent in rupees explains
{{ f("q5.r2.daily.n500_tri.brent_inr_only") }}.

And if the rupee is just global risk-off in disguise: adding the VIX shrinks the rupee
slope, but its interval still excludes zero.

## 4. Finding two: crude depends on the shock (3:00–3:55)

So is crude irrelevant? No. Its correlation changes sign between two kinds of day.

I sort days by the signs of Brent and the US VIX. When they moved in opposite directions,
which I call the demand proxy, crude and the Nifty 500 had a correlation of
{{ f("h3.corr.daily.brent_usd__n500_tri.demand") }}, over
{{ nobs("h3.corr.daily.brent_usd__n500_tri.demand") }} days. When they moved together, the
supply or risk-off proxy, it was {{ f("h3.corr.daily.brent_usd__n500_tri.supply") }}, over
{{ nobs("h3.corr.daily.brent_usd__n500_tri.supply") }} days. Averaged together, they
cancel. That clause rests on the pre-registered test H3, which held on these data.

One caution: the VIX closes in New York, after our market. So these labels describe past
days; they do not identify an oil supply shock and they are not a real-time classifier.

The rupee link, by contrast, held its sign in every regime, and it was stronger on
high-volatility days.

## 5. Finding three: broad market and large caps (3:55–4:35)

Third, does the broad market behave differently from large caps? We found no difference.
The difference in rupee slope between the Nifty 500 and the Nifty 50 is
{{ f("q4.beta_diff.daily.n500_minus_n50.usdinr") }}, and its interval includes zero.

That is not proof they are the same, but this is not a mid-cap story.

## 6. Live dashboard (4:35–6:05)

Let me show you where all of this lives. The dashboard is one file; it opens offline,
and every number on it is tied to the same checked registry as this talk.

**Click one.** The headline card: the number, its interval and the action, with the
sign convention right under it.

**Click two.** The model comparison: crude in dollars, crude in rupees and the rupee,
side by side with their intervals. This is finding one, live.

**Click three.** The decisions panel: the three tests, each against its gate, each failed.

If you change the period or frequency, the dashboard recomputes in the browser and labels
the view as exploratory; one click returns to the signed-off view.

**Fallback.** If the file does not open, I go straight to three screenshots in the same
order, headline, model comparison and decisions, and say the same lines.

## 7. Decision tests on unseen data (6:05–7:15)

Description is not a decision. So before reading any data from 2024 on, we wrote down
three tests, with thresholds, and froze them with a hash.

First, after a large crude move in rupees, was the next week riskier? The loss risk
changed by {{ f(H ~ "shock_rd.n500.primary") }}, with a wide interval, over
{{ f(H ~ "shock_episodes.n500.primary") }} episodes. The gate says no action.

Second, does switching on a hedge in rupee stress help? It did worse than a static hedge
matched to the conditioned hedge's average development notional.

Third, can a model forecast next-week losses? Not beyond recent volatility.

All three failed. With few episodes the power was low, about
{{ f("decision.dev.power_at_min_rd.n500.primary") }}, so the honest reading is: the
evidence bar was not met.

## 8. How AI was used, and checked (7:15–8:15)

I set the question, the rules and every gate decision. I used AI tools for most of
the drafting, coding and checking, and I want to be precise about how.

AI proposed market events for the timeline:
{{ f(E ~ "proposed") }} claims, {{ f(E ~ "accepted") }} confirmed against primary sources,
{{ f(E ~ "displayed") }} shown, and only as coinciding with moves.

AI drafted the committee commentary, but it could only write placeholders for numbers.
Code checked the draft five ways. Every edit after that is recorded line by line and
passed the same checks again. I read those edits myself before this talk.

And no model checked its own work: each model family audited the other's. The checks
caught real errors, logged in the AI usage note. No AI wrote a number you see.

## 9. When not to trust this (8:15–9:10)

Where does this break? It is an association; global risk-off may move the rupee and
equities together. The unseen period had few shock episodes. And the RBI raised rates on
4 December 2026, after my data end, so I cannot tell you how this behaves under the new
stance.

If the committee runs a domestic rupee book, treat the rupee as a signal. Our hedge test
used a price-index proxy for Nifty futures, with no basis, carry or margin, so it is not
an executable trade plan. A foreign investor has a real currency exposure, so a
currency hedge is a separate decision, which I did not test.

What would change my mind is a new, registered test on fresh data that clears the gate.

## 10. Recap and action (9:10–9:40)

To close. It is the rupee, not crude: {{ f(B) }}%, with its interval, descriptive. Crude's
association changes sign with the type of shock. The tests set before the unseen data do
not support a hedge or a rebalance.

So: no action; monitor rupee-led stress. Here is one real day. On 27 November, at the
FBIL fixing, the rupee leg was off. The crude leg waits for the London-close Brent prints,
so it was pending; once the 25 November print came in, it showed a crude shock, and the
state for those days reads on. The risk team reports "rupee off, crude on", and the
committee reviews exposure at its next meeting. Nobody trades, because the shock interval
spans both harm and benefit. Thank you. I am happy to take questions.
