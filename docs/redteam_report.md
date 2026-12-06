# Independent replication and red-team report

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

This report records how the study's numbers were checked by reviewers who did
not build them, what they tried to break, and what remains open. Ledger
references point to the full evidence [D-109, D-110].

## Verdict

- **Numbers.** Every replicated figure matched: the dataset and return identity,
  the descriptive Q1–Q5 results, the three confirmatory decision tests and the
  hypothesis scores. A rerun of the frozen decision code on a clean checkout
  reproduced every committed decision output byte for byte. The holdout seal is
  unchanged and records a single unseal.
- **Headline.** Two reviewers applied the pre-registered rule independently,
  one through the project's selector and one by hand from the raw fact values.
  Both reached branch A, "rupee, not crude", with the action capped at
  monitoring. See `docs/headline.md`.
- **Blocking defects.** None. Three major findings concern wording and
  disclosure rather than values; they are carried as constraints on the
  evaluator-facing text below.

## What was checked

| Area | Independent check | Result |
|---|---|---|
| Raw data to facts | Five dates traced from the physical source rows (EIA, RBI, FBIL, NSE files) through the manifest hashes, interim provenance and final panel to the facts | Match |
| Brent-INR identity | Brent-INR return against Brent-USD plus USD/INR return on every aligned row | Match to floating-point precision |
| Calendar | Union, aligned, excluded and in-sample date counts by category | Match |
| Descriptive results | Correlations, betas, nested models, lead-lag band, regimes and spreads recomputed with separate code | Match within tolerance |
| Decision tests | Shock study, walk-forward hedge and downside model recomputed without the project's estimators; frozen code rerun on a clean checkout | Match; rerun byte-identical |
| Look-ahead | Future rows perturbed; earlier features, regimes, hedge ratios and model inputs unchanged | Pass (by observation date) |
| Protocol integrity | Code hash against the seal; no change to the frozen protocol or study settings since the protocol tag; first holdout output dated after the tag | Pass |
| Dashboard | Browser engine against Python on the parity cases; offline render | Match |
| AI event intelligence | Sample of verified events re-checked against primary sources | Agree, with two link-status corrections logged |
| Headline rule | Rule applied twice, independently | Branch A, action monitor |

## Attacks on the headline

| Branch | Strongest attack | Answer |
|---|---|---|
| A rupee, not crude (chosen) | Rupee weakness and equity falls share a common cause, foreign risk-off flows, so the rupee "effect" is a proxy for global risk. | Stated as an association, not a cause. Controlling for same-day VIX shrinks the rupee coefficient but its interval still excludes zero. |
| A | "Not crude" overstates: crude matters, just not linearly on average. | The headline says crude's association changes sign with the type of shock, and the limits section explains that the two regimes cancel. |
| B classify the shock | Demand and supply days are labelled with same-day market moves that are known only after the NSE close. | B is not chosen. The labels are described as descriptive buckets. |
| C signal passed | Not met: the shock gate gave no action and the conditioned hedge did worse than the static hedge. | Correctly rejected. |

## Findings and how they are handled

| Finding | Severity | Handling |
|---|---|---|
| Next-open availability: the downside model card and replay assume the Brent print was public before the next NSE open, and no timestamped record shows that | Major | Evaluator text describes the tests and the replay as observation-date scenarios. A real-time claim needs release-time evidence and a new registered test. |
| Trading-cost schedule outside the hashed freeze inputs | Major | Disclosed as a limitation of the hedge test. The schedule is unchanged since the protocol tag, and the conditioned hedge was worse than the static hedge under both the low-cost and the high-cost scenario. |
| Headline template can assert more than its gates test | Major | The headline wording describes an association, and finalisation refuses to publish if the shock-type test (H3) behind the "changes sign" clause does not hold. |
| Gate values on the dashboard not linked to facts | Major | Resolved: the decision table renders measured values and intervals through the fact registry; thresholds remain labelled protocol inputs. |
| Hedge comparator called "equal-notional" | Minor | Reword to "static hedge matched to the conditioned hedge's average development notional". |
| Newey–West lag rule at an exact integer boundary | Minor | Outside the study's sample sizes; recorded as an expected test failure. |
| Browser lead-lag accepts too few complete pairs | Minor | Resolved: the browser returns an "insufficient data" result if any lag has fewer than the required complete pairs. |
| Number check can run without a fact registry | Minor | Finalisation always checks against the registry. |
| KPI financial-year base date not shown; variance sentence wording; a regime beta quoted without its interval; H6 labelled with event windows; annual caveat not verbatim | Minor | Text and display fixes before release. |

## What this does not establish

- That any result is causal.
- That a signal could have been traded at the next open with the public data
  feed.
- That the shock-type split can be applied in real time.
