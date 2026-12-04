"""Shared inputs, outputs and fact staging for descriptive analyses."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from crn import facts, paths
from crn.config import StudyConfig
from crn.stats._base import Estimate

FACTORS = ("brent_usd", "brent_inr", "usdinr")
EQUITIES = ("n50_tri", "n500_tri")
SERIES = (*FACTORS, *EQUITIES)
PAIRS = (*((x, y) for x in FACTORS for y in EQUITIES), ("brent_usd", "usdinr"))
FX_SIGN = "USD/INR is INR per 1 USD; a positive return means the rupee weakens."
FACT_PASS = "P05"


def short(series: str) -> str:
    """Map an analytical index ID to its dashboard series ID."""
    return series.removesuffix("_tri")


def write_json(path: Path, payload: Any) -> None:
    """Write repeatable UTF-8 JSON atomically and reject non-JSON values."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        handle.write("\n")
    tmp.replace(path)


@dataclass
class Analysis:
    """Paths and in-memory facts for one invocation of the descriptive layer."""

    cfg: StudyConfig
    final_dir: Path = paths.FINAL_DIR
    results_dir: Path = paths.RESULTS_DIR
    local_dir: Path = paths.FINAL_LOCAL_DIR
    staging_dir: Path = paths.FACTS_STAGING_DIR
    facts_path: Path = paths.FACTS_JSON
    _section: str = field(default="", init=False)
    _pending: dict[str, facts.Fact] = field(default_factory=dict, init=False)

    def frame(self, freq: str = "daily", *, warmup: bool = False) -> pd.DataFrame:
        """Read the aligned production panel without changing its calendar or returns."""
        if freq == "daily":
            frame = pd.read_parquet(self.final_dir / "dataset_daily.parquet")
            date_col = "date"
        elif freq in self.cfg.frequencies:
            frame = pd.read_csv(self.final_dir / f"dataset_{freq}.csv")
            date_col = "period_end_date"
        else:
            raise ValueError(f"unknown frequency {freq!r}")
        frame[date_col] = pd.to_datetime(frame[date_col])
        frame = frame.set_index(date_col)
        if not frame.index.is_monotonic_increasing or frame.index.has_duplicates:
            raise ValueError(f"{freq}: aligned dates must be unique and sorted")
        return frame if warmup else frame.loc[frame["in_sample"]].copy()

    def write(self, rel: str, frame: pd.DataFrame) -> None:
        """Save a tidy results table as Parquet without an implicit index column."""
        path = self.results_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".parquet.tmp")
        frame.to_parquet(tmp, index=False)
        tmp.replace(path)

    def json(self, rel: str, payload: Any) -> None:
        """Save a structured result alongside the tidy tables."""
        write_json(self.results_dir / rel, payload)

    def begin(self, section: str) -> None:
        """Begin a section whose facts will replace its preceding stage atomically."""
        self._section = section
        self._pending.clear()

    def fact(
        self,
        fid: str,
        estimate: Estimate | float | int | str,
        *,
        source: str,
        notes: str,
        kind: str = "statistic",
        unit: str = "statistic",
        method: str = "descriptive",
        n: int | None = None,
    ) -> str | None:
        """Validate a displayable fact and return its ID, or None for an undefined result."""
        low = high = None
        value: str | float | int
        if isinstance(estimate, Estimate):
            value, n, method = estimate.point, int(estimate.n), estimate.method
            if math.isfinite(estimate.ci_lo) and math.isfinite(estimate.ci_hi):
                low, high = float(estimate.ci_lo), float(estimate.ci_hi)
        else:
            value = estimate
        if kind != "date":
            if not math.isfinite(float(value)):
                return None
            value = int(value) if kind == "count" else float(value)
        if not source.startswith(("data/", "build/", "docs/")):
            source = f"build/results/{source}"
        item = facts.build_fact(
            fid,
            value,
            source_table=source,
            notes=notes,
            kind=kind,
            unit=unit,
            method=method,
            pass_id=FACT_PASS,
            sample="descriptive",
            n=None if n is None else int(n),
            ci_low=low,
            ci_high=high,
        )
        prior = self._pending.get(fid)
        if prior is not None and prior != item:
            raise ValueError(f"conflicting descriptive facts for {fid}")
        self._pending[fid] = item
        return fid

    def commit_facts(self) -> None:
        """Replace only this section's facts in the pass staging file."""
        if not self._section:
            raise RuntimeError("begin a section before staging")
        path = self.staging_dir / f"{FACT_PASS}.json"
        payload: dict[str, Any] = (
            json.loads(path.read_text(encoding="utf-8"))
            if path.exists()
            else {"pass_id": FACT_PASS, "facts": {}, "sections": {}}
        )
        sections = payload.setdefault("sections", {})
        records = payload["facts"]
        for fid in sections.get(self._section, []):
            del records[fid]
        overlap = records.keys() & self._pending.keys()
        if overlap:
            raise ValueError(f"another P05 section already owns {sorted(overlap)}")
        records.update({key: value.to_json() for key, value in self._pending.items()})
        sections[self._section] = sorted(self._pending)
        payload["facts"] = dict(sorted(records.items()))
        payload["sections"] = dict(sorted(sections.items()))
        write_json(path, payload)
