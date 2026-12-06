# Committee submission handoff: Brent brief and talk

Working record, 2026-12-06 IST, branch `v2-interactive` (worktree `crude-rupee-nifty-v2`). It is not evaluator material: exclude it from the next ZIP. The previous pass's handoff (the Brent increment study) is at commit `a12efeb`. Nothing was pushed, published or shared. Nothing was committed in this pass. The working tree holds the changes listed below.

**Preserved.** These are unchanged (hashes below):

- the frozen protocol and registry;
- the ledgers, which this pass did not edit;
- the released files in `submission/`, including the ZIP;
- the hashed contract and the evidence record.

`CRN_UNSEAL` was not set, and the holdout guard was not used. 2024–26 is treated as already seen. The replay is labelled descriptive.

## Inputs

| Input | SHA-256 (prefix) | Use |
|---|---|---|
| `build/results/brent_increment/evidence.json` (ignored; private) | `ca0bf71fcc6a` | Every new brief and deck number; full hash pinned in `brent_facts.py` |
| `docs/analysis_contracts/brent_increment_v1.yaml` | `5d072757e8a2` | Gate parameters shown on the page (15 episodes, ±10 pp) |
| `build/facts/facts.json` / `facts.lock.json` | `19a2f818644a` / `fa51a208b356` | Frozen registry, read only |
| `data/final/dataset_daily.parquet`, `dataset_daily_native_nse.parquet`, `data/interim/local/clock_evidence/alfred_dcoilbrenteu_vintages.csv` | `70dd8b602954`, `e308993da8cd`, `a7d3acb2dcd4` | Replay only |
| `docs/event_log.csv`, `docs/rendered/event_verification.md` | unchanged | The AI slide's examples are EV033 (accepted), EV001 (rejected) and EV028 (source corrected) |
| `Downloads/Assignment.docx` (read only, copied to the scratchpad) | — | Requirements and the six scoring categories |

## Outputs

| Output | SHA-256 (prefix) | Note |
|---|---|---|
| `brief/committee_brief.html.j2` | `1aae3717b335` | A4 brief template; exhibit is SVG positioned from facts |
| `brief/out/committee_brief.pdf` (ignored) | `abd88648d48a` | One A4 page; IBM Plex embedded; evidence text `10fe42d88ceb` |
| `slides/COMMITTEE_SPEC.md`, `slides/committee_notes.md` | `5cb39f7c441c`, `53197d5a34f2` | Seven main slides and four appendix slides; timed script |
| `slides/build_committee_deck.py` | `b98aa927519d` | Reuses `build_deck.py` primitives, PowerPoint export and number check |
| `slides/out/committee/deck.pdf` / `deck.pptx` (ignored) | `8e0d03f4b90b` / `77de305c14b6` | 11 pages; notes embedded in PPTX; `checks.json` beside them |
| `docs/rendered/committee_speaker_notes.md` (ignored) | `7efd42755621` | Rendered notes |
| `docs/assignment_coverage.md` | `90ec6f913c97` | Coverage map and six-category audit |
| `src/crn/report/brent_facts.py` | `9ef77a220d6a` | In-memory facts from the pinned evidence, replay and contract. Refuses an unpinned record and never shadows a frozen fact. |
| `src/crn/analysis/brent_replay.py` → `build/results/brent_increment/replay.json` (ignored) | `35a2d8dae4d4` → `0881f45394d3` | Latest dual-stress day (2026-07-13), chosen by date before outcomes. Shows both entry clocks and the signed monitoring legs. |
| `tests/unit/test_brent_committee.py` | `1b41b94f9021` | 9 checks |
| `slides/SLIDE_SPEC.md` (v2 slide 7) | `17a170ea07cf` | Gate corrected to "estimate at least +10.0 pp and lower bound above zero". `slides/out/deck.*` rebuilt (`b9302619…`/`cc6ca606…`). `submission/deck.*` keeps the released wording. |

**Edited files:**

- `src/crn/report/committee_facts.py`: calls the Brent layer.
- `render.py`: two new templates and `evidence_sha`.
- `brief.py`: `build_release` takes a source, check file and stem; its defaults are unchanged.
- `cli.py`: adds `crn docs committee-brief`.
- `.gitignore`: adds `/brief/committee_brief.html`.

## Commands and receipts

