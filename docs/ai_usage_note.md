# How I used AI and checked its work

I led this study, set the investment question and the governance rules, and decided at the four human gates. I reviewed outputs and approved the protocol and the number-safe commentary approach after review [D-001, D-014, D-020, D-023, D-068, D-112, D-116, D-130]. Claude and ChatGPT wrote most of the code and first drafts under my direction. Smaller choices made within the work are recorded in the decision log, including choices made by the tools.

## Prompts and outputs

- [Event prompt]({{ evidence_root }}ai/prompts/events_propose_v1.md) asked for dated events with publisher evidence and a plausible connection to the study markets. [Event review]({{ evidence_root }}rendered/event_verification.md) records the source and relevance checks.
- [Commentary prompt]({{ evidence_root }}ai/prompts/commentary_v1.md) asked for a committee explanation using approved fact placeholders. [Draft and edit comparison]({{ evidence_root }}ai/commentary_edit_diff.md) shows what was changed before publication.
- Codex aligned the dashboard, brief, deck and entry page with the approved Brent evidence. The revision prompt asked for a first-screen finding and limit, plain-language labels, a working replay, and an item-by-item assignment map. The acceptance checks compare the displayed values with the approved record and regenerate the exhibit from the locked inputs. [Verification instructions]({{ evidence_root }}verify_committee_finding.md)

## Tools and checks

- **Claude** helped build the dataset, protocol, statistical engine, dashboard, commentary and documentation. Claude also checked and replicated parts of ChatGPT's analytics and reviewed event evidence.
- **ChatGPT** helped verify sources, build analytics and the dashboard, propose and check events, and independently replicate parts of Claude's work.
- **Events.** ChatGPT proposed events and checked claims against primary records. Claude rechecked a sample; a publisher page remained inaccessible during that review and I later recorded the outcome of my spot-check [D-105, D-107, D-144]. Events are presented as coincident with market moves.
- **Commentary and numbers.** Claude drafted commentary using fact placeholders. Code checked the draft and its edits; tested code computed reported figures, and numcheck checks rendered values against the fact registry. No AI wrote a reported number [D-023, D-113, D-116].
- **Downside model.** The loss-risk model is regularised logistic regression, a statistical model rather than a language model. It did not beat the volatility baseline in the registered test [D-065, D-103].
- **Interactive questions.** The offline dashboard uses cached question examples and recorded answers. The optional local Streamlit workbench offers deterministic guided questions and an optional OpenAI-compatible or Gemini conversation. The chat sends the question and compact evidence to the selected provider when configured. Its registered Python tools supply the numbers and record inputs, sample sizes and results. Numeric claims are checked against that evidence. The offline evaluator route needs no key.
- **Replication.** Claude and ChatGPT independently checked different parts of each other's work and replicated registered results. The decision log records the scope and any limitations of those reviews [D-109, D-110].

## Errors caught by checks

The following examples are generated from the AI error log. The full record includes the detection and potential impact of each error.

{% include "ai/error_catch_table.md" %}
