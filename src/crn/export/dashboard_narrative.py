"""Translate narrative markup into the dashboard's safe text-block schema."""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

import yaml

from crn import paths, templating
from crn.analysis.common import FX_SIGN
from crn.facts import FactStore

Record = dict[str, Any]
_SENTINEL = r"⟦F:[^⟧]*⟧.*?⟦/F⟧"
_INLINE = re.compile(rf"({_SENTINEL})|\[([^\]]+)\]\([^)]+\)|\*\*([^*]+)\*\*|`([^`]+)`")


def _plain(text: str) -> str:
    return _INLINE.sub(lambda m: next(part for part in m.groups() if part is not None), text)


def blocks(markdown: str) -> list[Record]:
    """Map headings, paragraphs, flat lists and pipe tables without emitting HTML."""
    groups = re.split(r"\n[ \t]*\n", markdown.strip())
    result = []
    for group in groups:
        lines = [line.strip() for line in group.splitlines() if line.strip()]
        while lines:
            head = re.match(r"^(#{1,6})\s+(.+)", lines[0])
            if not head:
                break
            result.append(
                {"type": "h", "level": min(3, max(2, len(head[1]))), "text": _plain(head[2])}
            )
            lines.pop(0)
        if not lines:
            continue
        if len(lines) >= 2 and all(line.startswith("|") for line in lines):
            rows = [[_plain(cell.strip()) for cell in line.strip("|").split("|")] for line in lines]
            result.append({"type": "table", "header": rows[0], "rows": rows[2:]})
            continue
        for pattern, list_type in ((r"^[-*]\s+", "ul"), (r"^\d+[.)]\s+", "ol")):
            if re.match(pattern, lines[0]):
                items: list[str] = []
                for line in lines:
                    if re.match(pattern, line):
                        items.append(re.sub(pattern, "", line))
                    else:
                        items[-1] += " " + line
                result.append(
                    {
                        "type": list_type,
                        "items": [_plain(item) for item in items],
                    }
                )
                break
        else:
            result.append({"type": "p", "text": _plain(" ".join(lines))})
    return result


def _read(doc: Path, store: FactStore) -> str:
    """Render one template in check mode, with includes and the shared doc context [D-113]."""
    from crn.report.render import doc_context

    env = templating.make_env(store, check_mode=True, template_dirs=[doc.parent])
    return env.get_template(doc.name).render(**doc_context(doc.parent.parent))


def narrative(store: FactStore, doc_dir: Path = paths.DOCS_DIR) -> Record:
    """Read available narrative templates; keep the final headline pending until supplied."""
    file = doc_dir / "headline.md"
    headline: Record = {
        "branch": None,
        "sentence": "Headline pending sign-off.",
        "key_fact_id": None,
        "ci_fact_ids": [],
        "action": "PENDING",
        "action_sentence": "Action pending sign-off.",
        "confidence_line": "Descriptive results are available below.",
    }
    if file.exists():
        text = _read(file, store)
        front = re.match(r"^---\s*\n(.*?)\n---(?:\s*\n|$)", text, re.S)
        if front:
            data = yaml.safe_load(front[1])
            headline.update({k: data[k] for k in headline if k in data})

    docs = {}
    for target, name in (
        ("commentary", "commentary.md"),
        ("limitations", "limitations.md"),
        ("ai_usage", "ai_usage_note.md"),
    ):
        path = doc_dir / name
        if path.exists():
            docs[target] = blocks(_read(path, store))
        else:
            docs[target] = []
    if (doc_dir / "limitations.md").exists() and "Placeholder." in (
        doc_dir / "limitations.md"
    ).read_text(encoding="utf-8"):
        docs["limitations"] = blocks(
            "Market closing times differ. Annual estimates have small samples. "
            "Brent ends at the last observation available on the aligned calendar."
        )
    playbook: Record = {"header": ["Signal state", "Evidence", "Action"], "rows": []}
    playbook_file = doc_dir / "playbook.md"  # D-117: the playbook has its own template
    if playbook_file.exists():
        for record in blocks(_read(playbook_file, store)):
            if record["type"] == "table":
                playbook = {"header": record["header"], "rows": record["rows"]}
                break
    for i, record in enumerate([] if playbook["rows"] else docs["commentary"]):
        if (
            record["type"] == "table"
            and "playbook" in str(docs["commentary"][i - 1].get("text", "")).lower()
        ):
            playbook = {"header": record["header"], "rows": record["rows"]}
            break

    event_fields = [
        "event_id",
        "proposed_date",
        "proposed_title",
        "category",
        "status",
        "change_or_rejection_reason",
        "verifier",
    ]
    event_file = doc_dir / "event_log.csv"
    event_rows = []
    if event_file.exists():
        aliases = {
            "proposed_date": "date",
            "proposed_title": "title",
            "change_or_rejection_reason": "reason",
            "verifier": "verified_by",
        }
        with event_file.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("status") not in {
                    "accepted",
                    "modified",
                    "modified_then_accepted",
                    "modified-then-accepted",
                }:
                    continue
                item = {
                    key: row.get(key, row.get(aliases.get(key, ""), "")) or ""
                    for key in event_fields
                }
                item["proposed_title"] = row.get("display_label") or item["proposed_title"]
                item["verifier"] = item["verifier"].replace(
                    "GPT 6.2 Sol P08", "GPT session reviewer"
                )
                event_rows.append([item[key] for key in event_fields])
    methodology = blocks(
        "The study compares log returns on common trading dates. Equity returns use total-return "
        "indices. The opening-gap analysis uses price indices. "
        f"{FX_SIGN} The signed-off estimates use Fisher, stationary-bootstrap or "
        "Newey–West intervals as specified in the methodology."
    )
    return {
        "headline": headline,
        **docs,
        "playbook": playbook,
        "methodology_summary": methodology,
        "event_log": {"header": event_fields, "rows": event_rows},
    }
