"""Join offline source reviews to immutable proposals and publish the audit."""

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from crn import facts, paths
from crn.ai.llm_client import PRIORITY, VERSION
from crn.analysis.common import write_json
from crn.templating import make_env

LOG_FIELDS = (
    "event_id",
    "window_id",
    "proposed_date",
    "proposed_title",
    "category",
    "proposed_by",
    "prompt_version",
    "proposed_url",
    "url_resolved",
    "verified_date",
    "verified_title",
    "verified_source_url",
    "source_grade",
    "status",
    "change_or_rejection_reason",
    "verifier",
    "verified_at",
    "display_label",
)
RULE = (
    "Verified events coincident with the search windows. Prioritise anomaly windows, then "
    "large daily moves and rolling sign changes. Within each class, prefer events nearest "
    "the trigger. Use at most one event per calendar month."
)


def join_reviews(
    proposals: list[dict[str, str]], reviews: dict[str, dict[str, str]]
) -> list[dict[str, str]]:
    """Require exactly one documented binary decision per original candidate [D-105]."""
    ids = {row["event_id"] for row in proposals}
    if len(ids) != len(proposals) or reviews.keys() != ids:
        raise ValueError("review coverage must match the cached candidate IDs exactly")
    joined = []
    for proposal in proposals:
        key = proposal["event_id"]
        review = reviews[key]
        status = review.get("status")
        link_check = review.get("link_check")
        allowed_checks = (
            {"supported", "unsupported", "inaccessible"} if proposal["proposed_url"] else {"no_url"}
        )
        if (
            status not in {"accepted", "rejected"}
            or link_check not in allowed_checks
            or not all(
                review.get(field)
                for field in (
                    "reason",
                    "verified_title",
                    "verified_date",
                    "verified_source_url",
                    "verifier",
                    "verified_at",
                    "source_grade",
                )
            )
            or not review["verified_source_url"].startswith("https://")
            or review["source_grade"] != "A"
        ):
            raise ValueError(f"{key}: incomplete or invalid primary-source review")
        date.fromisoformat(review["verified_date"])
        label = review.get("display_label", "")
        if status == "accepted" and (
            review["verified_date"] != proposal["proposed_date"] or not 0 < len(label) <= 60
        ):
            raise ValueError(f"{key}: acceptance requires the proposed date and a short label")
        if status == "rejected" and label:
            raise ValueError(f"{key}: rejected claims cannot have a display label")
        joined.append(
            proposal
            | review
            | {
                "proposed_by": "agent-session",
                "prompt_version": VERSION,
                "url_resolved": "y" if link_check in {"supported", "unsupported"} else "n",
                "change_or_rejection_reason": review["reason"],
                "display_label": label,
            }
        )
    return joined


def select_timeline(
    rows: list[dict[str, str]], windows: list[dict[str, Any]]
) -> list[dict[str, str]]:
    """Select the audited events shown on the timeline."""
    by_id = {row["window_id"]: row for row in windows}

    def rank(row: dict[str, str]) -> tuple[int, int, str, str]:
        window = by_id[row["window_id"]]
        stamp = date.fromisoformat(row["verified_date"])
        distance = abs((stamp - date.fromisoformat(window["center"])).days)
        return PRIORITY[window["kind"]], distance, row["verified_date"], row["event_id"]

    months: set[str] = set()
    selected = []
    for row in sorted((row for row in rows if row["status"] == "accepted"), key=rank):
        month = row["verified_date"][:7]
        if month in months:
            continue
        selected.append(
            {
                "event_id": row["event_id"],
                "date": row["verified_date"],
                "label": row["display_label"],
                "category": row["category"],
                "source_url": row["verified_source_url"],
                "source_grade": row["source_grade"],
                "window_id": row["window_id"],
                "status": row["status"],
            }
        )
        months.add(month)
        if len(selected) == 16:
            break
    return sorted(selected, key=lambda row: row["date"])


def _write_log(path: Path, rows: list[dict[str, str]]) -> None:
    tmp = path.with_suffix(".csv.tmp")
    with tmp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=LOG_FIELDS, extrasaction="ignore", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def _audit_anchors(
    anchors: list[dict[str, str]],
    rows: list[dict[str, str]],
    windows: list[dict[str, Any]],
) -> list[dict[str, str]]:
    matches = {row["anchor_title"]: row for row in rows if "anchor_title" in row}
    if len(matches) != sum("anchor_title" in row for row in rows):
        raise ValueError("more than one review claims the same anchor")
    if matches.keys() - {anchor["title"] for anchor in anchors}:
        raise ValueError("review names an unknown anchor")
    result = []
    for anchor in anchors:
        title, stamp = anchor["title"], anchor["date"]
        eligible = any(row["start"] <= stamp <= row["end"] for row in windows)
        match = matches.get(title)
        status = "outside windows"
        if eligible:
            status = "verified match" if match and match["status"] == "accepted" else "missed"
        if match and (not eligible or match["proposed_date"] != stamp):
            raise ValueError(f"review does not match the anchor's date: {title}")
        result.append(
            {
                "date": stamp,
                "title": title,
                "status": status,
                "event_id": match["event_id"] if match else "",
            }
        )
    return result


