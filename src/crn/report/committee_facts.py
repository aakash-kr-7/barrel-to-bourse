"""Number-check the committee exhibit alongside the frozen fact registry."""

from __future__ import annotations

import json
from pathlib import Path

from crn import paths
from crn.facts import FactStore, build_fact
from crn.report.brent_facts import with_brent_facts


def with_committee_facts(store: FactStore, root: Path = paths.ROOT) -> FactStore:
    store = with_brent_facts(store, root)
    exhibit = root / "build/dashboard_data/committee.json"
    if not exhibit.is_file():
        return store
    evidence = json.loads(exhibit.read_text(encoding="utf-8"))
    facts = {key: store.fact(key) for key in store.ids()}
    for period, variant in (("2026", "current"), ("2024_25", "earlier"), ("change", "change")):
        if period == "change":
            sample = evidence["change_2026_vs_2024_25"]
            estimate, count = sample["fx_n500"], None
            source = "change_2026_vs_2024_25.fx_n500"
        else:
            sample = evidence["daily"][period]
            estimate, count = sample["pairs"]["fx_n500"], sample["n"]
            source = f"daily.{period}.pairs.fx_n500"
        key = f"committee.corr.daily.fx_n500.{variant}"
        facts[key] = build_fact(
            key,
            estimate["r"],
            kind="correlation",
            unit="unitless",
            method="Matched-date Pearson correlation and block resampling",
            source_table=f"build/dashboard_data/committee.json#{source}",
            pass_id="P05",
            ci_low=estimate["lo"],
            ci_high=estimate["hi"],
            n=count,
        )
    return FactStore(facts)
