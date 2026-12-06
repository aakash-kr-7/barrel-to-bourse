# Crude, the rupee and Indian equities

[Open Barrel to Bourse](https://aakash-kr-7.github.io/barrel-to-bourse/) for the public summary, detailed analysis, committee exercise and downloads.

## Read it here

- [One-page committee brief](public-companion/brief.pdf)
- [Presentation](public-companion/deck.pdf) ([PowerPoint](public-companion/deck.pptx)) and [speaker script source](slides/committee_notes.md)
- [Methodology](docs/methodology.md) and [data dictionary](data/final/data_dictionary.csv)
- [AI usage note source](docs/ai_usage_note.md)
- [Optional live workbench](README_V2.md)

## In the private evaluator ZIP

Publisher terms restrict the underlying data, so the offline dashboard with full filters,
the compiled dataset and the rendered documents are not in this public repository.
In the extracted ZIP, open Start here. To check the headline, run
`python -I reproduce_headline.py`: it checks the hashes and headline arithmetic. The
[locked reproduction](docs/verify_committee_finding.md) regenerates the intervals and chart data.

The ZIP starts at the compiled dataset. It supports reproducing the headline and
rebuilding the offline dashboard from its included inputs. Recompiling the dataset
from publishers requires the exact EIA, NSE Indices, RBI, FBIL and Cboe VIX snapshots
listed in the raw manifest. The guarded decision tests also require the tagged source
checkout and the owner's opt-in. [Licensing](LICENSING.md)

I built this to answer one question for an investment committee: when crude oil or
the rupee moves sharply, should we hedge or rebalance our Indian equity exposure?

Keep the allocation and monitor the rupee. When the rupee was already weaker, Brent's
jump showed no clear increase in five-session loss risk for either Nifty index. The
Nifty 500 estimate was +0.5 percentage points, with a 95% interval of −18.5 to +22.1.
Only 14 episodes had both moves, so a substantial increase is still possible.

## How I approached it

1. **Compile the data from the original publishers.** Brent spot from EIA, the USD/INR
   reference rate from RBI and then FBIL, Nifty 50 and Nifty 500 price and total-return
   indices from NSE Indices, plus the Federal Reserve's dollar index and Cboe VIX as
   controls. Every raw file is hashed in a manifest, and every cleaned value keeps its
   source file and row.
2. **Align before computing returns.** Only dates on which every core series trades are
   kept (an inner join, never a forward fill), and returns are log returns times one
   hundred computed after alignment. Every dropped date has a recorded reason.
3. **Describe, then decide.** The descriptive layer covers correlations at four
   frequencies, rolling and regime-dependent relationships, lead-lag with time-zone
   checks, broad market against large caps, and a two-factor model that separates
   crude in dollars from the rupee. The decision layer has exactly three tests (a crude
   shock study, a stress-conditioned hedge and a next-week loss model), designed on data
   to the end of 2023 and frozen before the later data were read.
4. **One registry for every number.** Each reported number is a registered fact with
   its method, sample size and interval. The documents, the brief and the dashboard
   render numbers from that registry, and a build check fails on any number that is not
   backed by a fact.
5. **Communicate for a committee.** A one-page brief, an offline dashboard, a short
   deck, a conditional playbook and a list of when not to trust the result.

### Key decisions

- **Separate Brent and the rupee.** Brent priced in rupees adds the crude and rupee
  returns with equal weight. The model estimates each exposure separately.
- **Three clocks.** FBIL fixes near midday IST, NSE closes at 15:30 IST and Brent is
  assessed at the London close. A calendar date pairs different market times. The
  stronger Brent relationships in the timing scan occur where equities move first.
  The next-session evidence is too weak for a trade.
- **Pre-registration.** Thresholds, tests and the headline rule were frozen and hashed
  before the holdout was read, and the code refuses to read it otherwise.
- **Associations, never causes.** Every finding is described as an association, and
  market events are described as coinciding with moves.
- **A domestic committee.** The tested hedge is Nifty futures for an INR portfolio; the
  foreign-investor case is discussed but not tested.

## Architecture

```mermaid
flowchart LR
  raw["Raw publisher files<br/>(hashed manifest)"] --> ingest["Ingest and validate"]
  ingest --> align["Align on common dates<br/>calendar audit, returns"]
  align --> dataset["Dataset workbook<br/>and data dictionary"]
  align --> analysis["Descriptive analysis<br/>Q1 to Q5, regimes"]
  align --> decision["Decision tests<br/>sealed holdout"]
  analysis --> facts["Fact registry<br/>(frozen, hashed)"]
  decision --> facts
  events["AI event proposals"] --> verify["Primary-source<br/>verification"] --> facts
  facts --> docs["Documents, brief<br/>commentary, playbook"]
  facts --> dash["Offline dashboard"]
  docs --> check{"Number check"}
  dash --> check
```

## Repository map

| Path | Contents |
|---|---|
| `START_HERE.md` | The evaluator tour and the headline. |
| `brief/` | One-page committee brief (template and rendered HTML). |
| `dashboard/` | The offline single-file dashboard (TypeScript, ECharts). |
| `slides/` | Slide specification and speaker script. |
| `docs/` | Methodology, inputs, fact templates and event evidence. `uv run crn docs render` fills and checks the templates. The ZIP includes the main evaluator reading copies. |
| `config/` | `study.yaml` (every study parameter), the number-check whitelist, the package manifest. |
| `src/crn/` | The pipeline: `ingest`, `align`, `stats`, `analysis`, `decision`, `ai`, `export`, `report`, `verify`. |
| `data/` | Raw downloads with manifest, cleaned tables, the compiled dataset. |
| `build/` | Fact registry, result tables, figures, dashboard data. |
| `build_control/` | The holdout seal. The decision and research records and the AI error log ship only in the evaluator ZIP. |
| `tests/` | Unit, integration and dashboard parity tests. |

## Commands

The source build uses Python 3.12 via uv and Node.js 22 or later for the dashboard.
Run these commands from the tagged repository root in PowerShell after staging the
original inputs. [uv](https://docs.astral.sh/uv/) · [Rebuild prerequisites](START_HERE.md#rebuild-from-the-publishers)

The evaluator ZIP can verify the headline from compiled data and rebuild the dashboard.
It cannot rebuild the aligned dataset: `crn align` requires the withheld local VIX
history and licensed publisher snapshots. Compiled rows retain `src_*` provenance
fields, and the raw-file manifest ships the corresponding source hashes.

```powershell
uv sync
uv run crn --help
uv run crn all
```

| Command | What it does |
|---|---|
| `uv run crn data fetch-public` / `manifest` | Fetch public sources; rebuild and check the raw-file manifest. |
| `uv run crn align` | Build the aligned dataset, calendar audit and workbook from staged source inputs, including the local VIX file. |
| `uv run crn analysis` | Run the descriptive analyses. |
| `uv run crn decision` | Run the decision tests (development; holdout once unsealed). |
| `uv run crn facts merge` / `freeze` | Merge and freeze the fact registry. |
| `uv run crn dashboard export` / `build` | Export the dashboard data and build the single file. |
| `uv run crn docs deck` / `brief` | Build the committee deck (PPTX and PDF) and the one-page brief PDF. |
| `uv run crn docs` | Render every document, the brief and the figures, then number-check them. |
| `uv run crn verify-shipped` | The ZIP-only compiled-data, return identity and headline checks. Equivalent to `python reproduce_headline.py`. |
| `uv run crn verify all` | Release gates: ledgers, number check (documents, dashboard text, brief and deck PDFs), return identity, dashboard parity and QA, code hash against the holdout seal, replication, fact re-derivation, banned claims, raw-file hashes, one facts hash everywhere, package privacy and the single holdout unseal. Replication needs the holdout opt-in described in `docs/p07_runbook.md`. |
| `uv run crn package` | Build the private evaluator package. |

## Tests

The local run on 7 December 2026, with the compiled data present, reported **316 passed,
7 skipped, and 1 expected failure**. The skipped tests require the holdout opt-in; the expected failure covers
a floating-point boundary in the frozen regression lag rule.

`uv run pytest` runs the unit and integration suites: the statistics engine
against reference implementations, the data parsers and calendar audit, look-ahead and
leakage guards, the holdout seal, the fact registry and number check, the commentary
gates, a replication of the decision outputs, and parity between the dashboard's
in-browser engine and the Python results. The dashboard has its own type checks and
unit tests (`npm test --prefix dashboard`).

## Appendix: build log

### Decision and research records

Every material choice in this project is recorded in `build_control/`: the decision
ledger gives each decision's reasoning, alternatives, evidence and strength; the
research ledger grades every external source; and the AI error log records each AI
mistake that a check caught, who caught it and what it would have cost. These records
ship in the evaluator package, so a reviewer can trace any number or design choice back
to why it was made.

## How AI was used

Claude and ChatGPT wrote most of the code and first drafts and helped with source research and verification. I set the question and rules, made the gate decisions and reviewed outputs; no AI wrote a reported number. The
[AI usage note](docs/ai_usage_note.md) sets out each tool's role, how each
output was checked and the errors the checks caught.

## Data licensing

Publisher terms differ by series. The public repository holds code, metadata, the
Federal Reserve download and synthetic fixtures. The private evaluator package contains
the compiled dataset and built dashboard. Original restricted files stay with their
licensed holder. [Licensing details](LICENSING.md)
