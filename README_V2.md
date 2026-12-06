# Investment Committee Workbench

The `v2-interactive` branch adds a Streamlit workbench and a live AI Analyst to the
crude, rupee, and Nifty study. `main` remains the offline submission baseline.

## Run locally

From a `v2-interactive` checkout with `uv` installed:

```shell
uv sync
uv run streamlit run app.py
```

The workbench reads the licensed aligned panel locally from
`data/final/dataset_daily.parquet` or `data/final/dataset_daily.csv`. Use the private
compiled dataset or rebuild it using the existing pipeline. The Data & provenance tab
explains public refresh and how to supply manually downloaded NSE files.

## Ask the AI Analyst

Open **AI Analyst** and try a starter. The Guided Question Runner works offline and
covers correlations, rolling windows, lead–lag, sensitivities, sample size, monitoring,
and hedge comparisons. The sidebar filters supply defaults for a question. Explicit
dates, series and frequencies in the question take priority.

For free-form chat, copy `.env.example` to the ignored `.env` file in the project root.
Choose a provider in the Analyst sidebar. **Auto** prefers OpenAI-compatible credentials
when both providers are configured.

| Provider | Environment variables |
|---|---|
| OpenAI | `OPENAI_API_KEY` and optionally `OPENAI_MODEL` |
| DeepSeek or another OpenAI-compatible endpoint | `OPENAI_API_KEY`, `OPENAI_BASE_URL` (for DeepSeek, `https://api.deepseek.com`), and `OPENAI_MODEL` for the endpoint's tool-capable model |
| Gemini | `GEMINI_API_KEY` or `GOOGLE_API_KEY`, and optionally `GEMINI_MODEL` |

Process environment values take precedence over `.env`. Live mode sends the question,
recent conversation, active filter defaults and compact evidence to the selected provider.
Guided mode keeps all computation local.

## Audit a reply

The selected provider can request up to six rounds of registered Python analysis tools.
The app validates arguments, runs the same functions used by the workbench, and returns
bounded JSON evidence to the model. Numeric claims in model drafts must reference that
evidence. The charts use the full tool results kept locally. Expand **Audit trace:
functions & parameters executed** to see the named functions, arguments, observed dates,
sample sizes and evidence returned.

USD/INR ↑ means the rupee weakens. The study omits FPI flows, derivatives positioning,
and intraday volume or ticks. The roughly 10 annual observations and roughly 40 post-2023
monthly periods limit precision, especially in smaller or incomplete samples.

## Verification

`uv run pytest` — 289 passed, 10 skipped, 1 xfailed.

`uv run ruff check src tests app.py` and `uv run mypy src` pass. Provider protocol tests
use mocked service responses. The no-key smoke check runs against the real compiled panel.
