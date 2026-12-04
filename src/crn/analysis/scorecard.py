"""Mechanical hypothesis scorecard and input provenance [D-069]."""

from __future__ import annotations

import pandas as pd

from crn.analysis.common import Analysis
from crn.decision import hypotheses
from crn.facts import FactStore

CLAIMS = {
    "H1": "USD/INR explains more Nifty variance than Brent-USD",
    "H2": "Crude priced in rupees is redundant",
    "H3": "The crude–Nifty correlation changes sign with shock type",
    "H4": "Crude and USD/INR show no multi-day lead",
    "H5": "The broad market has different factor betas from large caps",
    "H6": "The crude beta has a smaller magnitude in the West Asia window",
}


def build(ctx: Analysis) -> pd.DataFrame:
    """Read the named facts and apply the unchanged registered rules."""
    views = hypotheses.views_from_store(FactStore.load(ctx.facts_path))
    all_scores = hypotheses.score_all(views)
    rows = []
    for name, claim in CLAIMS.items():
        score = all_scores[name]
        needs_p07 = any(fid.startswith("decision.holdout.") for fid in score.missing)
        rows.append(
            {
                "id": name,
                "claim": claim,
                "status": "pending_P07" if needs_p07 else score.verdict,
                "label": "descriptive",
                "fact_ids": [fid for fid in hypotheses.REQUIRED[name] if fid in views],
                "missing_fact_ids": list(score.missing),
            }
        )
    return pd.DataFrame(rows)


def run(ctx: Analysis) -> None:
    """Write H1–H6 and the supplementary H1b result."""
    ctx.write("hypotheses.parquet", build(ctx))
    views = hypotheses.views_from_store(FactStore.load(ctx.facts_path))
    stress = hypotheses.h1b(views)
    ctx.json(
        "hypotheses_h1b.json",
        {
            "id": "H1b",
            "status": stress.verdict,
            "label": "descriptive",
            "fact_ids": [fid for fid in hypotheses.REQUIRED["H1b"] if fid in views],
        },
    )
