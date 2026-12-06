# Assignment coverage map

This map traces each requirement in the assignment brief to the artefact that answers it,
and audits the work against the six scoring categories. Status is **Met**, **Partly met**
or **Gap**. Statistics are not repeated here; each linked artefact renders its numbers from
the registered facts and passes the number check. USD/INR is INR per 1 USD; a positive
return means the rupee weakens.

## Committee deliverables for the Brent finding

| Deliverable | Path | Status |
|---|---|---|
| One-page A4 brief | `brief/out/committee_brief.pdf` (source `brief/committee_brief.html.j2`) | Met: one A4 page, number check clean, four links resolve |
| Ten-minute deck, PDF and PowerPoint | `slides/out/committee/deck.pdf`, `slides/out/committee/deck.pptx` (spec `slides/COMMITTEE_SPEC.md`) | Met: seven main slides and four appendix slides |
| Speaker notes | `slides/committee_notes.md`, rendered to `docs/rendered/committee_speaker_notes.md`; also in the PPTX notes | Met: timed cues; recorded with a synthetic voice, no presenter rehearsal |
| Shared evidence record | `build/results/brent_increment/evidence.json` and `replay.json`, read through `src/crn/report/brent_facts.py` | Met: both hashes are pinned; a different record is refused |

The brief and the deck lead with the same action, mechanism, plausible range, review rule
and caveat. The main exhibit (brief exhibit; slide 3) shows the Brent and rupee stress
states and both Nifty outcomes on identical dates.

## The five assignment questions

| Question | Answer | Status |
|---|---|---|
| Q1 Correlation at daily, weekly, monthly and annual frequency | [Q1 results](rendered/results_q1_q3.md#return-frequency); deck appendix A1; dashboard heatmap | Met; annual results carry the small-sample caveat |
| Q2 Change over time and anomalies | [Q2 rolling stability](rendered/results_q1_q3.md#rolling-stability); [committee evidence](committee_evidence.md); event timeline in the dashboard | Met |
| Q3 Lead or lag | [Q3 lead and lag](rendered/results_q1_q3.md#market-timing); [market clocks](source_timing.md); deck slide 4 replay | Met; Granger test not run (optional in the brief) |
| Q4 Nifty 500 against Nifty 50 | [Q4](rendered/results_q4_q5_regimes.md#compare-indices); deck slide 3 and the paired difference | Met |
| Q5 Crude in rupees against crude in dollars | [Q5](rendered/results_q4_q5_regimes.md#compare-oil-currencies); deck slide 2; brief mechanism section | Met |

## Method requirements

| Requirement | Where | Status |
|---|---|---|
| Ten years of daily data from April 2016, aligned on common trading days, holiday handling documented | [Data sources](data_sources.md); `data/final/calendar_audit_summary.csv` | Met |
| Crude priced in rupees as a derived series | [Data dictionary](data_dictionary.md) (`brent_inr`) | Met |
| Price or total-return index stated, with reason | [Data sources](data_sources.md); brief and deck label the outcome as the price index | Met |
| Every value traceable; data dictionary | `data/raw/manifest.csv`; [data dictionary](data_dictionary.md); facts registry | Met |
| Returns, not levels; daily, weekly, monthly, annual series | [Methodology](methodology.md); `data/final/dataset_*.csv` | Met |
| Correlation matrices, rolling 60 and 180-day, lead-lag 1 to 20 days, regimes, sensitivities | Results pages above; [regimes](rendered/results_q4_q5_regimes.md#regimes) | Met |
| AI used where it adds value, with checks | [AI usage note](rendered/ai_usage_note.md); [event verification](rendered/event_verification.md); deck slide 6 | Partly met: the note does not yet cover the v2 AI Analyst |
| Dashboard led by the headline, with filters and data notes | Offline dashboard and `app.py` workbench | Partly met: the Brent increment exhibit is not yet in either dashboard |
| Compiled dataset and rebuild code | `data/final/crude_rupee_nifty_dataset.xlsx`; `uv run crn all` | Met |
| Ten-minute presentation of the dashboard | Deck slide 7 includes a one-minute dashboard check | Met, subject to rehearsal |

## Audit against the six scoring categories

| Category (weight) | Evidence | Assessment |
|---|---|---|
| Value of the insight (25) | Brief and deck slide 1: one action, one number with its interval and episode count, a review rule and the power caveat | Strong on decision value. The headline is a null result; its value is that it stops a Brent trigger the data cannot support. |
| Dataset compilation (20) | Manifest hashes, calendar audit, dictionary, rebuild route | Unchanged by this pass and previously audited. |
| Analytical (15) | Hashed contract, episode resampling, volatility matching, crisis exclusions, weekly-release timing, frozen decision tests | Strong. All of it is exploratory, because 2024–26 had already been seen. |
| Use of AI (15) | Deck slide 6: one verified contribution, one rejected claim with its source, one source correction | Partly met until the AI usage note covers the v2 AI Analyst. |
| Dashboard design (15) | Offline dashboard and workbench | The new finding lives in the brief and deck only. |
| Communication (10) | One A4 page, seven main slides with one question each, appendix for detail | Met. Timing comes from synthetic narration; a presenter rehearsal is still needed. |

## Open gaps

1. Record this study as an owner decision in the ledger; the appendix slide marks this as pending.
2. Extend the AI usage note to the v2 AI Analyst.
3. Add the Brent increment exhibit to the dashboard if the committee adopts it.
4. Rehearse the talk with a presenter and replace the synthetic timing.
5. Repackage the evaluator ZIP only after the owner approves these artefacts.
