{%- set E = "ai.events." -%}
{%- set root = evidence_root | default("") -%}
# How AI was used, and how its output was checked

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

This is Aakash's study. He chose the question, wrote the governance rules the
build followed (the ledger system, the invariants, the repository and licensing
rules), set the budget and the roster of tools, directed every build stage,
and made the owner decisions recorded at the human gates below. AI tools did
most of the drafting, coding and checking under those rules: they helped build
and check the pipeline, proposed dated market events and drafted the committee
commentary. AI never produced a reported number: every number a reader sees
comes from the fact registry, computed by tested code and checked by a build
gate [D-010, D-022, D-023].

Many of the day-to-day choices inside a stage (a parameter, a method detail, a
wording) were made by the AI tool running that stage, within Aakash's rules,
and recorded with the tool's name in the decision ledger. This note does not
relabel those as Aakash's own; the ledger names who made each one.

## Tools and roles

| Tool | Role |
|---|---|
| GPT Astra | Source verification: publisher terms and licences, the acquisition protocol, holiday calendars, regulatory dates. |
| Claude Opus 5.5 (`claude-opus-5-5`, Claude Code) | Scaffold and verification gates; dataset build; frozen protocol, statistical engine and decision code (standing in for planned GPT roles, disclosed in [D-074, D-102]); dashboard contract and compute engine; the one-time holdout run; the independent check of the analytics, dashboard and event verdicts; this writing layer and the commentary session; the post-release redesign of the dashboard layout, checked by the same automated dashboard gates [D-131]; the mock-panel fixes [D-133] and the story view, which walks through how the conclusion was reached using the same registered facts [D-134]. |
| GPT 6.2 Sol | Descriptive analytics and dashboard export; dashboard interface and QA; event proposal and source verification; the independent audit of the Claude-built dataset, protocol, engine and holdout run, with its own replication code. |
| Codex (the OpenAI GPT model named in the post-release pass log; the host did not expose the effort setting) | The post-release presentation update that gave each dashboard section its own view, with browser and number checks, run at Aakash's request [D-132]. Codex also edited the committee overview and detailed analysis, checked the displayed estimates against the fact registry and tested the offline navigation [D-135]. Codex rebuilt the overview around the registered evidence and checks, with a separate visual critique of desktop and mobile screenshots [D-136, D-137, D-138]. Codex also redesigned the one-page committee brief and checked the printed layout and numbers against the fact registry [D-146]. |
| LLMs inside the pipeline | Two offline sessions, saved as transcripts and replayed from caches: `events_propose_v1` (agent-session, GPT 6.2 Sol) and `commentary_v1` (agent-session, Claude Opus 5.5). No API key is configured; no model runs in the pipeline or the dashboard [D-105, D-116]. |
| Earlier AI research | Research documents written with AI before the build: graded E, used only as audited method input; their unverified figures are banned from every output [D-014, R-002, R-003, R-004]. |

Each build stage ran from a written brief with an exit gate, which Aakash
issued. The decisions each stage took (reasoning, evidence, strength,
and which tool or person made them) are in the decision ledger and the AI
mistakes it caught are in the AI error log; both ship in the evaluator package.
Aakash decided at four human gates: the downloads, the frozen protocol, the
headline wording and the release.

## Where AI added value

1. **Event intelligence.** GPT proposed dated events, with primary-source links,
   for windows around anomalies, large moves and correlation sign changes. Each
   claim was kept or rejected against a primary record; only verified events
   appear on the dashboard, as coincident with a move [D-105, D-106, D-107].
2. **Number-safe commentary.** An LLM drafted the committee takeaways without
   writing a single digit; numbers enter only as fact tokens, and code checks
   the draft; the edited final text must pass the same checks, and every edit is
   listed in the edit record [D-116].
3. **The downside model.** The forecasting option is a regularised logistic
   model of next-week loss risk, validated once on unseen data. It is
   statistical machine learning, not an LLM, and it showed no skill beyond
   recent volatility, which is reported as a finding [D-065, D-103].
4. **Cross-model maker-checker review.** No model is the final checker of its
   own work [D-109]. GPT re-implemented the dataset and decision tests and
   reran the frozen code on a clean checkout: every committed decision output
   matched byte for byte. Claude replicated GPT's analytics with its own
   scripts, audited the dashboard and re-checked a random sample of GPT's event
   verdicts at the primary sources; a second draw of ten further rows, plus the
   page it could not open earlier, was opened on 5 December 2026: every page that
   loaded confirmed the date and the event, three with small wording differences
   recorded in the ledger, and one page blocked automated access [D-144]. A GPT mock panel attacks this writing, and
   Claude checks the final dashboard, before release ([red-team report](redteam_report.md)).