def _event_facts(
    rows: list[dict[str, str]],
    windows: list[dict[str, Any]],
    anchors: list[dict[str, str]],
    selected: list[dict[str, str]],
) -> dict[str, facts.Fact]:
    statuses = Counter(row["status"] for row in rows)
    links = Counter(row["link_check"] for row in rows)
    cited = len(rows) - links["no_url"]
    eligible = sum(anchor["status"] != "outside windows" for anchor in anchors)
    recalled = sum(anchor["status"] == "verified match" for anchor in anchors)
    errors = links["unsupported"] + links["inaccessible"]
    counts = {
        "proposed": len(rows),
        "accepted": statuses["accepted"],
        "rejected": statuses["rejected"],
        "modified": 0,
        "urls_cited": cited,
        "urls_failed": errors,
        "anchors_eligible": eligible,
        "anchors_recalled": recalled,
        "novel": sum(row["status"] == "accepted" and "anchor_title" not in row for row in rows),
        "windows": len(windows),
        "windows_without_proposals": sum(not row["proposal_ids"] for row in windows),
        "displayed": len(selected),
    }
    ratios = {
        "precision": (statuses["accepted"], len(rows)),
        "url_hallucination_rate": (errors, cited),
        "anchor_recall": (recalled, eligible),
    }
    values = {key: (value, "count", "count", None) for key, value in counts.items()} | {
        key: (num / den, "probability", "share", den) for key, (num, den) in ratios.items() if den
    }
    sources = (
        {
            key: "build/results/events_anchor_audit.json"
            for key in ("anchor_recall", "anchors_eligible", "anchors_recalled")
        }
        | {key: f"docs/ai/cache/{VERSION}.json" for key in ("windows", "windows_without_proposals")}
        | {
            "displayed": "build/results/events_display.json",
            "urls_failed": "docs/ai/event_reviews.json",
            "url_hallucination_rate": "docs/ai/event_reviews.json",
            "novel": "docs/ai/event_reviews.json",
        }
    )
    return {
        f"ai.events.{key}": facts.build_fact(
            f"ai.events.{key}",
            value,
            unit=unit,
            kind=kind,
            n=n,
            method="descriptive source and verdict audit",
            sample="descriptive",
            source_table=sources.get(key, "docs/event_log.csv"),
            pass_id="P08",
            notes="[D-105, D-106, D-107; R-053, R-054, R-055, R-056] Proposal and review evidence.",
        )
        for key, (value, kind, unit, n) in values.items()
    }


def audit_context(
    docs: Path = paths.DOCS_DIR,
) -> tuple[list[dict[str, str]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Joined verdict rows, the seed-anchor audit and the windows, from local evidence only.

    Shared by ``rebuild`` and by ``crn docs``, which renders the event report [D-113].
    """
    cache = json.loads((docs / "ai" / "cache" / f"{VERSION}.json").read_text(encoding="utf-8"))
    if cache["provider"] != "agent-session" or cache["prompt_version"] != VERSION:
        raise ValueError("wrong session cache")
    reviews = json.loads((docs / "ai" / "event_reviews.json").read_text(encoding="utf-8"))
    windows, proposals = cache["windows"], cache["proposals"]
    assigned = [(window["window_id"], key) for window in windows for key in window["proposal_ids"]]
    proposed = [(row["window_id"], row["event_id"]) for row in proposals]
    if sorted(assigned) != sorted(proposed) or len({w["window_id"] for w in windows}) != len(
        windows
    ):
        raise ValueError("inconsistent session cache window assignments")
    rows = join_reviews(proposals, reviews)
    with (docs / "event_anchor_list.csv").open(encoding="utf-8", newline="") as handle:
        anchors = _audit_anchors(list(csv.DictReader(handle)), rows, windows)
    return rows, anchors, windows


def rebuild(
    docs: Path = paths.DOCS_DIR,
    build: Path = paths.BUILD_DIR,
    staging: Path = paths.FACTS_STAGING_DIR,
) -> tuple[int, int]:
    """Replay the parsed cache with local verdicts, without loading data or a transcript."""
    rows, anchors, windows = audit_context(docs)
    selected = select_timeline(rows, windows)
    entries = _event_facts(rows, windows, anchors, selected)
    store = facts.FactStore(entries)
    rendered = {}
    for directory, check in (("rendered", False), ("rendered_check", True)):
        env = make_env(store, template_dirs=[docs], check_mode=check)
        for name in ("event_verification.md",):  # ai_usage_note: crn docs [D-113]
            rendered[build / directory / name] = env.get_template(name).render(
                rows=rows, anchors=anchors, evidence_root="../../docs/"
            )
    _write_log(docs / "event_log.csv", rows)
    write_json(
        build / "results" / "events_display.json", {"selection_rule": RULE, "events": selected}
    )
    write_json(build / "results" / "events_anchor_audit.json", anchors)
    write_json(
        staging / "P08.json",
        {
            "pass_id": "P08",
            "facts": {key: value.to_json() for key, value in entries.items()},
        },
    )
    for path, content in rendered.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    return len(rows), len(selected)
