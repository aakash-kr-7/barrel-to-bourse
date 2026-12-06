# Event verification

The timeline shows verified events coincident with selected periods. All event annotations are descriptive. The observation clocks differ across markets, and a rolling correlation can cross zero when old observations leave the window. The annotations do not establish which news moved a market. [D-010, D-106]

## Proposal and review

The search included every calibrated anomaly episode, the fifteen largest absolute daily returns for each of Brent in dollars and USD/INR, and all sign changes in the 180-day rolling correlations of the dashboard's key pairs. Anomaly episodes were extended from both ends. Daily-return and crossing dates were extended around the trigger. Bounds used ten common sessions on each applicable side and were clipped to the study dates. USD/INR is INR per 1 USD; a positive return means the rupee weakens. [D-106]

The [versioned prompt]({{ evidence_root | default("") }}ai/prompts/) asked for a date, short title, category, mechanism hypothesis and a known primary-source URL, with abstention where appropriate. The [session transcript]({{ evidence_root | default("") }}ai/transcripts/) contains the exact request with its window list and the original response. The [parsed cache]({{ evidence_root | default("") }}ai/cache/) records each window, including those with no candidate. The same ChatGPT session proposed and verified the events. It opened supplied links and separately checked the claims against primary records. The [source review]({{ evidence_root | default("") }}ai/event_reviews.json) records link outcomes, evidence, reasons and the review date. [D-105, D-107]

## Results

| Measure | Observed |
|---|---:|
| Search windows | {{ f("ai.events.windows") }} |
| Windows without an assigned proposal | {{ f("ai.events.windows_without_proposals") }} |
| Distinct claims proposed | {{ f("ai.events.proposed") }} |
| Accepted | {{ f("ai.events.accepted") }} |
| Rejected | {{ f("ai.events.rejected") }} |
| Modified | {{ f("ai.events.modified") }} |
| Precision, accepted divided by proposed | {{ f("ai.events.precision") }} |
| Supplied URLs that failed to open or support the claim | {{ f("ai.events.urls_failed") }} of {{ f("ai.events.urls_cited") }} |
| Supplied-URL failure rate | {{ f("ai.events.url_hallucination_rate") }} |
| Eligible anchors matched by a verified candidate | {{ f("ai.events.anchors_recalled") }} of {{ f("ai.events.anchors_eligible") }} |
| Anchor recall | {{ f("ai.events.anchor_recall") }} |
| Verified candidates outside the seed list | {{ f("ai.events.novel") }} |
| Timeline annotations shown | {{ f("ai.events.displayed") }} |

The binary review accepts a supported original claim and rejects any material change to the claim. Source replacement can leave a claim accepted while counting the original URL as a failure. For the timeline, the selection gives anomaly windows first priority, followed by large-move windows and sign changes. Within a class, it takes the verified event closest to the trigger, breaking ties by date and event ID. It shows at most one event per calendar month and sixteen overall. [D-105–D-107]

## Rejections and supplied-link failures

| Candidate | Proposed date and title | Outcome | Evidence |
|---|---|---|---|
{% for row in rows if row.status == "rejected" or row.link_check in ["unsupported", "inaccessible"] -%}
| {{ row.event_id }} | {{ row.proposed_date }} {{ row.proposed_title }} | {{ row.status }} | {{ row.reason }} [Primary source]({{ row.verified_source_url }}). |
{% else -%}
| No entries |  |  |  |
{% endfor %}

The [candidate log]({{ evidence_root | default("") }}event_log.csv) contains every verdict, including accepted rows. Under the binary rule the modification count is always zero.

## Seed coverage

A seed anchor was eligible when its date fell inside any search window. A match required a verified claim identifying the same event on the same date. The original anchor list was prepared with AI assistance, and the proposer had seen the anchors during preflight. Recall describes coverage of this seed list. A verified candidate marked as new was absent from the seed list.

| Date | Seed anchor | Coverage |
|---|---|---|
{% for anchor in anchors -%}
| {{ anchor.date }} | {{ anchor.title | replace("COVID-19", "COVID") }} | {{ anchor.status }}{% if anchor.event_id %} ({{ anchor.event_id }}){% endif %} |
{% endfor %}

| Date | Verified candidate outside the seed list |
|---|---|
{% for row in rows if row.status == "accepted" and row.anchor_title is not defined -%}
| {{ row.verified_date }} | {{ row.verified_title }} |
{% endfor %}

## Limits and independent checks

The acceptance rate measures the dated claims submitted here. It does not measure coverage of market news or establish a mechanism. The supplied-URL rate uses only links included in the response. Publisher access failures can occur for genuine documents, so the review records the difference between access and content support. One window association per claim prevents overlapping windows from multiplying the metrics.

A reviewer from the other model family re-checked a random sample of accepted rows, the rejected row and both source replacements against primary records. It agreed with every verdict it could resolve. It found that the two supplied links counted as failures (EV019 and EV028) are genuine documents that opened on re-check, so the supplied-link failure rate measures access at review time, not invented links. It could not resolve EV032 because the publisher's page blocks automated access. Aakash states that he checked the event rows himself, including EV032, before submission (owner statement, 5 December 2026); no per-row outcome log was kept, so this is his statement, not a recorded result. The [review records]({{ evidence_root | default("") }}ai/event_reviews.json) hold the original evidence; the re-check is recorded with the replication evidence in the evaluator package.
