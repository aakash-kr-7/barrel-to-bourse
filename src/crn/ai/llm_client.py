"""Session transcript parser and cache writer. No provider or network client [D-105].

Every AI layer follows the same rule: the request is rendered by code and saved in a
transcript with the session's answers; the build replays the transcript into a cache
fingerprinted by the request and by the transcript bytes. Nothing here opens a socket or
reads a key. ``load_session`` and ``request_sha256`` are the shared helpers; the event
layer (``freeze_cache``) predates them and keeps its own inline digest [D-116].
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from crn.ai.windows import Window
from crn.analysis.common import write_json

VERSION = "events_propose_v1"
CATEGORIES = {
    "OPEC/supply",
    "demand/macro",
    "RBI/FX policy",
    "Indian fiscal/fuel policy",
    "geopolitics",
    "global risk-off",
    "FPI flows",
    "other",
}
PRIORITY = {"anomaly": 0, "return": 1, "sign": 2}


def parse_response(response: str, windows: list[Window]) -> list[dict[str, str]]:
    """Expand the transcript's compact answer into dated, window-linked claims."""
    _, separator, rows = response.partition("\n\n")
    if not separator:
        raise ValueError("session response is missing its proposal table")
    proposals: list[dict[str, str]] = []
    counts: Counter[str] = Counter()
    for line in rows.splitlines():
        if not line.strip():
            continue
        proposed_date, title, category, mechanism, url = line.split("|")
        stamp = date.fromisoformat(proposed_date)
        if (
            stamp.isoformat() != proposed_date
            or category not in CATEGORIES
            or not (title and mechanism)
        ):
            raise ValueError(f"invalid proposal: {line}")
        if url and not url.startswith("https://"):
            raise ValueError(f"invalid proposed URL: {url}")
        choices = [
            row
            for row in windows
            if row["start"] <= proposed_date <= row["end"] and counts[row["window_id"]] < 3
        ]
        if not choices:
            raise ValueError(f"no eligible window for {line}")
        window = min(
            choices,
            key=lambda row: (
                PRIORITY[row["kind"]],
                abs((stamp - date.fromisoformat(row["center"])).days),
                row["window_id"],
            ),
        )
        counts[window["window_id"]] += 1
        proposals.append(
            {
                "event_id": f"EV{len(proposals) + 1:03}",
                "window_id": window["window_id"],
                "proposed_date": proposed_date,
                "proposed_title": title,
                "category": category,
                "mechanism": mechanism,
                "proposed_url": url,
            }
        )
    return proposals


def freeze_cache(transcript: Path, output: Path) -> None:
    """Parse a saved response once and write the deterministic rebuild input."""
    raw = transcript.read_bytes()
    session = json.loads(raw)
    request = session["request"]
    if session["provider"] != "agent-session" or session["prompt_version"] != VERSION:
        raise ValueError("wrong transcript provider or prompt version")
    windows: list[Window] = json.loads(request.split("\nWindows (JSON):\n", 1)[1])
    proposals = parse_response(session["response"], windows)
    assignments: dict[str, list[str]] = {row["window_id"]: [] for row in windows}
    for proposal in proposals:
        assignments[proposal["window_id"]].append(proposal["event_id"])
    digest = hashlib.sha256(
        json.dumps([session["model"], session["params"], request], ensure_ascii=False).encode()
    ).hexdigest()
    write_json(
        output,
        {
            "provider": session["provider"],
            "model": session["model"],
            "prompt_version": VERSION,
            "request_sha256": digest,
            "transcript_sha256": hashlib.sha256(raw).hexdigest(),
            "windows": [{**row, "proposal_ids": assignments[row["window_id"]]} for row in windows],
            "proposals": proposals,
        },
    )


def request_sha256(model: str, params: dict[str, object], request: str) -> str:
    """Fingerprint of what was asked: model, parameters and the exact request text."""
    payload = json.dumps([model, params, request], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_session(transcript: Path, version: str) -> tuple[dict[str, Any], str]:
    """Read a saved agent-session transcript; return it with the SHA-256 of its bytes."""
    raw = transcript.read_bytes()
    session = json.loads(raw)
    if session.get("provider") != "agent-session" or session.get("prompt_version") != version:
        raise ValueError(f"{transcript.name}: wrong transcript provider or prompt version")
    return session, hashlib.sha256(raw).hexdigest()
