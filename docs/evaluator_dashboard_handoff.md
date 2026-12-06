# Standalone evaluator dashboard

Open [the built HTML](../dashboard/dist/index.html) directly in a browser. It contains the analysis, charts and source dialogs. Publisher links open the original sites when a connection is available.

The overview compares the same-date Nifty 500 and USD/INR correlation of **−0.46 in 2026 through 27 November** with **−0.27 in 2024–25**. Keep the allocation, monitor the rupee and review exposure at the next meeting if an existing alert fires. The uncertainty on the change and the three trading tests are available next to the recommendation.

The file has three routes in the app bar: **Overview** (`#dashboard`, the decision and one compact chart), **Detailed analysis** (`#analysis`, one section rail, the filters, an output map of the assignment's expected elements and the five answers) and **Run a simulation** (`#replay`, a guided, retrospective replay of the recorded 2026-03-12 alert that hides the outcome until a review decision is recorded). Each analysis section is labelled with its assignment output and with **Follows filters** or **Fixed result**.

## Find the five answers

| Assignment question | HTML destination | Evidence record |
|---|---|---|
| How closely did returns move? | `#heatmap` | `heatmap` and `committee` |
| How did the link change? | `#rolling` | `rolling`, `events` and `volatility` |
| Which market moved first? | `#leadlag` | `leadlag` |
| Did the two Nifty indices differ? | `#spread` | `spread` |
| Did pricing Brent in rupees help? | `#rupees` | `rupees` |

Market numbers at `#metrics` include the latest published levels, calendar and financial year changes, recent versus historical correlations, and estimated equity sensitivity. The frozen results are at `#decisions`. Filters affect the exhibits marked as updated. The headline, its period comparison and the trading-test findings use the fixed study.

## Reuse the evidence in the public dashboard

- [Source card records](../dashboard/src/data/evidence-records.json) contain plain-English methods, limits and compact source keys. Join each key in a record's `series` list to the publisher and series metadata in the [source catalog](../build/dashboard_data/meta.json). It provides the official URLs, observation times and access terms.
- [Committee evidence](../build/dashboard_data/committee.json) provides the full-precision aggregate estimates, dates, counts, intervals, and provenance. The headline draws on `daily.2026.pairs.fx_n500`. The volatility check draws on `volatility.full`, `volatility.recent` and `volatility.ex_2020`. [Methods, source trace and assignment coverage](committee_evidence.md)
- [Checked event records](../build/dashboard_data/events.json) provide the date, event label and cited reference. Link event commentary to these records and present events as context.
- The evaluator file embeds the compiled market series under the project's private evaluator terms. For public publication, use the source descriptions and approved aggregates. Confirm publisher rights for any underlying market data or derived exhibits that require them. [Licensing](../LICENSING.md)

## Rebuild and check

From v2, run `uv run python -m crn.analysis.committee` when the committee evidence needs regenerating, then `npm run build --prefix dashboard`. The build validates the compiled data and produces one self-contained file. Check `Check source` on the headline, each study answer, a chart, and a selected event. Use Enter to open and Escape to return focus. Change the return frequency, date range or crude currency and verify the selected exhibits update while the headline keeps its original dates and number.

The 6 December 2026 check opened the actual HTML from disk with networking disabled at desktop, tablet and phone widths. It verified the headline and its source values, the five analysis links, chart and event evidence, keyboard reopening and focus return, the four return frequencies, date and currency changes, and the fixed headline after filtering. The build budget and all 48 dashboard tests passed. The compiled study panel, registered facts, cutoff and frozen test records matched their previous checksums.
