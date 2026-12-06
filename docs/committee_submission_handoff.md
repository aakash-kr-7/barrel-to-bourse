# Committee submission handoff

Pass 5 and public release, 6 December 2026 IST. Worktree `crude-rupee-nifty-v2`, branch `v2-interactive`, starting HEAD `35f36b4fdf9c17cf850a172a85e480b812af3d95`. The worktree started clean and the sibling `crude-rupee-nifty-dashboard` at `b153bac` was a read-only reference. This handoff is excluded from the evaluator ZIP.

## Inputs and decisions

- `Downloads/Assignment.docx`, SHA-256 `b37177a6d4d46365461a66b9cb4bafc0fe36b9e3ce626c7e30be406a06ff25f`. The [assignment coverage map](assignment_coverage.md) lists the five questions, eight dashboard requirements, five submission items and the six scoring categories.
- Read `V2_INVARIANTS.md`, `LICENSING.md`, the frozen protocol and `protocol-frozen` tag (`16149c46`), the dashboard handoff at `35f36b4:docs/committee_submission_handoff.md`, and the [brief and talk handoff](handoffs/2026-12-06_committee_brief_and_talk.md). The sibling `AGENTS.md` and handoff describe the legacy checkout. No `AGENTS.md` was present in the active worktree or its parent chain.
- Approved inputs were the Brent contract `5d072757e8a2…`, evidence `ca0bf71fcc6a…`, replay `0881f45394d3…`, matched-date dashboard inputs `03d2bf52e1f2…` and frozen facts `19a2f818644a…`. The clock metadata CSV `a7d3acb2dcd4…` contains release dates only. The [ownership extract](ownership_extract.md) quotes review statuses from the completed worksheet (`38848bed4bbb…`) for nine relevant historical decisions. No new approval or ledger entry was inferred.
- Keep the allocation, existing hedge and index mix. Keep the rupee-led monitoring and review at the next meeting if either existing alert fires. The Nifty 500 estimate was **+0.5 percentage points** (95% interval −18.5 to +22.1). The Nifty 50 estimate was **+10.6 points** (−10.5 to +33.3). Both moves occurred on 16 days in 14 episodes. Rupee weakening alone occurred on 104 days in 72 episodes. The cutoff was 27 November 2026. Coverage and precision fell short of the contract, so the Brent finding stays exploratory. The 2024–26 data had already been seen.
- `CRN_UNSEAL` stayed unset. Frozen protocol `cf98fe5c941e…`, seal `ced30de0b4c2…`, fact lock `fa51a208b356…`, sealed outputs and historical ledgers were preserved. The branch's pre-existing decision code hash `b873430885ab…` differs from the sealed `d230540716c2…`. No guarded decision command was run.

## Pass 5 baseline outputs

The archive listed below was retained under `submission/committee/pass5-baseline/` before the public release. See the final output hashes at the end of this handoff.

| Output | SHA-256 |
|---|---|
| `submission/committee/crude_rupee_nifty_committee_20261206.zip` | `677e72c0d29a09f2473edef938228ca5f6ff89252cef0931dd90260144623e94` |
| `submission/committee/brief.pdf` | `76755d163a629d6d210f3a25eeb3ddf7c09b2dff4f7959c9323fef78f141a542` |
| `submission/committee/deck.pdf` | `9a3f5fefe771e70356603acb7c1523febbd1fb0dc1a4ed665a15bd77f3093545` |
| `submission/committee/deck.pptx` | `fa05824e157e37e9744bbbe6406a2f5a0f67cd65d94633754f981d8b93915c48` |
| `dashboard/dist/index.html` | `8fa2cc8042e18f72872dff53f62b0ba7c7ec0a5a18600c5ab498481d13ad0deb` |
| Baseline `submission/crude_rupee_nifty_20261206.zip` | `42df47254d7dcd91375f978954b4ec213580dca0e0f2fc89196807bcd6211523` |

`START_HERE.html` opens the dashboard, replay, verification guide and publisher build instructions. The public build under `public-companion/` uses aggregate summaries and the illustrative simulation. The private replay uses the existing recorded alert. Slide 4 illustrates publication timing with the separate, previously selected dual-move episode. Both presentations retain their approved inputs.

## Archive and offline walkthrough

- `python -m crn.cli package`, then extract into a new Windows folder under `build/qa/pass5/`. Archive CRC, all 584 payload hashes, 122 internal links on reader pages and all 15 linked dashboard anchors passed. Brief and both deck formats matched the standalone copies byte for byte. Receipts and screenshots are in `build/qa/pass5/`, with the final path in `extracted-path.txt`.
- Chromium in offline mode with all non-local requests blocked. From Start here, opened both widths, followed all four primary links, checked the Brent source card, selected an action, revealed the replay and reset. All 15 linked dashboard exhibits opened at 1440 and 390 px. Zero network attempts and console errors. The local public build passed the desktop and phone simulation and navigation checks.

## Compiled-input reproduction

