{%- set B = "q5.beta.daily.n500_tri.usdinr_two_factor" -%}
# Start here

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

**The question.** When crude oil or the rupee moves sharply, should an Indian equity
investment committee hedge or rebalance?

**The answer.** It is the rupee, not crude. For every 1% the rupee weakens, the Nifty 500
moved {{ f(B) }}% on the same trading date with Brent in dollars held fixed
({{ ci(B) }}; {{ nobs(B) }} trading days, {{ f("data.analytical_cutoff.daily.core") }}
cutoff). This is a descriptive association, not a causal estimate. Crude's association
changes sign with the type of shock.

**The action.** No action; monitor rupee-led stress. The three tests fixed before the
unseen 2024–26 data was read do not support a hedge or a rebalance.

## The sixty-second tour

Open these in order.

| Order | Open | What it is |
|---|---|---|
| First | `brief/brief.pdf` (or `brief/brief.html`) | One printed page: question, answer, evidence, recommendation, limits. |
| Second | `dashboard/dist/index.html` | The dashboard. One file, opens offline in any modern browser. |
| Third | the deck in `slides/` | The ten-minute committee talk; speaker script in `docs/rendered/speaker_notes.md`. |
| Fourth | `data/final/crude_rupee_nifty_dataset.xlsx` | The compiled dataset with its data dictionary and calendar audit. |
| Fifth | `docs/methodology.md` | Every method choice, with the decision that records it. |
| Sixth | `docs/rendered/ai_usage_note.md` | How AI was used and how each output was checked. |
| Seventh | `docs/event_log.csv` | Every AI-proposed market event and its verdict against a primary source. |
| Last | `src/crn/` | The pipeline code; `README.md` maps it. |

Supporting documents: the [headline](docs/rendered/headline.md), the
[playbook](docs/rendered/playbook.md), the [limitations](docs/rendered/limitations.md),
the [panel questions](docs/rendered/qa_bank.md) and the
[explain-every-number sheet](docs/rendered/explain_every_number.md).

## Time budget for a reviewer

- **Five minutes:** the brief and the dashboard's signed-off view.
- **Fifteen minutes:** add the deck and the playbook.
- **Forty-five minutes:** add the dataset workbook, the methodology and the AI usage note.
- **Longer:** the code, the tests and the decision and research records in
  `build_control/`.

## Rebuild in four commands

The licensed raw files are not redistributed. Place them as `docs/HUMAN_DOWNLOADS.md`
describes, then run, from the repository root in PowerShell:

```powershell
uv sync
npm ci --prefix dashboard
uv run crn all
uv run pytest
```

`crn all` runs every stage in order (data, alignment, analysis, decision tests, event
evidence, fact registry, dashboard, documents, verification, package) and stops at the
first failed check. The decision stage reads the sealed holdout only when the environment
variable `CRN_UNSEAL` carries the sign-off value recorded in `docs/p07_runbook.md`.

**Which checkout matches this package.** The full rebuild needs the repository checkout,
not only this package. Every number in the package comes from the fact registry with
facts sha256 {{ facts_sha }}; `build/facts/facts.lock.json` holds the full hash. That
registry was frozen at the release tag `v1.0-submission`, and the later commits on
`main` changed the dashboard layout and the documents, not the registry. Check out the
release tag, or a later commit whose `facts.lock.json` carries the same hash. The
holdout guard also needs the `protocol-frozen` tag and `build_control/holdout_seal.json`
from that checkout. Before `crn all`, run `uv run crn data manifest`: it fails if any raw
file you placed differs from the hash in `data/raw/manifest.csv`. Source publishers
revise history, so a fresh download may not match the hashes; the manifest names the
retrieval time of each file.

## Check this package without the licensed raw files

From the root of the extracted package, in PowerShell:

```powershell
uv sync --frozen
uv run crn verify numcheck brief.numbers.txt
uv run crn verify identity
Set-Location data/final
Get-Content manifest.sha256 | ForEach-Object { $h, $f = $_ -split '\s+'; if ((Get-FileHash $f -Algorithm SHA256).Hash.ToLower() -ne $h) { "changed: $f" } }
```

The first check confirms that every number in the brief traces to a registered fact.
The second recomputes the Brent-in-rupees identity on every row of the shipped daily
dataset. The third prints nothing when every shipped dataset file matches its recorded
hash. With the shipped `data/final` tables, a reviewer can also recompute any
descriptive statistic independently. These checks do not rerun the sealed decision
tests, which need the raw inputs and the tagged checkout.
