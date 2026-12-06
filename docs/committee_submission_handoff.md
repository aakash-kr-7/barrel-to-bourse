# Committee submission handoff: evidence inventory and provenance

Working record for the next step, 2026-12-06 IST, branch `v2-interactive` at `3fdda50`. It is not evaluator material. `docs/**` is packaged, so exclude this file before the next ZIP is built (see Next steps). No new market outcome was calculated. Nothing was committed, pushed or shared.

## Inputs

| Input | Path | SHA-256 or state |
|---|---|---|
| Assignment (original) | `C:/Users/aakash09/Downloads/Assignment.docx` | `b37177a6…f25f`. `C:/Users/aakash09/Desktop/crude-rupee-nifty-dashboard/reference/Assignment.docx` is identical. |
| Original checkout (read-only) | `C:/Users/aakash09/Desktop/crude-rupee-nifty-dashboard` | `main` at `b153bac`, with an uncommitted `.gitignore` edit (two ignore lines). Not touched. |
| Original latest ZIP (P23 release) | `…/crude-rupee-nifty-dashboard/submission/crude_rupee_nifty_20261206.zip` | `f83adcf4…f240` |
| v2 current ZIP | [`submission/crude_rupee_nifty_20261206.zip`](../submission/crude_rupee_nifty_20261206.zip) | `42df4725…211523`. Unchanged. |
| Rules | Original `AGENTS.md`; [`V2_INVARIANTS.md`](../V2_INVARIANTS.md); [`LICENSING.md`](../LICENSING.md) | Read. On v2, `V2_INVARIANTS.md` replaces `AGENTS.md`. |
| Frozen protocol | [`methodology_frozen.md`](methodology_frozen.md), [`holdout_seal.json`](../build_control/holdout_seal.json), tag `protocol-frozen` | Hash matches the seal. Status `sealed_frozen`. |
| Previous handoffs | [`evaluator_dashboard_handoff.md`](evaluator_dashboard_handoff.md); `C:/Users/aakash09/Desktop/crude-rupee-nifty-dashboard/build_control/HANDOFF.md` (P24) | Read. |
| Owner review | Original `OWNERSHIP.md` | `38848bed…9b98`, 22,268 bytes |

## Outputs

| Output | Path | Notes |
|---|---|---|
| Evidence inventory (private) | [`reference/v2_provenance/evidence_inventory.md`](../reference/v2_provenance/evidence_inventory.md), [`.csv`](../reference/v2_provenance/evidence_inventory.csv) | 993 paths, each with four hashes and a class. The markdown also covers the workbook tab audit and the six scoring categories. |
| Ownership crosswalk (private) | [`reference/v2_provenance/ownership_crosswalk.csv`](../reference/v2_provenance/ownership_crosswalk.csv) | D-001 to D-152: ledger author and status against the owner review |
| OWNERSHIP.md, verbatim | [`reference/v2_provenance/OWNERSHIP.md`](../reference/v2_provenance/OWNERSHIP.md) | Same hash as the original. Original path: `C:/Users/aakash09/Desktop/crude-rupee-nifty-dashboard/OWNERSHIP.md`. |
| Import receipt | [`reference/v2_provenance/imports.tsv`](../reference/v2_provenance/imports.tsv), [`pre_import_hashes.json`](../reference/v2_provenance/pre_import_hashes.json) | Lists the 39 imports and the hashes taken before any import |
| Generator | [`reference/v2_provenance/build_inventory.py`](../reference/v2_provenance/build_inventory.py) | Standard library only; reads inputs and writes nowhere else |
| Provenance map (evaluator-facing draft) | [`docs/provenance_map.md`](provenance_map.md) | Separates recorded author, owner decision, owner review and machine check |

`reference/` is ignored by git and excluded by `config/package.yaml`. The imported `build/results/` files are ignored by git. As in the P23 release, they are packaged.

Output SHA-256 at close: `evidence_inventory.csv` `6af41e41…2f8a12`, `ownership_crosswalk.csv` `084df8a5…e079bb`, `evidence_inventory.md` `c8c25593…6a6212`, `provenance_map.md` `63060c81…13add5f6`, `build_inventory.py` `979c8f2d…722f28`, `imports.tsv` `de25338a…071b65`, `pre_import_hashes.json` `55c801f6…5fde6`. The generator re-hashes on every run, so rows for this pass's own files show the state at that run.

## One-way imports

1. **`OWNERSHIP.md` → `reference/v2_provenance/`.** It is the only record of the owner's per-decision review, and the provenance map depends on it. It stays private.
2. **38 frozen result tables → `build/results/{q1..q5,regimes,robustness,controls}/`, `events_*.json`, `hypotheses*`.** `build/facts/facts.json` cites them as sources, but v2 and its ZIP lacked them, so the frozen facts, including the D-112 headline, had no file trace. Each table is byte-identical to the original and the P23 ZIP. The tables hold aggregates; restricted `local/` rows were not imported.

Everything else is reused in place or excluded. The [inventory](../reference/v2_provenance/evidence_inventory.md) gives the reason for each path.

## Commands and receipts

