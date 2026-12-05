from __future__ import annotations

import csv
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from crn.ai.events_verify import join_reviews, rebuild
from crn.ai.llm_client import VERSION, parse_response
from crn.ai.windows import build_windows
from crn.analysis.common import write_json


def test_windows_keep_distinct_triggers_and_clip_to_aligned_sessions() -> None:
    dates = pd.bdate_range("2024-01-01", periods=32)
    returns = pd.DataFrame({"r_brent_usd": range(32), "r_usdinr": range(32, 0, -1)}, index=dates)
    anomalies = pd.DataFrame(
        [
            {
                "anomaly_id": "A01",
                "pair": "brent_usd__n50",
                "start": dates[0],
                "end": dates[1],
                "peak_date": dates[0],
                "z_score": -5.0,
            }
        ]
    )
    rolling = pd.DataFrame(
        {
            "pair": "brent_usd__n50",
            "window": 180,
            "date": dates[:6],
            "rho": [0.2, 0, -0.2, float("nan"), 0.4, -0.1],
        }
    )
    windows = build_windows(returns, anomalies, rolling)
    anomaly = windows[0]
    assert (anomaly["start"], anomaly["end"]) == ("2024-01-01", "2024-01-16")
    assert sum(row["kind"] == "return" for row in windows) == 30
    assert [row["center"] for row in windows if row["kind"] == "sign"] == [
        "2024-01-03",
        "2024-01-08",
    ]
    assert len({row["window_id"] for row in windows}) == len(windows)


def test_response_assignment_and_binary_review() -> None:
    windows = [
        {
            "window_id": "T-1",
            "kind": "return",
            "series": "brent_usd",
            "center": "2024-01-05",
            "start": "2024-01-02",
            "end": "2024-01-14",
        },
        {
            "window_id": "A01",
            "kind": "anomaly",
            "series": "brent_usd__n50",
            "center": "2024-01-08",
            "start": "2024-01-02",
            "end": "2024-01-14",
        },
    ]
    answer = "Assignment rule applies.\n\n2024-01-05|Oil policy|OPEC/supply|Supply link.|\n"
    candidate = parse_response(answer, windows)[0]
    assert candidate["window_id"] == "A01"
    assert candidate["proposed_url"] == ""
    with pytest.raises(ValueError, match="coverage"):
        join_reviews([candidate], {})
    incomplete = {"EV001": {"status": "accepted", "reason": "Incomplete review."}}
    with pytest.raises(ValueError):
        join_reviews([candidate], incomplete)


def test_rebuild_uses_only_cached_proposals_and_recorded_reviews(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    build = tmp_path / "build"
    staging = build / "facts" / "staging"
    window = {
        "window_id": "A01",
        "start": "2024-01-02",
        "center": "2024-01-05",
        "end": "2024-01-14",
        "kind": "anomaly",
        "proposal_ids": ["EV001", "EV002"],
    }
    date = "2024-01-05"
    verified_url = "https://example.com/notice"
    proposal = {
        "event_id": "EV001",
        "window_id": "A01",
        "proposed_date": date,
        "proposed_title": "Oil policy",
        "category": "OPEC/supply",
        "proposed_url": "https://example.com/unavailable",
    }
    write_json(
        docs / "ai" / "cache" / f"{VERSION}.json",
        {
            "provider": "agent-session",
            "prompt_version": VERSION,
            "windows": [window],
            "proposals": [proposal, proposal | {"event_id": "EV002", "proposed_url": ""}],
        },
    )
    review = {
        "status": "accepted",
        "reason": "Primary archive confirms the date.",
        "verified_title": "Oil policy",
        "verified_date": date,
        "verified_source_url": verified_url,
        "source_grade": "A",
        "verifier": "test",
        "verified_at": date,
        "display_label": "Oil policy",
        "link_check": "inaccessible",
    }
    write_json(
        docs / "ai" / "event_reviews.json",
        {
            "EV001": review | {"anchor_title": "Oil policy"},
            "EV002": review | {"status": "rejected", "link_check": "no_url", "display_label": ""},
        },
    )
    (docs / "event_anchor_list.csv").write_text(
        "date,title\n2024-01-05,Oil policy\n2024-01-06,Missed\n", encoding="utf-8"
    )
    for name in ("event_verification.md", "ai_usage_note.md"):
        (docs / name).write_text('{{ f("ai.events.accepted") }}', encoding="utf-8")
    with patch("socket.create_connection", side_effect=AssertionError("unexpected network")):
        assert rebuild(docs, build, staging) == (2, 1)
        log = docs / "event_log.csv"
        initial = log.read_bytes()
        assert rebuild(docs, build, staging) == (2, 1)
        assert log.read_bytes() == initial
    with log.open(encoding="utf-8", newline="") as handle:
        first, second = list(csv.DictReader(handle))
    assert (first["status"], first["url_resolved"], first["verified_source_url"]) == (
        "accepted",
        "n",
        verified_url,
    )
    assert second["status"] == "rejected"