| Command (v2 root, `.venv`) | Receipt |
|---|---|
| `python -m crn.analysis.brent_replay build/results/brent_increment` | `replay.json` `0881f453…` |
| `python -m crn.cli docs committee-brief` | 1 A4 page; numcheck 77 facts, 0 violations, 0 sentinel errors |
| `python slides/build_committee_deck.py` | PowerPoint COM export. 11 slides = 11 PDF pages = 11 thumbnails. Main time 520 s. Overflow none, under-16 pt text none, numcheck 130 facts, 0 violations, 0 sentinel errors. |
| `python -m crn.cli docs render` | 18 documents; numcheck 1,269 facts, 0 violations. `START_HERE.md` unchanged. |
| `python -m crn.cli docs deck` (v2 deck) | 21 slides; overflow none; numcheck clean |
| `crn verify numcheck` on the committee deck PDF, v2 deck PDF and notes | 130, 103 and 27 facts; all clean |
| `pytest tests/unit` | 285 passed, 0 failed, 0 skipped (96 s) |
| `ruff check src tests app.py slides/build_committee_deck.py`; `mypy src` | Clean. `ruff format --check` flags two files this pass did not touch (`export/dashboard_narrative.py`, `interactive/ui/committee.py`). |
| Link check (`curl -L`) | Brief: public study (`#answers` anchor present), EIA RBRTEd, FBIL and NSE Indices historical data all returned 200. The deck has no hyperlinks. The relative links in the coverage map resolve. |
| Frozen hashes after the run | `facts.json`, the lock, `holdout_seal.json`, the three ledgers, `methodology_frozen.md`, `submission/*` (ZIP `42df4725…`), the contract and `evidence.json` are unchanged |

## Decisions and evidence status

- **Selected finding:** contract brent-increment-v1, exploratory fallback. The action is unchanged from the study: keep the allocation and the rupee-led monitoring; add no Brent trigger, index switch or hedge.
- **Headline number:** Nifty 500 dual-stress minus rupee-only, +0.5 pp (95% CI −18.5 to +22.1), 16 days in 14 episodes against 104 rupee-only days.
- **Main caveat:** power. The page states the unresolved upper bounds and the contract's coverage and precision shortfall.
- **Thresholds:**
  - The signed monitoring thresholds (USD/INR 20-session ≥ 2.15%, rupee-priced Brent ≥ 3.88% on any of the last 5 sessions) appear only as the review rule, the place where the original monitoring policy applies.
  - The study's development P95 triggers appear only to define the stress states.
  - The shock gate is shown as G2 plus G3: the estimate is at least +10.0 pp and the lower bound is above zero.
- **"Re-test Brent only on data after 2026-11-27"** is a proposal for the owner, not a signed rule.
- **Replay:** one day, descriptive. The existing alert fired through the rupee-priced Brent leg. Neither index reached −2% under either clock.
- **AI slide:**
  - Useful and verified: EV033, an excise cut on a dual-stress day, confirmed by PIB.
  - Rejected with its source: EV001.
  - Source corrected: EV028.
- **Legibility:**
  - Main-slide text is at least 16 pt; only the footer is smaller.
  - On an image 2.5 m wide, 16 pt has an em height of about 42 mm. That meets the distance/200 guideline to about 8 m.
  - The 480 px thumbnails were inspected and read cleanly.
- **Timing:** recorded with a synthetic voice (Windows SAPI, Microsoft David, rate −1), reading the rendered script with stage directions removed. **No presenter rehearsal took place.**

| Slide | Plan (s) | Recorded speech (s) | Words |
|---|---|---|---|
| 1 Decision | 75 | 61.3 | 138 |
| 2 Signals | 70 | 57.1 | 101 |
| 3 Indices | 90 | 71.3 | 148 |
| 4 Replay | 70 | 54.8 | 104 |
| 5 Trading checks | 60 | 44.8 | 95 |
| 6 AI work | 55 | 42.2 | 83 |
| 7 Review rule and dashboard check | 100 | 47.3 (plus about 45 s of unspoken clicks) | 97 |
| Total | 520 (8:40) | 378.8 (about 121 words per minute) | 766 |

## Checks failed or skipped

- **Failed, then fixed during the pass:**
  - The first brief layout ran to 2 pages.
  - SVG text halos doubled the PDF text layer.
  - An uppercase style changed a sentinel ID.
  - Some PowerPoint date wraps split number tokens.
  - Three phrases were not on the number whitelist.
  - All were fixed by layout or wording. No whitelist pattern was added.
- **Skipped:**
  - Presenter rehearsal, which needs a person.
  - Integration and dashboard tests: no dashboard change.
  - Repackaging the ZIP, which was not authorised.
  - A full `crn all` rebuild.
  - Ledger entries, which need an owner instruction.

## What the next pass needs

1. An owner decision on these artefacts and on recording the study as D-153 with its R-entries (append only). The ownership appendix slide says "pending".
2. A presenter rehearsal with a stopwatch. Replace the synthetic timing in the notes and in this record.
3. Extend `docs/ai_usage_note.md` to the v2 AI Analyst and to this pass. Add the Brent exhibit to the dashboard if adopted.
4. If the owner approves, repackage. Ship the brief and deck from `brief/out/committee_brief.pdf` and `slides/out/committee/`, and include `replay.json`. Exclude this handoff. `submission/deck.*` still carries the uncorrected slide-7 gate wording.
5. Any re-run that changes `evidence.json` or `replay.json` must update the pinned hashes in `brent_facts.py` deliberately; the layer refuses otherwise.
