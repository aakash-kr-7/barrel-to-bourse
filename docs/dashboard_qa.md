# Dashboard QA review

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

The final design and readability review of the signed-off dashboard, done by a reviewer
who did not build it. It reads the screenshots at 1440, 1280 and 390 pixels and the
printed signed-off view against `dashboard/DESIGN_SPEC.md`, section by section, and the
automated results of the parity, torture, accessibility, DOM-text and offline checks.
Every fix changes presentation only: no registered number changed, and the facts hash is
the frozen one [D-128].

## Self-guided redesign after release

After the release review the dashboard was rebuilt around the committee's questions
[D-131]: an answer-first summary (finding, interval, action, the three decision-test
verdicts and one chart of the four betas), a chapter rail, the filter panel moved above
the evidence it changes, a plain-language takeaway on every chapter, an event stepper on
the rolling chart and motion that respects reduced-motion settings. No section, chart,
table, filter, interval, caveat, source or audit table was removed, and no registered
number changed; the facts hash is the frozen one.

The full gate set was rerun on the real data after the change: all seven gates pass
(build, parity, torture, accessibility, DOM text, offline, screenshots and print). Four
problems were found and fixed on the way: a fade that lowered text contrast while it ran,
a scope label that changed the commentary's text in explore mode, a header and a table
that overflowed a phone screen, and overlapping axis labels on the summary chart. The
screenshot script now allows more Tab presses before the filters, because the chapter
rail and the summary's links come first in reading order.

## Detailed analysis organised by the assignment questions

Detailed analysis now follows the assignment [D-142]. The sidebar reads: Answer and
recommendation, Q1 to Q5 in the assignment's own wording, When it breaks, Decision tests,
Monitoring playbook, Compile and clean, AI use and checks, and Sources, dictionary and
limits. Every page answers its question in one sentence before the main chart, then says
what the result means for the committee and how sure the estimate is; tables, p-values
and method notes sit in collapsed blocks. The filters are a sticky bar, and each chart
carries one icon: fixed result or follows filters. Two new pages show the alignment funnel
with the reason each date was left out, and the AI event and commentary checks. No
registered number changed; the facts hash is the frozen one.

All seven gates pass on this build. The gate run caught two copy slips, both fixed: the
rolling page had lost its required event-pin sentence, and its subtitle used window
lengths in a form the number check does not accept.

## Evaluator review update

The overview now follows Answer, Evidence and Act. Detailed analysis holds the full
monitoring playbook, data verification and model evidence. The filter bar shares one
selection across both views. It stays visible during desktop scrolling and flows with
the page on phones [D-143, D-148].

The rolling charts use a calendar time scale. The overview identifies events in a short
key, and the timing exhibit compares the same date with the next trading date. The
horizon exhibit shows uncertainty alongside the Brent correlations. The monthly
two-factor result appears with its descriptive scope in Detailed analysis [D-147].
The question box retrieves selected answers from the checked briefing bank offline.

The release recheck covers keyboard filter navigation and reset, focus visibility,
desktop and phone layouts, signed-off and Explore modes, chart and text accessibility,
offline opening, and the printed view.

## Automated gates on the final build

`uv run python dashboard/scripts/qa_all.py`, run on the rebuilt dashboard after every fix
below. Results are written to `build/qa/dashboard/`.

The presentation update [D-132] adds browser checks for single-section navigation,
direct links to decision tests, Back, filter retention, and dictionary search. The
screenshot check opens each section at each viewport, and axe checks the finding,
dictionary and correlations in dark mode.

| Gate | Result |
|---|---|
| Single-file build and size budget | Pass. HTML, data and script within budget |
| Parity (Python against the browser engine; every fact label) | Pass. All parity cases match; no label or provenance mismatch |
| Torture (filter combinations, independent recomputation) | Pass. Every state clean |
| Accessibility (axe-core, keyboard) | Pass. No serious or critical violation in signed-off, explore or expanded-table states |
| DOM text (number check, banned phrases, FX sign phrase) | Pass |
| Offline (Chromium and Edge from `file://`, no network request) | Pass |
| Screenshots and print | Pass. Three widths and the signed-off print |

The first rerun after the fixes failed twice, and both failures were fixed before release:
the DOM number check rejected a label that contained a digit, and axe reported the newly
scrollable tables as not reachable by keyboard.

## Findings and fixes, section by section

