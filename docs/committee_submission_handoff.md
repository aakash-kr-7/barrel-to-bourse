# Committee submission handoff: dashboard routes, analysis rail and guided replay

Working record, 2026-12-06 IST, branch `v2-interactive` (worktree `crude-rupee-nifty-v2`, HEAD `a12efeb`). Not evaluator material: exclude it from the next ZIP. Nothing was committed, pushed, published, deployed or shared.

**Previous pass.** The Brent brief and talk record that this file held is preserved verbatim at [`docs/handoffs/2026-12-06_committee_brief_and_talk.md`](handoffs/2026-12-06_committee_brief_and_talk.md) (`053b03d931b0`). Its uncommitted working-tree files are untouched.

**Preserved.** The frozen protocol, fact registry and lock, holdout seal, ledgers, sealed decision outputs, `submission/*` and the Brent evidence record are unchanged (hashes below). `CRN_UNSEAL` was not set. No new hypothesis was tested; 2024–26 stays treated as already seen. The replay reuses the existing `results/decision_replay.json` export and registered facts and is labelled retrospective.

## Inputs

| Input | SHA-256 (prefix) | Use |
|---|---|---|
| `Downloads/Assignment.docx` (read only; copied to the scratchpad) | — | Expected output list and the six scoring categories |
| `build/dashboard_data/` (private; as-used bundle) incl. `results/decision_replay.json` | `a175b2c9174d` (replay) | Every offline number; no re-export |
| `build/facts/facts.json` / `facts.lock.json` | `19a2f818644a` / `fa51a208b356` | Replay facts (`decision.holdout.replay_*`, shock, hedge, thresholds) |
| `docs/public_evidence_inventory.md` | before edit | Limits for what the public page may carry |

## What changed

**Offline Vite app (private; `dashboard/`).**
- Three routes in the app bar: **Overview** `#dashboard`, **Detailed analysis** `#analysis`, **Run a simulation** `#replay`. One view shows at a time; every chapter stays mounted, so filters and charts keep their state.
- Overview: the decision, the two headline numbers and one compact chart (USD/INR–Nifty 500 correlation with 95% intervals in the four fixed periods, from `committee.json#daily`), plus two visible entry-point links.
- Detailed analysis: one rail, grouped Start / Key metrics / Five study answers / Decision / Data notes (the old jump bar and question bar are removed). An output map table links each assignment element (headline; latest and YTD; 60-session vs 10-year; betas; heatmap; annotated rolling; lead–lag; drill-down filters; commentary; data notes) to its section and states **Follows filters / date range / index** or **Fixed result**. The same label sits above every section heading. Filters now sit inside this view. Section order follows the assignment: metrics, betas, Q1–Q5, regimes, decision tests, commentary, data notes.
- Run a simulation (`src/sections/replay.ts`): (1) eligibility (test period, alert rule fixed earlier, signal 12.27% vs 3.88% alert, chosen as the largest alert after the period ended, "retrospective example, not a live call", not same-date) and signal timing with availability tags (timing uncertain / decision point / after the decision) plus a source-availability panel; (2) keep / hedge / cut decision with the model probability (13.2%) and the ordinary-day loss frequency (14.5%, n = 636); (3) only after the decision, the recorded five-session outcome (Nifty 500 −2.5%, Nifty 50 −2.0%), the ordinary-day 90% range (−3.4% to +3.2%), the path chart, per-choice comparison and the study recommendation. Reset clears the choice and returns focus to the title. All numbers are registered facts; paths come from the export. The axis says the path starts at the signal-day NSE close and the text says the overnight move was not avoidable at the open.
- `src/styles/views.css` (new). QA scripts `a11y.py`, `screens.py`, `torture.py` and `crn verify parity` now open the analysis route before using the rail; `screens.py` also captures the replay. `QA_SPEC.md` §2.3: after Reset the hash carries no filter state but keeps the route.

**Public companion (`public-companion/`, aggregates only).** Hero has two entry points (Detailed analysis, Run a simulation); the headline block gains a compact interval chart of the same two published estimates; a new **Run a simulation** section is a dateless illustrative scenario whose reveal shows only the three published aggregate test results; a new **Evidence and access** block (`#access`) gives the shareable route and the private-offline instructions. No new numbers. Inventory updated.

**Streamlit (`app.py`).** Unchanged; still optional behind `uv run streamlit run app.py`. Not run this pass.

## Outputs

| Output | SHA-256 (prefix) |
|---|---|
| `dashboard/dist/index.html` (ignored; private; 5.21 MB) — previous build replaced | `04cd515e09e4` |
| `dashboard/src/sections/replay.ts` (new) / `src/styles/views.css` (new) | `26afc158e52b` / `9708a3b445e4` |
| `src/components/app.ts` / `nav.ts` / `chapters.ts` | `6d1f6751b349` / `44d2a3a3cfd1` / `dcd256ab42d3` |
| `src/story/committee.ts` / `story.ts`, `tests/app.test.ts` | `1142d099cba3` / `108c99c84ae2`, `60b7aa8b1353` |
| `public-companion/index.html` / `study.js` / `style.css` (fonts and OFL files unchanged) | `3de3476000de` / `27e2486ec906` / `c42d8525df70` |
| `dashboard/scripts/views.py` (new browser check); `domtext.py` (reveals all three routes before reading text) | `98fb42cea6e7`; `1b54a43920f6` |
| `.gitignore` (adds `/build/qa/`, which now holds private screenshots and QA reports) | `2a2cf86663dd` |
| `docs/public_evidence_inventory.md`, `docs/evaluator_dashboard_handoff.md`, `dashboard/QA_SPEC.md` | `3bd732f6a9e3`, `a36e3ce213d1`, `5feed3cab15a` |
| Evidence: `build/qa/views_20261206/` (ignored; private screenshots of landing, analysis, replay before/after reveal, public landing/simulation/access at 1440 and 390; `report.json` `096d6996f9dd`; `receipts/` with every command output and the QA JSON reports) | — |

