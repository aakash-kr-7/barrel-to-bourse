# AI usage note

## Event annotations

GPT used the [versioned event prompt]({{ evidence_root | default("") }}ai/prompts/) and deterministic search windows to propose dated context for the rolling-correlation timeline. The [full session transcript]({{ evidence_root | default("") }}ai/transcripts/) preserves the request and original answer, and the [parsed cache]({{ evidence_root | default("") }}ai/cache/) supports a local rebuild. The same GPT session proposed the events and checked them against primary sources. The dashboard uses the verified event list offline. [D-010, D-105]

Source review accepted {{ f("ai.events.accepted") }} of {{ f("ai.events.proposed") }} claims, for precision of {{ f("ai.events.precision") }}. {{ f("ai.events.urls_failed") }} of {{ f("ai.events.urls_cited") }} supplied URLs failed the access or support check. The review recovered {{ f("ai.events.anchors_recalled") }} of {{ f("ai.events.anchors_eligible") }} eligible seed anchors. Independent sample review and the owner spot-check are pending. The method, limitations and claim-level decisions are in the [event verification report](event_verification.md) and [candidate log]({{ evidence_root | default("") }}event_log.csv).
