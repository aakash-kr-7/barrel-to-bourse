# Provenance map: who decided, who reviewed, what checks it

This map separates four kinds of provenance for the decisions behind the dataset and the committee answer:

- **Recorded author** is the author named in the [decision ledger](../build_control/decision_ledger.md) entry. AI tools are named where the ledger names them.
- **Owner decision** means the ledger records the entry as decided by the project owner, Aakash.
- **Owner review** is the owner's later status for that entry. The owner chose one of four statuses: *I decided*, *I approved after review*, *Tool decided, I checked* and *Tool decided*. The review does not replace the recorded author; both are shown.
- **Machine check** is a script or test result, named with the file it checked.

The owner reviewed all 152 ledger decisions, D-001 to D-152. The counts are: I decided 27; I approved after review 75; Tool decided, I checked 36; Tool decided 14. The ledger is append-only. Superseded decisions remain as history and link to their replacement.

## Governing decisions

| Decision | What it governs | Recorded author | Owner decision | Owner review | Machine check | Evidence status |
|---|---|---|---|---|---|---|
| D-008, superseded by D-028 | USD/INR comes from the RBI reference rate to 9 July 2018 and FBIL from 10 July 2018. The Board H.10 rate is used for validation only. | D-008: R-004, recorded by Claude Opus 5.5. D-028: GPT Astra. | No | D-008: I approved after review. D-028: I approved after review. | `dataset_daily.csv` `usdinr_administrator` shows RBI 2015-01-02 to 2018-07-09 (837 rows) and FBIL 2018-07-10 to 2026-11-27 (1,982 rows). | Active as D-028 (S1). |
| D-050 | The RBI-to-FBIL splice passed its continuity checks, so the stitched series is used. | Claude Opus 5.5 | No | I approved after review | [Validation report](../data/interim/validation_report.md) §6 and facts `data.fx_splice.*`, recorded when the decision was made | Active (S2: one overlap date). |
| D-027 | Data comes from the original publishers. Rights are enforced series by series. Restricted raw files and VIX stay local. | Aakash | Yes | I decided | The v2 evaluator ZIP has no NSE, RBI, FBIL, FRED, raw EIA workbook or `local/` members. Exclusions are set in `config/package.yaml`; see [Licensing](../LICENSING.md). | Active (S1). |
| D-060 | The shock test was set before the holdout. Primary trigger: Brent-in-rupees at or above the development 95th percentile. Outcome: Nifty open(t+1) to close(t+5). Loss: −2.0% or worse. | Claude Opus 5.5 | No | I approved after review | The SHA-256 of [`methodology_frozen.md`](methodology_frozen.md) equals the value in `holdout_seal.json`: `cf98fe5c…f304a2`. | Active (S2), frozen. |
| D-103 | Frozen tests on the 2024-01-01 to 2026-11-27 holdout, run once. Shock test NO-ACTION, risk difference −3.1 pp (−18.0 to +13.8). Stress-switched hedge not supported. Downside model has no incremental skill. | Claude Opus 5.5, reporting frozen rules with no choice made | No | I approved after review | Report checks recorded 133 checks with 0 failed. This verification did not re-run them. The 20 holdout result files match the released package byte for byte. | Active. S1 as protocol outcomes. S2 as evidence about markets. |
| D-112 | Headline approved: the Nifty 500 TRI moved −1.14% per 1% weaker rupee on the same date (95% CI −1.44% to −0.84%, n = 2,524, 2016-04-01 to 2026-11-27). The action is to monitor, with no mechanical hedge or rebalance. Facts are frozen. | Aakash, recorded at his instruction | Yes | I decided | `python -I reproduce_headline.py` from a clean extraction of the v2 ZIP reproduces −1.14% (−1.44% to −0.84%; n = 2,524). The fact registry hash matches its lock. | Active. The branch rule is S1; the wording is S3, the owner's judgement. |
| D-144 | Eleven event records were spot-checked against their cited primary pages and accepted with no re-freeze. Three carry wording nuances; none of those three is in the display set. | Aakash | Yes | I decided | Not re-run. An AI assistant opened the cited pages on 2026-12-05. The EV032 page blocks automated access, so the owner checks it in his own browser. | Active (S2: one row unread). |
| D-151 | A final release verification was authorised under the existing H2 holdout sign-off. The authorisation covers only the frozen replication and the isolated rebuild. | Aakash, instruction recorded by Codex | Yes | I decided | `holdout_seal.json` is unchanged. It records one unseal event, on 2026-12-05. | Active for that verification only. It grants no permission for new holdout runs. |

## Committee period comparison

The current dashboard and brief open with a period comparison. The same-date USD/INR–Nifty 500 correlation was −0.46 in 2026 through 27 November (213 sessions) and −0.27 in 2024–25 (472 sessions). See [committee evidence](committee_evidence.md). `reproduce_headline.py` reproduces both values from the compiled data. This comparison uses holdout-period data after the frozen tests were run, so it is exploratory. No ledger entry yet records an owner decision to lead with it in place of D-112. The frozen D-112 number remains the approved confirmatory headline.

## Data trace

Each aligned row carries `src_*` pointers to a raw file and row. [`data/raw/manifest.csv`](../data/raw/manifest.csv) gives the publisher URL, retrieval time and SHA-256 of each raw file. Each registered fact names its method decision and its result file under `build/results/`. The [data dictionary](data_dictionary.md) and [sources and cleaning notes](data_sources.md) describe every field.
