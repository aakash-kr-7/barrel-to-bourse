# Committee evidence

**Should sharp moves in Brent or the rupee change the Indian equity allocation?**

The Nifty 500 tended to fall when the rupee weakened. The same-date daily correlation
was **−0.46 in 2026 through 27 November** (213 sessions) and **−0.27 in 2024–2025**
(472 sessions). The change was −0.18, with a 95% confidence interval of −0.35 to +0.02.
That range includes zero, so a lasting shift is uncertain.

**Keep the allocation. Monitor the rupee.** Review exposure at the next meeting if an
existing alert fires. [Trading tests](rendered/results_decision.md) · [Monitoring rules](rendered/playbook.md)

## Five assignment answers

Source: the sibling checkout's `reference/Assignment.docx`, “The analysis must answer” under Problem statement. SHA-256 `b37177a6d4d46365461a66b9cb4bafc0fe36b9e3ce626c7e30be406a06ff25f`.

| Assignment question | Current evidence in v2 | Committee implication |
|---|---|---|
| 1. How strongly are Brent, USD/INR, Nifty 50 and Nifty 500 returns correlated daily, weekly, monthly and annually? | [Q1 results](rendered/results_q1_q3.md#return-frequency), `build/dashboard_data/results/q1_corr.json`. The matrices cover daily through annual, with total-return equity indices and fiscal/calendar variants. | FX and Nifty 500 are negatively correlated daily, weekly and monthly. Brent varies with frequency. Annual samples are thin (10 fiscal years and nine calendar years). The new matched-date panel answers the daily period question. |
| 2. Has the relationship changed over time, and are there anomalies? | [Rolling stability](rendered/results_q1_q3.md#rolling-stability) and [regime results](rendered/results_q4_q5_regimes.md#regimes), `q2_rolling.json`, `q2_anomalies.json`, `regimes.json`. | The 60- and 180-session views show how correlations changed. The scan flagged unusual periods for oil and equities. The volatility check asks whether large moves happened together. |
| 3. Does crude or FX lead equities by days or weeks? | [Lead and lag](rendered/results_q1_q3.md#market-timing), [source timing](source_timing.md), `q3_leadlag.json`, `q3_tz_split.json`, and the [frozen tests](rendered/results_decision.md). | A crude lag crossed its scan-adjusted band. Next-date overnight and intraday slopes had intervals spanning zero. Different fixing and close times limit interpretation. The frozen tests govern trading. |
| 4. Does the broader Nifty 500 react differently from the Nifty 50? | [Paired spread](rendered/results_q4_q5_regimes.md#compare-indices), `q4_spread.json`. The matched-date return and volatility comparisons use both TRI series. | The paired daily oil and FX slope differences had intervals spanning zero. Assess index sensitivity on the same dates. |
| 5. Is Brent priced in rupees a better signal than Brent priced in dollars? | [Currency comparison](rendered/results_q4_q5_regimes.md#compare-oil-currencies), `q5_models.json`, `q5_variance.json`, and the [rupee-priced shock test](rendered/results_decision.md). | Daily Brent in INR and USD correlate about +1.00. Separate Brent and FX terms fit better than the INR blend; this is a same-day fit comparison. The shock test failed its trading gate. |

Existing exhibits and evidence remain available in Detailed Analysis. Sources, alignments and time conventions are documented in the [data dictionary](data_dictionary.md), [methodology](methodology.md), [source timing](source_timing.md) and [raw-file manifest](../data/raw/manifest.csv). The [AI usage note](rendered/ai_usage_note.md) records the event and commentary verification.

### Supporting exhibit — same-date daily return correlations

Pearson correlation with 95% block-bootstrap interval in brackets. Dates and counts apply to all five displayed pairs, including the Nifty 50 comparison. Oil means Brent spot in USD. A rise in USD/INR means the rupee weakens.

| Period | Usable dates | Sessions | Brent and USD/INR | Brent and Nifty 500 TRI | USD/INR and Nifty 500 TRI | Brent and Nifty 50 TRI | USD/INR and Nifty 50 TRI |
|---|---|---:|---:|---:|---:|---:|---:|
| Full study | 2016-04-04 to 2026-11-27 | 2,524 | 0.001 [−0.038, 0.059] | 0.055 [−0.048, 0.124] | −0.326 [−0.376, −0.268] | 0.062 [−0.032, 0.129] | −0.320 [−0.369, −0.266] |
| 2024–26 through cutoff | 2024-01-02 to 2026-11-27 | 685 | 0.133 [0.054, 0.201] | −0.120 [−0.219, −0.013] | −0.347 [−0.450, −0.231] | −0.102 [−0.187, −0.005] | −0.344 [−0.447, −0.225] |
| 2024–25 | 2024-01-02 to 2025-12-31 | 472 | 0.114 [−0.012, 0.223] | −0.018 [−0.127, 0.081] | −0.274 [−0.374, −0.160] | −0.005 [−0.102, 0.088] | −0.268 [−0.365, −0.155] |
| 2026 through cutoff | 2026-01-02 to 2026-11-27 | 213 | 0.150 [0.020, 0.290] | −0.223 [−0.395, −0.038] | −0.457 [−0.576, −0.285] | −0.189 [−0.338, −0.030] | −0.445 [−0.565, −0.275] |

In 2024–25 the oil–equity estimates were close to zero. In observed 2026 they were negative for both indices. The Nifty 500 oil correlation changed by −0.204 [−0.404, 0.009] between these two samples. The Nifty 50 exploratory oil change interval just excludes zero (−0.184 [−0.363, −0.005]), while its FX change interval includes zero (−0.177 [−0.346, 0.020]). Both indices support the same monitoring interpretation. The intervals for differences across periods do not test differences between indices, and the existing Q4 paired slope comparison leaves those index differences unresolved.

Daily returns are the existing log returns multiplied by 100 after inner alignment. The 2015 history is warm-up and the first reported return is on 4 April 2016. The 31 March 2016 seed level stays in the provenance trail. No return or date was imputed. Every period uses the intersection of complete Brent, USD/INR and both TRI dates. The common sample and point estimates reproduce the full-study Q1 daily figures at displayed precision.

## Exploratory check — do Brent and equities get volatile together?

| Period | First and last usable endpoints | Windows | Brent and Nifty 500 | Brent and Nifty 50 |
|---|---|---:|---:|---:|
| Full study | 2016-05-05 to 2026-11-27 | 2,505 | 0.693 [0.235, 0.796] | 0.730 [0.283, 0.820] |
| 2024–26 through cutoff | 2024-01-02 to 2026-11-27 | 685 | 0.256 [−0.170, 0.624] | 0.358 [−0.056, 0.702] |
| Excluding all windows touching 2020 | 2016-05-05 to 2026-11-27 | 2,245 | 0.338 [0.090, 0.537] | 0.379 [0.145, 0.572] |

The full-study Nifty 500 estimate falls by **0.355**, from 0.693 to 0.338, when all windows touching 2020 are removed. The 2024–26 estimate is 0.256, 0.437 below the full-study estimate, with an interval that includes zero. Nifty 50 shows a similar loss of strength. The positive relationship survives the exclusion in the point estimates and marginal intervals, but 2020 materially lifts the full-study estimate. Use it as context for concurrent stress.

For each aligned endpoint, take the sample standard deviation of the latest 20 study-sample daily log returns through that endpoint (denominator 19, daily percentage units, no annual scaling). Correlate the Brent and each equity volatility series. The 2024–26 comparison selects by endpoint, so its first 19 windows can include late-2023 returns. The exclusion uses the original aligned calendar and checks every constituent return's session date. It drops 260 endpoints from 2 January 2020 through 29 January 2021, including 19 early-2021 endpoints. Retained windows end through 31 December 2019 and resume on 1 February 2021. The two spans are resampled separately at their observed sizes.

## Uncertainty

The 95% intervals are marginal percentiles of 5,000 joint stationary-bootstrap draws with the study seed 20261204. The resampling keeps each date's series together. It uses the longest automatic block length across the Pearson influence series for the tested pairs in each contiguous span, with a minimum of five sessions for daily returns and 20 endpoints for volatility. In the daily table order the mean block lengths are 151, 37, 5 and 5. The volatility mean lengths are 36, 33 and 34/41 for the two separate exclusion spans. The 2026 minus 2024–25 interval uses differences between independently resampled disjoint period estimates. The volatility table reports uncertainty for each estimate and shows point differences only. Adjacent volatility windows share up to 19 returns, so their displayed count is a count of windows. The intervals reflect sampling variation under the block resampling approximation. Treat all comparisons as descriptive or exploratory. [Politis and Romano's stationary bootstrap](https://doi.org/10.1080/01621459.1994.10476870) · [Patton, Politis and White's block-length correction](https://doi.org/10.1080/07474930802459016)

## Monitoring and the frozen decision

Keep the current allocation. Watch USD/INR alongside equity exposure and check Brent when the print is available. Use the existing alert and review policy. The risk team checks the 20-session FX return against 2.15% after the FBIL fixing, and the 3.88% daily Brent-INR shock over the last five aligned sessions once the prints are available. Review exposure and stress-test at the next meeting if either fires. FX fixing, NSE close and Brent assessment occur at different times, so the same-date correlations describe association. The timing evidence leaves a usable lead unresolved and provides no basis for causal inference.

The frozen holdout shock test gave a next-week loss risk difference of **−3.1 percentage points** (95% interval −18.0 to +13.8, 23 episodes) and a **NO-ACTION** gate. The stress-conditioned hedge had a **0.72 percentage point worse** average loss on the worst five-session outcomes than the matched static hedge after base costs (95% interval +0.37 to +0.94). Crude and FX predictors added no demonstrated downside skill beyond the volatility-only baseline. The tests support monitoring and leave the mechanical hedge or rebalance unsupported. [Frozen decision results](rendered/results_decision.md) · [Monitoring playbook](rendered/playbook.md) · [Source clocks](source_timing.md)

## Dashboard handoff

- [Machine-readable exhibit](../build/dashboard_data/committee.json) supplies the headline, decision copy, exact usable date list, per-period estimates, interval bounds, bootstrap settings, exclusion spans and source records. Both v2 dashboards use this file for the fixed committee answer. Filters still drive the exploratory views.
- The JSON records the SHA-256 of the compiled input and raw manifest and names the exact publisher files used, with publisher URLs, retrieval timestamps and hashes. Follow the aligned panel's `src_brent_usd`, `src_usdinr`, `src_n500_tri` and `src_n50_tri` references to the source file and row for any usable date. Follow the previous aligned row for its return denominator. [Raw-file manifest](../data/raw/manifest.csv) · [Data dictionary](data_dictionary.md)
- From v2, run `uv run python -m crn.analysis.committee` to regenerate the exhibit, `npm run build --prefix dashboard` for the offline HTML, and `uv run streamlit run app.py` for the live dashboard. The appendix and released decision facts continue to use their existing inputs.
- Build validation checks the shared exhibit structure and matches its cutoff and dates to the offline return bundle. For a presentation check, compare the first visible headline and the 2026 row on both dashboards, change the date or frequency selector, and confirm the fixed committee evidence stays in place while the selected analysis updates. Expand the volatility check and verify the full, recent and 2020-excluded rows.
