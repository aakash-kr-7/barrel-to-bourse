{%- set B = "q5.beta.daily.n500_tri.usdinr_two_factor" -%}
# Start here

## Read these six files

| File | What it gives you |
|---|---|
| [Offline dashboard](dashboard/dist/index.html) | The decision and all five assignment answers. |
| [One-page brief](brief/out/brief.pdf) | The recommendation, evidence and limits in print. |
| [Presentation](slides/out/deck.pdf) | The committee talk. [PowerPoint](slides/out/deck.pptx) · [Speaker notes](docs/rendered/speaker_notes.md) |
| [Compiled workbook](data/final/crude_rupee_nifty_dataset.xlsx) | Returns, source references and the calendar audit. [Data dictionary](docs/data_dictionary.md) |
| [Methodology](docs/methodology.md) | How the returns, comparisons and decision tests were built. |
| [AI usage note](docs/rendered/ai_usage_note.md) | Which AI outputs were used, checked or rejected. |

For questions, use the [one-page Q&A sheet](slides/out/qa_cheat_sheet.pdf)
or the [full question bank](docs/rendered/qa_bank.md). For an individual number,
start at the [fact trace sheet](docs/rendered/explain_every_number.md) and follow
its source table and the [raw-file manifest](data/raw/manifest.csv). For the
optional live Streamlit workbench and AI Analyst, run `uv run streamlit run app.py`
and see the interactive workbench readme at the package root.

## Verify in one minute

1. Open the [offline dashboard](dashboard/dist/index.html).
2. Read the [one-page committee brief](brief/out/brief.pdf).
3. In the extracted ZIP, run `python reproduce_headline.py` to check the compiled files and reproduce the headline and interval. Python's standard library is sufficient.

The ZIP supports checking the report from compiled data and rebuilding the dashboard
from its included inputs. Recompiling the dataset from scratch requires the original
publisher snapshots, including the locally held VIX history. [Rebuild prerequisites](#rebuild-from-the-publishers)
The compiled rows retain their `src_*` provenance fields, and the raw-file manifest
ships the source hashes. `crn align` requires the withheld local VIX history and
licensed publisher snapshots; the ZIP alone cannot rebuild the aligned dataset.

## The committee decision

**No trade.** Keep the current allocation and review exposure at the next committee
meeting if the monitoring rule trips. [Thresholds and worked example](docs/rendered/playbook.md)

**Why.** For every 1% the rupee weakens, the Nifty 500 moved {{ f(B) }}% on the same
trading date with Brent in dollars held fixed ({{ ci(B, "likely range") }}, meaning the 95% confidence interval; {{ nobs(B) }} trading days
through {{ f("data.analytical_cutoff.daily.core") }}). This is a descriptive association.
We fixed three trading tests in advance. None passed on the 2024–26 data we had not looked at.

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

## Appendix: build log

### Rebuild from the publishers

The ZIP omits the original EIA, NSE Indices, RBI, FBIL and Cboe VIX snapshots.
Follow the [publisher download guide](docs/HUMAN_DOWNLOADS.md) and compare the
exact vintages with the [raw-file manifest](data/raw/manifest.csv). Publishers
can revise their history, so a new download can have a different hash.

The full source build uses the tagged repository, including the `protocol-frozen`
tag and its [seal record](build_control/holdout_seal.json). The fact registry was
frozen in the version tagged `v1.0-submission`. The current package and that tag
share facts sha256 {{ facts_sha }}. The [registry lock](build/facts/facts.lock.json)
records the full hash. With the matching source files staged and the owner opt-in
recorded in the [holdout runbook](docs/p07_runbook.md), run from the repository root:

```powershell
uv sync --frozen
npm ci --prefix dashboard
uv run crn all
uv run pytest
```

The compiled-data check at the top is the ZIP-only route. It independently recalculates
the daily regression and its confidence interval from aligned levels, checks the Brent
currency identity and verifies the compiled-data and frozen-registry hashes.
