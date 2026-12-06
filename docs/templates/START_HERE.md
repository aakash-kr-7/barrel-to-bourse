{%- set RD5 = "brent.rd.h5.n500.dual_vs_fx_only" -%}
{%- set RD50 = "brent.rd.h5.n50.dual_vs_fx_only" -%}
# Keep the allocation and monitor the rupee

*Links to the dashboard, brief, deck and dataset work in the private evaluator ZIP. The public repository omits publisher-derived files.*

When the rupee was already weaker, a jump in Brent crude showed no clear increase in
five-session loss risk for either Nifty index. Through {{ f("data.analytical_cutoff.daily.core") }},
the Nifty 500 estimate was **{{ f(RD5) }}** (95% interval {{ ci(RD5, "") }}).
The Nifty 50 estimate was **{{ f(RD50) }}** (95% interval {{ ci(RD50, "") }}).
The study had only {{ nobs(RD5) }} episodes with both moves, so a large increase is still possible.
Keep the existing alerts, hedge and index mix.

Review equity exposure at the next meeting if the rupee weakens by at least
{{ f("protocol.stress_fx20.daily.usdinr.q90") }}% over twenty trading sessions or Brent priced
in rupees rises by at least {{ f("protocol.threshold.daily.brent_inr.q95") }}% on any of the last
five sessions. The risk team checks each alert when its inputs are available.

## Start here

- [Open dashboard](dashboard/dist/index.html) for the finding, then choose [Detailed analysis](dashboard/dist/index.html#analysis) for the charts, filters and source cards.
- [Run simulation](dashboard/dist/index.html#replay) to open the Committee playground’s recorded replay. Extract all ZIP files and open this Start here page in a browser first. The replay works offline.
- [Verify the finding](docs/verify_committee_finding.md) for a quick offline check and the full exhibit reproduction.
- [Rebuild from publisher sources](docs/HUMAN_DOWNLOADS.md#rebuild-from-publisher-sources) for official retrieval routes and the data build commands.

[Open the public Barrel to Bourse site](https://aakash-kr-7.github.io/barrel-to-bourse/) for the online dashboard, detailed analysis, Committee playground and downloadable brief and deck. This link needs an internet connection.

[One-page brief](brief/out/committee_brief.pdf) · [Presentation PDF](slides/out/committee/deck.pdf) ·
[Editable PowerPoint](slides/out/committee/deck.pptx) · [Speaker notes](docs/rendered/committee_speaker_notes.md)

## Assignment checklist

[Assignment coverage and scoring audit](docs/assignment_coverage.md) maps each question, dashboard requirement and submission item to its exhibit or file.

[Compiled dataset](data/final/crude_rupee_nifty_dataset.xlsx) · [Data dictionary](docs/data_dictionary.md) ·
[AI verification note](docs/rendered/ai_usage_note.md) · [Decision ownership extract](docs/ownership_extract.md) ·
[Source rights](LICENSING.md)