## Commands and receipts (v2 root; all on the final build)

| Command | Receipt |
|---|---|
| `npm --prefix dashboard test` | 50 passed (48 before; two new: routes and labels, replay hide/reveal/reset) |
| `npm --prefix dashboard run typecheck` | clean |
| `npm --prefix dashboard run lint` | eslint clean; Prettier clean |
| `npm --prefix dashboard run build` | validate, tsc, vite single file; budget HTML 5,212,639 / 8,000,000, data 4,599,093 / 6,000,000, JS 813,193 / 1,200,000 |
| `python dashboard/scripts/views.py dashboard/dist/index.html http://127.0.0.1:5181 <out>` (Playwright Chromium; offline file with `set_offline` and every non-`file:` request aborted; public served by `python -m http.server 5181` from `public-companion/`, non-local requests aborted) | 0 failures at 1440 and 390 on the final build (four clean runs after a test-timing fix, see below) |
| `python dashboard/scripts/a11y.py` | PASS, 0 serious or critical axe violations |
| `python -m crn.cli verify parity` | 852 elements, 465 facts, 21/21 cases |
| `python dashboard/scripts/domtext.py` | PASS, numcheck exit 0, 0 banned phrases, 0 FX gaps |
| `python dashboard/scripts/torture.py` | PASS, 416/416 states, 20/20 recomputes |
| `python dashboard/scripts/screens.py` | PASS, 65 files, 59 PDF pages |
| `ruff check` / `ruff format --check` on edited Python | clean |
| Public token scan | no ISO dates, episode ID, replay values or numeric runs in `public-companion/*`; "replay" appears only in prose |

Verified at both widths: landing shows only the overview with two entry points; Tab + Enter reaches Detailed analysis and focuses its title; arrow key on the frequency radiogroup enters explore and Reset returns to signed-off; Check source opens with Enter and Escape returns focus; rail (desktop) and picker (phone) reach a section; one rail; replay outcome hidden and empty before a decision, keyboard Space/Enter reveal moves focus to the outcome, keyboard Reset clears and refocuses the title; direct links `#replay`, `#heatmap`, `#dictionary`, `#decision-shock`, `#dashboard` and a filtered `#p=…&v=…` open the right view; no horizontal overflow; no network requests or console errors. Public: two hero entries, keyboard simulation, reveal, source dialog focus return, reset, all five anchors, no external requests.

**Public vs private, verified.** Public: rounded aggregates, a dateless illustrative scenario, no dates or episode values, no filters, served over HTTP. Private offline: full exhibits, filters, data notes and the dated retrospective replay of the 2026-03-12 alert from row-level-derived exports; runs from `file://` with networking disabled, no sign-in or keys.

## Six-category audit (this pass)

| Category | Status after this pass |
|---|---|
| Value of the insight (25) | Decision and compact chart lead the overview; the replay shows the decision against one recorded alert and points to the aggregate tests. |
| Dataset compilation (20) | Unchanged; data notes now labelled and one click from the output map. |
| Analytical (15) | Unchanged results; every exhibit states whether it follows filters or is fixed. |
| Use of AI (15) | Unchanged (AI section and question box kept). `docs/ai_usage_note.md` still needs this pass added. |
| Dashboard design (15) | Headline first, one rail, filters in the analysis view, expected output mapped, keyboard and phone verified. |
| Communication (10) | Public page gains clear routes and an access block; brief and deck untouched. |

## Checks failed or skipped

- **Failed, then fixed:** first `views.py` run failed public 390 Reset once; cause was the test pressing Enter before the dialog's queued `close` handler returned focus. The script now waits; three clean runs. First torture run failed `reset_ok` because Reset keeps `#analysis` in the hash; check and QA_SPEC updated to "no filter state". Initial path label said "since the open"; corrected after reading the runner (path starts at the signal-day close). First `domtext.py` run timed out (it waited for the overview heading while opening an analysis link) and, once fixed, failed the number gate on new labels ("10-year", uppercase "60-SESSION", bare step digits, the episode ID, "2%", publisher clock notes) and two FX labels. All were reworded or traced (`meta.json#sources`); no whitelist pattern was added.
- **Known limit:** the replay chart keeps light-theme series colours if the theme is toggled after reveal; Reset and reveal again redraws it.
- **Skipped:** Streamlit launch (no change); `offline.py` (Edge and timing) run; real-device mobile (Chromium emulation only); deployment of the public companion (not authorised; GitHub Pages still serves the previous version); ZIP repackaging; ledger entries.

## What the next pass needs

1. Owner review of the routes and replay wording; decide whether to commit this pass together with or apart from the Brent brief pass.
2. If approved, republish `public-companion/` to `gh-pages` and repeat the inventory's release checks on the live site.
3. Repackage the evaluator ZIP with the new `dashboard/dist/index.html` (and the brief/deck items from the previous pass); update the 10-minute talk's dashboard demo to Overview → Detailed analysis → Run a simulation.
4. Add this pass to `docs/ai_usage_note.md`; run `offline.py` before release.
