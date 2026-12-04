"""Small shared pieces of the decision layer: fact collection and seeds."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from crn import facts as F

# Fixed per-experiment seed offsets added to study.yaml `seed` [D-052].
SEED_OFFSETS = {"shock": 1, "hedge": 2, "downside": 3, "anomaly": 4, "power": 5}


def seed_for(cfg_seed: int, experiment: str) -> int:
    return int(cfg_seed) + SEED_OFFSETS[experiment]


@dataclass
class FactSink:
    """Collects facts in memory; :meth:`flush` validates and stages them."""

    items: list[dict[str, Any]] = field(default_factory=list)

    def add(
        self,
        fid: str,
        value: Any,
        *,
        kind: str,
        unit: str,
        method: str,
        source: str,
        notes: str,
        ci: tuple[float, float] | None = None,
        n: int | None = None,
        sample: str | None = None,
    ) -> None:
        if ci is not None and not all(map(_finite, ci)):
            ci = None
        if kind != "date" and not _finite(value):
            return  # an undefined statistic is reported in the JSON, never as a fact
        self.items.append(
            {
                "id": fid,
                "value": value,
                "kind": kind,
                "unit": unit,
                "method": method,
                "source_table": source,
                "notes": notes,
                "ci_low": None if ci is None else float(ci[0]),
                "ci_high": None if ci is None else float(ci[1]),
                "n": n,
                "sample": sample,
            }
        )

    def validate(self, pass_id: str) -> None:
        for it in self.items:
            F.build_fact(
                it["id"],
                it["value"],
                unit=it["unit"],
                kind=it["kind"],
                method=it["method"],
                source_table=it["source_table"],
                pass_id=pass_id,
                ci_low=it["ci_low"],
                ci_high=it["ci_high"],
                n=it["n"],
                sample=it["sample"],
                notes=it["notes"],
            )

    def flush(self, pass_id: str, staging_dir: Path | None = None) -> list[str]:
        ids = []
        for it in self.items:
            F.register(
                it["id"],
                it["value"],
                unit=it["unit"],
                kind=it["kind"],
                method=it["method"],
                source_table=it["source_table"],
                pass_id=pass_id,
                ci_low=it["ci_low"],
                ci_high=it["ci_high"],
                n=it["n"],
                sample=it["sample"],
                notes=it["notes"],
                staging_dir=staging_dir,
            )
            ids.append(it["id"])
        return ids


def _finite(v: Any) -> bool:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return False
    return f == f and f not in (float("inf"), float("-inf"))