| Section | Finding | Fix |
|---|---|---|
| Key metrics | The financial-year-to-date line gave no base date; the calendar-year line did | Base-date line added under the financial-year value |
| Rolling correlation | Event pins a few sessions apart printed on top of each other, and the "Unusual window" label sat on the pin row; at 390 px the pins merged into one block (FIX-LOOP-003) | Close pins are staggered over three rows; on narrow screens only the hairlines show, and the numbered list below names each pin; the window label moved to the bottom of the plot |
| Lead-lag | The "Why +1 day?" note attributed the lag to the clocks ("can only reach Nifty on day t+1") and gave a single FBIL time that disagrees with the source timing note. The band legends did not say which mark was which | Reworded: the lag is consistent with asynchronous clocks and does not show which market moved first; the legend names the shaded band, the dotted lines and the asterisks |
| Rupees vs dollars | The Nifty 50 and Nifty 500 end-labels of the rolling betas overlapped | Line end-labels are spread by rank in every line chart |
| Regimes | Up to twelve two-line labels shared a fixed-height whisker chart, so labels overlapped on screen and in print (FIX-LOOP-004) | Whisker charts grow with their row count |
| Decision tests | Hedge panel titled "equal-notional" and claimed both hedges carry the same amount, though holdout notionals differ; two columns with no registered fact showed dashes; strategy codes unexplained; hedge-difference rows used code names; the Brier skill axis printed every tick as 0.00; replay values ran into the text; the next-open step read "first eligible execution" | D-112 comparator wording and a note that holdout notionals differ; the two blank columns removed; reader names for each strategy and comparison; Brier scores plotted times one hundred with the data table still showing the registered facts; replay values labelled; the next-open step says the study has no evidence the Brent print was public before that open |
| Commentary | Section heading repeated by the document's own title; the hypothesis scorecard listed up to nine unlabelled numbers; the footer said the author had checked every number, which the owner review has not yet recorded | Duplicate heading removed; each scorecard value labelled; footer now states only what is recorded: the automated gate and the published edit record |
| Data notes | "Limitations" heading repeated | Duplicate removed |
| Print (A4 landscape) | Charts were laid out at the 1440 px screen width before printing, so their right edge was cut off on paper; regime panel headings stayed on one page above an empty box while their charts moved to the next | The print run lays charts out at the printable page width; headings are kept with the content that follows |
| All tables at 390 px | Headers split mid-word ("Outco me", "Strateg y") because cells allowed breaks anywhere | Words break only when they cannot fit; narrow tables scroll sideways inside a focusable, labelled region |

## Checked and found consistent

- **Chart choice.** Lines for change over time, bars for lag profiles and probabilities,
  whiskers for estimates with intervals, a diverging heatmap for the correlation matrix.
  No dual axes anywhere.
- **Series colours.** Each series keeps one colour across every chart (crude orange,
  rupee green, Nifty 50 solid, Nifty 500 dashed).
- **Intervals.** Every reported correlation and beta shows its 95% interval, as a band or
  a whisker, with the interval text beside the value.
- **Sign convention.** Every section that shows USD/INR carries the sign phrase; the DOM
  check enforces it.
- **Source lines.** Every chart has a source caption naming the publishers and the result
  file.
- **Zero baselines.** Correlation, beta and difference charts draw the zero line; the
  probability bars start at zero.
- **Plain-English layer.** Every section has a question as its title, a one-line
  subtitle and a "How to read" panel.
- **Annual caveat.** The financial-year rows carry "n = 10 years; |r| must exceed 0.63 to
  be significant at 5%".

## Known limitations kept

- Several chart titles describe the chart rather than state a takeaway (lead-lag,
  rolling betas, hedge paths). Their content depends on the user's selection in explore
  mode, so a fixed takeaway sentence could be wrong; the section question and the
  subtitle carry the reading.
- The rolling chart shows one line by default. The specification adds the rupee line when
  the index filter is the Nifty 500 alone, and the default filter is both indices.
- In the heatmap the Brent (INR) row and column read "–" when the crude unit is USD; the
  crude-unit control switches them on.
- The full print view includes every detailed section; long tables continue across pages with
  their header rows repeated by the browser. Printing from the browser menu lays charts
  out at the window's width; a window about as wide as the printed page gives the best
  result.
- In the regime panels the correlation axis runs from −1 to +1, so intervals of a few
  hundredths are short marks behind the dot; the data table under each chart gives them.
