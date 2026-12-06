# Investment Committee Workbench

## Zero-setup offline dashboard

Open `dashboard/dist/index.html` from the private distribution in a browser. The single
self-contained file opens with the Executive Dashboard and continues into Detailed
Analysis and Audit & Data. Use the jump links or scroll through the report. Date,
frequency, crude unit and index filters update the exploratory exhibits throughout
the report. The signed-off findings remain tied to their published samples.

The private distribution includes the ready-to-open HTML. A source checkout can build
the same deliverable with the private compiled bundle in `build/dashboard_data/` and
`npm ci && npm run build` from `dashboard/`. Both dashboards read
`build/dashboard_data/committee.json` for the committee headline and matched-date exhibit.
From the repository root, run `uv run python -m crn.analysis.committee` to reproduce it
from the compiled daily panel. See the [committee handoff](docs/committee_evidence.md)
for the results, assignment map and source trail.

## Optional Live Workbench & AI Analyst

From the repository root, with `uv` installed:

```shell
uv run streamlit run app.py
```

The default **Combined Dashboard & Detailed Analysis** view uses one sidebar for live
date, frequency, index and factor selection. The report runs from the committee answer
through rolling evidence, timing, hedge and decision tests, and data provenance. Expand
**Public refresh and manual NSE inspection** to check for public data updates or inspect
a manually downloaded NSE file. The **AI Analyst** tab supports local Guided questions
and tool-calling chat with a configured provider.

The workbench reads the licensed aligned panel from `data/final/dataset_daily.parquet`
or `data/final/dataset_daily.csv`. Use the private compiled dataset or rebuild it using
the existing pipeline.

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

`uv run pytest` local result with compiled data and Chromium available: 316 passed, 7 skipped, 1 xfailed.
`uv run ruff check src tests app.py` and `uv run mypy src` check lint and types.
Provider protocol tests use mocked service responses. The smoke check exercises Guided
mode against the local compiled panel.

From `dashboard/`, run `npm run validate:data`, `npm test`, `npm run typecheck`,
`npm run lint` and `npm run build` to verify the offline report.