| Command (from the v2 root unless noted) | Receipt |
|---|---|
| `.venv/Scripts/python.exe -I reference/v2_provenance/build_inventory.py` | Inventory: 993 paths: 530 identical, 38 imported, 151 newer and incompatible, 90 v2-native (including this record), 22 package-generated, 162 excluded. **No pre-existing v2 file changed.** Imports had no mismatches. Crosswalk: 152 rows. Title and author mismatches: D-054 only (worksheet defect, below). |
| Clean extraction of the v2 ZIP into an empty scratch folder, then `python -I reproduce_headline.py` (Python 3.14.8) | Exit 0. 2026: −0.46 (213 sessions); 2024–25: −0.27 (472 sessions). Full-study sensitivity −1.14% (95% CI −1.44% to −0.84%; n = 2,524). Identity residual 3.908e-14. Manifest PASS (16 files). Fact registry PASS (`19a2f818…7c7f`). |
| SHA-256 of `C:/Users/aakash09/Downloads/Assignment.docx` and the original's reference copy | Equal |
| Members of the v2 ZIP checked against restricted and private paths | None found |
| P23 ledgers compared with the current ledgers | Append-only. The P23 copies are byte prefixes; P24 added D-152, AIERR-105 and AIERR-106. |
| Link check of this file, the provenance map and the inventory | Recorded under Checks |

Verified unchanged on v2 (SHA-256): workbook `1a393a8f…5f47`; `dataset_daily.csv` `868b799e…694e`; `dataset_daily.parquet` `70dd8b60…b5a450`; `dataset_daily_native_nse.parquet` `e308993d…72a98`; `data/raw/manifest.csv` `94003cec…3241b`; notebooks `167522e4…aac8` and `d8252afe…240e4d`; decision, research and AI-error ledgers `77d52786…3842`, `c91a0376…812fa0`, `2c27097f…db4efa`; `facts.json` `19a2f818…7c7f`; `facts.lock.json` `fa51a208…d9dc`. The [inventory](../reference/v2_provenance/evidence_inventory.md) lists the full hashes.

## Decisions and evidence status

| Decision | Status | Owner review |
|---|---|---|
| D-008 → D-028, with D-050 (FX splice) | Active as D-028 (S1). The splice is satisfied (S2). The administrator switch holds in the data: RBI to 2018-07-09, FBIL from 2018-07-10. | Approved after review |
| D-027 (rights) | Active (S1). The v2 ZIP holds no restricted raw data. | I decided |
| D-060 (shock test) | Frozen (S2) | Approved after review |
| D-103 (frozen result) | NO-ACTION; hedge not supported; no downside skill. The 20 holdout result files are byte-identical to the release. | Approved after review |
| D-112 (headline approval) | Reproduced from the v2 ZIP | I decided |
| D-144 (event check) | Active (S2). EV032 is unread by automation; the owner checks it in a browser. | I decided |
| D-151 (verification permission) | Historical. It was scoped to that verification. This pass did not use it, did not set `CRN_UNSEAL` and did not change the seal. | I decided |

No ledger entry was added or edited. The 2024–26 data counts as seen for any new hypothesis.

## Checks

- **Passed:** the hash receipts, the import verification, the clean-ZIP headline run, the assignment copy check and the ZIP membership check.
- **Link check:** passed. Every relative link and backticked repo path in this file, `provenance_map.md` and the inventory resolves to an existing file.
- **Skipped:** `uv run pytest`, `ruff`, `mypy`, the dashboard tests and `crn verify numcheck`. This pass changed no code, data or rendered output.
- **Failed:** none.

## Findings for the next step (ranked)

1. **Headline governance.** v2 leads with the 2026 versus 2024–25 period comparison. The change is −0.18 (−0.35 to +0.02), and the interval includes zero. No ledger entry or owner approval covers replacing D-112 as the lead. The comparison uses holdout-period data after the frozen tests, so it is exploratory. The owner needs to decide and record this.
2. **AI usage note gap.** `docs/ai_usage_note.md` does not mention the v2 AI Analyst (live tool-calling to OpenAI, DeepSeek or Gemini) or the AI-assisted v2 build. This affects the Use of AI category (15).
3. **Stale v2 ZIP.** The current ZIP lacks the 38 fact-source tables imported here. Repackage before release, and exclude this handoff when doing so.
4. **Worksheet defect.** In the `OWNERSHIP.md` D-054 row, a `|` in the title split the cells, so the author cell is lost. The review reads "Tool decided". The copy is preserved verbatim; only the owner should correct the original.
5. **Owner-review release.** The provenance map shows owner review statuses for eight decisions plus totals. `OWNERSHIP.md` was never released before. Confirm with the owner before packaging the map.

## Next steps

- Get the owner's decision on finding 1 and record it as a new D-entry (D-153 onward), appended.
- Update the AI usage note (finding 2).
- Add `docs/committee_submission_handoff.md` to the `exclude` list in `config/package.yaml`, then rebuild the package. Re-run `python -I reproduce_headline.py` on the clean extraction and confirm the ZIP contains the 38 `build/results/` traces.
- For any new hypothesis: pre-register it before computing; label 2024–26 results exploratory; reuse `data/final/` and the locked `.venv`/`uv.lock`; never enable `CRN_UNSEAL`.