- `python -I reproduce_headline.py` passed from the clean extraction. It checked 16 compiled files, the frozen facts, the headline arithmetic and the primary chart references. It also reproduced the supporting daily rupee correlations and sensitivity.
- `uv sync --frozen --offline` installed 197 locked packages using Python 3.12.10 from the local cache. `uv run --frozen --offline python -I docs/analysis_contracts/recompute_brent_increment_v1.py` matched the thresholds, both index estimates and the cell counts. `uv run --frozen --offline python -m crn.analysis.brent_increment build/reproduced_brent` matched the complete approved record `ca0bf71fcc6a12703ebfc4f2b5fcb702a1c2ac821b0518f25e445ff2ed861ef3`, including both intervals, episode counts and chart rows.

## Publisher-source rebuild and rights

- In `build/qa/pass5/publisher-rebuild/`, ran `crn data manifest`, `crn data`, `crn align` and `python -m crn.analysis.brent_increment build/reproduced_brent` using copies of the exact locally staged publisher snapshots. All 72 manifest rows verified. Ingestion parsed 11 series with zero rejected rows. Alignment produced 2,524 study rows at the approved cutoff and 19 output files. The daily CSV and complete Brent evidence matched byte for byte. Publisher downloads were not repeated and the guarded legacy tests were skipped.
- The [source terms](../LICENSING.md) and [publisher retrieval guide](HUMAN_DOWNLOADS.md) cover EIA Brent, NSE Indices, RBI, FBIL, Cboe, Board H.10, FRED and ALFRED. Raw payloads in the archive are limited to attributed Board H.10 snapshots. The private bundle retains the compiled evaluator inputs. The seven public files contain the rounded summaries and no publisher observations or episode paths. Fourteen compiled market-table schemas were checked for VIX fields. None carried them.

## Other checks and corrections

| Check | Result |
|---|---|
| Dashboard build, TypeScript and lint | Passed. 29 inputs, 3,078 facts, self-contained file under budget. Vitest 50 passed. |
| Dashboard `offline.py`, `views.py`, `domtext.py`, `a11y.py`, `crn verify parity` | Passed. Chromium and Edge cold loads, zero serious or critical accessibility violations, number and currency labels clean, 21/21 parity cases. |
| `crn docs render`, `crn docs committee-brief`, `python slides/build_committee_deck.py` | Numbers clean. One A4 page and 11 slide pages with no overflow. PowerPoint COM export. Visually checked the brief and all slide thumbnails. |
| `pytest`, Ruff and `crn verify ledgers` | 316 passed, 7 guarded skips, 1 expected failure. Targeted Ruff and ledger checks clean. |

Initial checks caught a wrapped brief date and an overflowing slide label. Both were fixed and rerendered. The first scratch publisher alignment needed the event-anchor CSV, which was restored from the working tree and already ships in the ZIP. The sandbox initially blocked local browser child processes and uv cache writes. The approved local executions completed the checks. No estimate discrepancy appeared. Streamlit, real-device mobile, presenter rehearsal and the guarded legacy release suite were outside these checks.

## Public release

[Barrel to Bourse](https://aakash-kr-7.github.io/barrel-to-bourse/) is the entry point. It brings the decision, fixed exhibits for the five research questions, on-page brief and slide previews, PDF and PowerPoint downloads, and the Committee playground into one page. The evaluator ZIP links back from its start page. The playground gives the steps to open the private recorded replay from that archive.

Public downloads and chart payloads contain aggregate study results. The published slide on timing and its PowerPoint notes use the two aggregate entry scenarios. The private recorded replay, compiled series, rolling observation windows and ownership worksheet remain in local or evaluator material under the existing terms.

| Final artifact | SHA-256 |
|---|---|
| `public-companion/brief.pdf` | `166ec7532c75374b9ba829ee5d33dbe7acae21d199df4c421f4b73daf7a0466b` |
| `public-companion/deck.pdf` | `fbfb98377766bc53e4d7cb172ffd7f0ce36089d6fafe4f9e4cce7d7167a60a16` |
| `public-companion/deck.pptx` | `1515b13d253d3b83b7d0b9943957f811137ac93f07a0c37f224cc3a43e7e7686` |
| `submission/committee/crude_rupee_nifty_committee_20261206.zip` | `7109903157ac320d331708c18a5c00e137314a38478dbcdcd7e3a52feda9e0b2` |

`dashboard/scripts/export_public_evidence.py` produces the fixed aggregate payload. `crn docs committee-brief` verified the expanded one-page A4 brief. `slides/build_committee_deck.py` exported 11 slides with zero overflow and zero number errors. `dashboard/scripts/render_public_previews.py` produces the image previews from those PDFs. The rebuilt ZIP checks cover 603 payload hashes, 136 reader links, and byte parity of the standalone downloads. `python -I reproduce_headline.py` passed from its clean extraction. Public QA, design inspection and publication receipts are under `build/qa/public-release/`.

The presentation layout follows the established “Type and nothing else” direction (seed `341043628`). The two Nifty estimates carry the first screen. The detailed view keeps the filters beside their exhibits, and the materials section uses the actual brief and slides as previews. The page uses those exhibits without illustrative stock footage.

## Next pass

Presenter rehearsal remains a separate check. Any new Brent test needs fresh observations after the cutoff and the contract's coverage and precision gates.
