# Assignment coverage and scoring audit

Use this checklist with the [dashboard](../dashboard/dist/index.html), [one-page brief](../brief/out/committee_brief.pdf) and [presentation](../slides/out/committee/deck.pdf). The source is `Assignment.docx`, SHA-256 `b37177a6d4d46365461a66b9cb4bafc0fe36b9e3ce626c7e30be406a06ff25f`.

The [public presentation site](https://aakash-kr-7.github.io/barrel-to-bourse/) includes [Detailed analysis](https://aakash-kr-7.github.io/barrel-to-bourse/#analysis), [document previews and downloads](https://aakash-kr-7.github.io/barrel-to-bourse/#downloads) and the [Committee playground](https://aakash-kr-7.github.io/barrel-to-bourse/#simulate).

## Five research questions

| Assignment question | Where to check | What to look for |
|---|---|---|
| 1. How strongly do Brent, USD/INR, Nifty 50 and Nifty 500 returns correlate daily, weekly, monthly and annually? | [Return heatmap](../dashboard/dist/index.html#heatmap) and [frequency results](rendered/results_q1_q3.md#return-frequency) | Switch frequencies. Check counts and the financial-year and calendar-year small-sample caveats. |
| 2. Did the relationships change and were there anomalies? | [Rolling chart](../dashboard/dist/index.html#rolling) and [regimes](../dashboard/dist/index.html#regimes) | Compare 60- and 180-session windows, event markers, anomalies, up and down oil, stronger and weaker rupee, and volatility regimes. |
| 3. Do crude or the rupee lead equities over days or weeks? | [Lead–lag](../dashboard/dist/index.html#leadlag) and [market clocks](source_timing.md) | Check lags through 20 sessions, the scan-adjusted band and overnight/intraday split. Granger testing is optional and was skipped. |
| 4. Did Nifty 500 react differently from Nifty 50? | [Paired index comparison](../dashboard/dist/index.html#spread) and [headline evidence](brent_increment_decision.md) | Compare identical dates and both ranges. The evidence leaves the existing index mix in place. |
| 5. Is Brent priced in rupees a better signal? | [Dollar versus rupee Brent](../dashboard/dist/index.html#rupees) and [currency comparison](rendered/results_q4_q5_regimes.md#compare-oil-currencies) | Compare the separate inputs to the combined measure. The full-sample fit describes same-day moves. |

## Expected dashboard output

| Item | Working page or exhibit |
|---|---|
| Headline sentence with a key number | [Overview](../dashboard/dist/index.html#dashboard), with the decision, +0.5 percentage points and the main limit |
| Latest level and YTD, current 60-day correlations vs ten-year averages, both Nifty betas | [Latest levels, year-to-date and rolling summary](../dashboard/dist/index.html#metrics) and [full-study betas](../dashboard/dist/index.html#headline). A beta here is the estimated return change per 1% move in the input. |
| Correlation heatmap with frequency toggle | [Heatmap](../dashboard/dist/index.html#heatmap) |
| Annotated ten-year rolling chart | [Rolling and events](../dashboard/dist/index.html#rolling) |
| Lead–lag chart | [Lead–lag](../dashboard/dist/index.html#leadlag) |
| Drill-down for date, frequency and Brent currency | [Filters](../dashboard/dist/index.html#filters). Change a filter and select Reset to return to the fixed study view. |
| Checked commentary and committee recommendation | [Commentary](../dashboard/dist/index.html#commentary), [decision tests](../dashboard/dist/index.html#decisions) and [AI verification note](rendered/ai_usage_note.md) |
| Data notes with sources, dates, refresh and limits | [Sources and limits](../dashboard/dist/index.html#audit), [source clocks](source_timing.md) and [data sources](data_sources.md) |

## Also submit

| Item | Included output |
|---|---|
| Compiled dataset and data dictionary | [Evaluator workbook](../data/final/crude_rupee_nifty_dataset.xlsx), [daily CSV](../data/final/dataset_daily.csv) and [dictionary](data_dictionary.md) |
| Code to rebuild from raw sources | [Publisher downloads and build commands](HUMAN_DOWNLOADS.md), [ingestion pipeline](../src/crn/ingest/pipeline.py), [alignment pipeline](../src/crn/align/pipeline.py), [Python lock](../uv.lock), and [Node lock](../dashboard/package-lock.json) |
| One-page insight brief | [A4 PDF](../brief/out/committee_brief.pdf) |
| AI usage note with prompts and verification | [AI verification note](rendered/ai_usage_note.md), [event prompt](ai/prompts/events_propose_v1.md) and [event checks](rendered/event_verification.md) |
| Ten-minute presentation | [PDF](../slides/out/committee/deck.pdf), [PowerPoint](../slides/out/committee/deck.pptx) and [timed notes](rendered/committee_speaker_notes.md). The 9:40 plan includes a two-minute dashboard walkthrough; it has not been rehearsed aloud, and Q&A is separate. |

## Six scoring categories

| Category | Weight | Coverage and limits |
|---|---:|---|
| Value of the insight | 25 | Specific committee decision and review rule. The Brent estimate is exploratory and the wide range leaves a meaningful increase possible. |
| Dataset compilation | 20 | April 2016 through the 27 November 2026 common cutoff, with ten years of daily and aggregated returns. [Cleaning and validation](../data/interim/validation_report.md) record holiday mismatches, missing rows and outliers. The [manifest](../data/raw/manifest.csv) and [dictionary](data_dictionary.md) trace series, units and definitions. [Source terms](../LICENSING.md) govern access to the withheld originals. |
| Analytical | 15 | Common-date log returns, end-of-period sampling, rolling and regime checks, paired comparison, and lead–lag sensitivity. The loss test uses price-index returns from the next open. Sparse episodes, asynchronous publication and the already-seen period limit trading use. [Reproduce the exhibit](verify_committee_finding.md). |
| Use of AI | 15 | Verified event proposals, checked commentary and reproducible question tools. The [AI note](rendered/ai_usage_note.md) records accepted, corrected and rejected work and links to prompts. |
| Dashboard design | 15 | Decision and finding first, [Detailed analysis](../dashboard/dist/index.html#analysis) for filters and source checks, and [guided replay](../dashboard/dist/index.html#replay). The public companion offers fixed summaries and an illustrative simulation. |
| Communication | 10 | One-page brief, editable deck, notes, and a first-screen explanation of what would trigger a review. Presenter rehearsal and live Q&A remain separate. |
