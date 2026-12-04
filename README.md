# Crude, Rupee and Nifty Correlation Dashboard

An investment-research tool for a committee deciding whether to hedge or rebalance
Indian equity exposure when crude oil or the rupee moves sharply. It compiles about
ten years of public data on Brent crude, USD/INR, the Nifty 50 and the Nifty 500,
tests how their returns move together and how stable that relationship is, and
presents one decision-relevant finding in an offline dashboard.

> Status: the project skeleton, configuration and core verification helpers are in
> place. Data, analysis and the dashboard are being added; `START_HERE.md` will give
> the evaluator tour once they are complete.

## Principles

- **Returns, not levels.** Co-movement is measured on log returns (×100) computed
  after aligning every series on common trading dates, with no forward-fill.
- **Traceable data.** Every raw file is hashed (`data/raw/manifest.csv`) and every
  cleaned value carries its source file and row.
- **Every number from one registry.** Numbers in the brief, slides, commentary and
  dashboard are rendered from `build/facts/facts.json`; a build check fails on any
  number that is not backed by a registered fact.
- **Honest out-of-sample tests.** Decision experiments are designed on data to the
  end of 2023; later data is sealed in code until the protocol is frozen.
- **No causal claims from correlations.** Events are described as coincident with
  moves, not as their cause.

## Quick start (Windows PowerShell)

```powershell
uv sync
uv run crn --help
uv run pytest
```

Requires [uv](https://docs.astral.sh/uv/) (Python 3.12 is installed by uv). The
dashboard build additionally needs Node.js 20 or later.

## Layout

| Path | Contents |
|---|---|
| `config/` | `study.yaml` (every study parameter), numcheck whitelist, package manifest |
| `src/crn/` | pipeline package: ingest, align, stats, analysis, decision, ai, export, verify |
| `data/raw/` | raw downloads (immutable) plus manifest and download log |
| `data/interim/`, `data/final/` | cleaned per-series tables; compiled dataset and data dictionary |
| `build/` | facts registry, result tables, figures, dashboard data |
| `dashboard/` | single-file offline dashboard |
| `docs/` | methodology, data sources, limitations, AI usage and event log |
| `tests/` | unit, integration and golden tests |

## Data licensing

The Federal Reserve Board H.10 archive is distributed with attribution. Brent, VIX and the hand-downloaded Indian source files stay local. The manifest identifies the original files for reconstruction. [Data terms](LICENSING.md)
