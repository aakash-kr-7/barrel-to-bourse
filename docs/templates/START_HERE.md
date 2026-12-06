{%- set CURRENT = "committee.corr.daily.fx_n500.current" -%}
{%- set PRIOR = "committee.corr.daily.fx_n500.earlier" -%}
# Start here

**Should sharp moves in Brent or the rupee change the Indian equity allocation?**

**Finding.** The Nifty 500 tended to fall when the rupee weakened. Same-date daily
correlation was **{{ f(CURRENT) }}** in 2026 through 27 November
({{ nobs(CURRENT) }} sessions) and **{{ f(PRIOR) }}** in 2024–2025
({{ nobs(PRIOR) }} sessions). USD/INR is rupees per US dollar and rises when the rupee weakens.

**Decision.** Keep the allocation. Monitor the rupee and review exposure at the next
meeting if an existing alert fires. [Monitoring rules](docs/rendered/playbook.md)

**Biggest limit.** The range for the change includes zero. A lasting shift is
uncertain. The three preset trading tests on 2024–26 data support monitoring.

[Open the offline dashboard](dashboard/dist/index.html) · [One-page brief](brief/out/brief.pdf) ·
[Presentation PDF](slides/out/deck.pdf) · [PowerPoint](slides/out/deck.pptx) ·
[Speaker notes](docs/rendered/speaker_notes.md) ·
[Public study and publisher links](https://aakash-kr-7.github.io/barrel-to-bourse/)

## Five assignment answers

| Question | Dashboard | Evidence and sources |
|---|---|---|
| Q1. How closely did returns move at different frequencies? | [Return correlations](dashboard/dist/index.html#heatmap) | [Results](docs/rendered/results_q1_q3.md#return-frequency) |
| Q2. How did the relationships change over time? | [Rolling evidence](dashboard/dist/index.html#rolling) | [Results](docs/rendered/results_q1_q3.md#rolling-stability) · [Volatility check](docs/committee_evidence.md#exploratory-check--do-brent-and-equities-get-volatile-together) |
| Q3. Which market moved first? | [Timing](dashboard/dist/index.html#leadlag) | [Results](docs/rendered/results_q1_q3.md#market-timing) · [Market clocks](docs/source_timing.md) |
| Q4. Did the two Nifty indices differ? | [Index comparison](dashboard/dist/index.html#spread) | [Results](docs/rendered/results_q4_q5_regimes.md#compare-indices) |
| Q5. Did pricing Brent in rupees help? | [Currency comparison](dashboard/dist/index.html#rupees) | [Results](docs/rendered/results_q4_q5_regimes.md#compare-oil-currencies) |

Use **Check source** beside each dashboard answer to see how it was measured and
which publishers supplied its data. The evidence pages and source cards open
offline. Publisher websites require a connection.

## Verify from the compiled data

Run `python reproduce_headline.py` from the extracted archive. The script uses only
Python's standard library. It checks the compiled files and reproduces both
headline correlations, their sample sizes and the full-study rupee sensitivity
and its confidence interval.

[Compiled workbook](data/final/crude_rupee_nifty_dataset.xlsx) ·
[Daily CSV](data/final/dataset_daily.csv) · [Data dictionary](docs/data_dictionary.md) ·
[Sources and cleaning notes](docs/data_sources.md) · [Validation report](data/interim/validation_report.md) ·
[AI usage and checks](docs/rendered/ai_usage_note.md)

To number-check the printed outputs after installing the locked Python dependencies:

```powershell
uv sync --frozen
uv run crn verify numcheck brief.pdf
uv run crn verify numcheck deck.pdf
```

To rebuild the offline dashboard from the included compiled bundle, use Node and npm
(see [dashboard requirements](dashboard/package.json)) and run
`npm ci --prefix dashboard`, then `npm run build --prefix dashboard`.
The dependency install needs network access or a populated cache.

## Rebuild from the publishers

The [publisher download guide](docs/HUMAN_DOWNLOADS.md) explains how to retrieve and
stage the withheld EIA, NSE Indices, RBI, FBIL and Cboe VIX originals under their
[applicable access and licence terms](LICENSING.md). Match the exact vintages and
SHA-256 hashes in the [raw-file manifest](data/raw/manifest.csv). Revised histories
may produce different results. Keep VIX and restricted originals local.

The full rebuild requires the tagged source checkout with `protocol-frozen`,
the staged originals, locked Python and Node dependencies and Chromium for
PDF and browser checks. Use the [holdout runbook](docs/p07_runbook.md) for the
owner's opt-in before running the guarded tests. Run
`uv run crn verify code-hash` before starting. The workbench includes statistics
code added after the seal; use a separate tagged checkout whose decision code
passes that check for the guarded rebuild. From that checkout:

```powershell
uv sync --frozen
uv run playwright install chromium
npm ci --prefix dashboard
uv run crn all
uv run python -m crn.analysis.committee
npm run build --prefix dashboard
```

The frozen registry is recorded in the [registry lock](build/facts/facts.lock.json).
The headline period comparison uses the separate [matched-date exhibit](docs/committee_evidence.md).