## How outputs were checked

- **Number check.** Every rendered document, the brief and the dashboard text
  pass `crn verify numcheck`: an unregistered digit, or a fact shown with the
  wrong value, interval or n, fails the build [D-023, D-114].
- **Commentary gates.** The [prompt]({{ root }}ai/prompts/commentary_v1.md) gives
  the model a fact catalog, the gate outcomes and the playbook. Code then checks
  five things: no digit outside a token; every token names a catalog fact; the
  recommendation's action matches the gate outcome through a lookup table; no
  banned or causal phrase, and the owner's wording rules hold; the text renders
  and passes numcheck. A failure is retried with the error list at most twice,
  then the build fails. The [edit record]({{ root }}ai/commentary_edit_diff.md)
  shows every change from the checked draft to the final text, which passes the
  same gates.
- **Pre-registration.** Tests, gates and the headline rule were frozen and
  hashed before any decision experiment read data after 2023; the code refuses
  otherwise [D-014, D-024, D-072].
- **Replication.** Both reviewers reached the same headline branch from the
  pre-registered rule [D-110, D-111].
- **Primary sources.** Events, regulatory dates and costs rest on grade-A
  records; `crn verify ledgers` fails if a fact cites a weaker source.
- **Human gates.** Aakash approved the downloads, the frozen protocol and the
  headline wording (owner decisions in the ledger).
- **Owner review.** Aakash states that he has personally read and reviewed
  the brief, the slides and speaker script, the dashboard, the commentary and
  its edit record, the event log and this note before submission (owner
  statement, 5 December 2026). The ledger records his gate decisions; it does
  not hold a separate line-by-line review log, and this note does not claim one.
  The mechanical checks below are separate from his review and do not stand in
  for it.

## Measured results

- **Events.** Primary sources confirmed {{ f(E ~ "accepted") }} of
  {{ f(E ~ "proposed") }} proposed claims (precision {{ f(E ~ "precision") }});
  {{ f(E ~ "displayed") }} are shown on the dashboard. The proposals recovered
  {{ f(E ~ "anchors_recalled") }} of {{ f(E ~ "anchors_eligible") }} eligible seed
  events (recall {{ f(E ~ "anchor_recall") }}; the proposer had seen the seed
  list, so this is a coverage check) and found {{ f(E ~ "novel") }} more.
- **Supplied links.** {{ f(E ~ "urls_failed") }} of {{ f(E ~ "urls_cited") }}
  links failed at review time, a supplied-link failure rate of
  {{ f(E ~ "url_hallucination_rate") }} (fact `ai.events.url_hallucination_rate`).
  The re-check opened both and found genuine documents: access failures, not
  invented links. Three checks are kept apart: whether a link opened at review
  (URL access), whether the page supports the claim (source corroboration) and
  whether a link was made up (invention). No invented link was found; the frozen
  fact keeps its original ID, and its value counts access failures only.
- **Cross-check agreement.** The re-check agreed with every verdict it could
  resolve; it disagreed only on the link status of EV019 and EV028, and could
  not open EV032's publisher page, which was left for Aakash's own check.
- **Commentary.** Passed all five gates on {% if commentary_retries == 0 %}the first attempt, with no retry{% elif commentary_retries == 1 %}the second attempt, after one retry{% else %}the third attempt, after two retries{% endif %}.
- **Replication.** Every replicated figure matched within its tolerance.

The cross-check, commentary and replication counts are given in words because
the frozen registry holds no fact for them.

## Errors the checks caught

Generated from the AI error log (the six most instructive entries; the full log
ships in the package).

{% include "ai/error_catch_table.md" %}

## What AI was not allowed to do

- Compute or type a reported number outside tested code.
- Choose a threshold, trigger, model setting or headline after seeing the
  holdout [D-014, D-068].
- Publish text no check has verified: events need a primary source, commentary
  passes five gates, every document passes numcheck.
- Run when the dashboard opens: it is one offline file [D-009, D-010].

## Prompts, evidence and the number sheet

Prompts: [`docs/ai/prompts/`]({{ root }}ai/prompts/); transcripts:
[`docs/ai/transcripts/`]({{ root }}ai/transcripts/); caches:
[`docs/ai/cache/`]({{ root }}ai/cache/); event reviews:
[`docs/ai/event_reviews.json`]({{ root }}ai/event_reviews.json) and
[`docs/event_log.csv`]({{ root }}event_log.csv). Aakash can explain every number on
the dashboard, the brief and the slides; the
[explain-every-number sheet](explain_every_number.md) gives each one's meaning,
computation, inputs, n, interval method, code location and decisions.
