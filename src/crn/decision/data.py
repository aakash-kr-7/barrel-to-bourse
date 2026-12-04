"""The only data entry point of the decision layer [D-014, D-024, D-072].

``load(phase)`` reads data/final/dataset_daily.parquet (aligned panel) and
data/final/dataset_daily_native_nse.parquet (native NSE sessions) and passes
each through :func:`crn.guard.load_for_decision`:

* ``development``: the guard truncates both frames at split.dev_end; the
  evaluation window is analysis_start..dev_end.
* ``holdout``: before the guard is even called, the frozen inputs are checked:
  the decision code hash and the decision-config hash must equal the values in
  build_control/holdout_seal.json. The guard then enforces its own three
  conditions (seal status, methodology_frozen.md hash, git tag, CRN_UNSEAL).
  The evaluation window is holdout_start..analytical cutoff; earlier rows are
  kept only as trailing history (thresholds stay fixed on development data).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import pandas as pd
import yaml

from crn import paths
from crn.config import StudyConfig, load_config, read_raw, resolve_cutoff
from crn.guard import GuardContext, HoldoutSealError, load_for_decision

Phase = Literal["development", "holdout"]

# Sections of study.yaml that the decision layer depends on; their canonical
# hash is sealed and re-checked before any holdout read [D-072].
DECISION_CONFIG_SECTIONS = (
    "seed",
    "sample",
    "split",
    "returns",
    "bootstrap",
    "regimes",
    "shock_study",
    "hedge",
    "downside_model",
)


def decision_config_hash(study_yaml: Path | None = None) -> str:
    raw = read_raw(study_yaml)
    sub = {k: raw.get(k) for k in DECISION_CONFIG_SECTIONS}
    text = yaml.safe_dump(sub, sort_keys=True, default_flow_style=False, allow_unicode=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def frozen_input_problems(
    *,
    seal_path: Path | None = None,
    study_yaml: Path | None = None,
    package_dir: Path | None = None,
) -> list[str]:
    """Problems with the frozen decision code/config relative to the seal."""
    from crn.verify.codehash import check_against_seal

    problems: list[str] = []
    ok, msg = check_against_seal(package_dir, seal_path)
    if not ok:
        problems.append(msg)
    sp = seal_path or paths.HOLDOUT_SEAL_JSON
    sealed_cfg = None
    if sp.exists():
        with sp.open(encoding="utf-8") as fh:
            sealed_cfg = json.load(fh).get("decision_config_hash")
    actual = decision_config_hash(study_yaml)
    if not sealed_cfg:
        problems.append("seal has no decision_config_hash")
    elif sealed_cfg != actual:
        problems.append(
            f"decision sections of study.yaml changed since freeze: seal {sealed_cfg[:12]}…, "
            f"current {actual[:12]}…"
        )
    return problems


@dataclass(frozen=True)
class DecisionData:
    phase: Phase
    aligned: pd.DataFrame  # DatetimeIndex; warm-up rows included
    native: pd.DataFrame  # DatetimeIndex; native NSE sessions
    eval_start: pd.Timestamp
    eval_end: pd.Timestamp
    dev_end: pd.Timestamp
    analysis_start: pd.Timestamp

    def dev_aligned(self) -> pd.DataFrame:
        """Development-sample rows only (analysis_start..dev_end): thresholds use these."""
        a = self.aligned
        return a[(a.index >= self.analysis_start) & (a.index <= self.dev_end)]


def _prep(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["date"] = pd.to_datetime(out["date"]).dt.normalize()
    return out.set_index("date").sort_index()


def from_frames(
    aligned: pd.DataFrame,
    native: pd.DataFrame,
    phase: Phase,
    cfg: StudyConfig,
    cutoff: dt.date,
) -> DecisionData:
    """Build DecisionData from frames that ALREADY passed the guard (tests use this)."""
    a, nat = _prep(aligned), _prep(native)
    dev_end = pd.Timestamp(cfg.split.dev_end)
    start = pd.Timestamp(cfg.sample.analysis_start)
    if phase == "development":
        if len(a) and a.index.max() > dev_end:
            raise HoldoutSealError("development data contains holdout dates")
        e0, e1 = start, dev_end
    else:
        e0, e1 = pd.Timestamp(cfg.split.holdout_start), pd.Timestamp(cutoff)
    a = a[a.index <= e1]
    nat = nat[nat.index <= e1]
    return DecisionData(phase, a, nat, e0, e1, dev_end, start)


def load(
    phase: Phase,
    *,
    final_dir: Path | None = None,
    ctx: GuardContext | None = None,
    env: Mapping[str, str] | None = None,
    cfg: StudyConfig | None = None,
    check_frozen: bool = True,
) -> DecisionData:
    """Load both panels for ``phase`` through the guard (see module docstring)."""
    cfg = cfg or load_config()
    fdir = final_dir or paths.FINAL_DIR
    if phase == "holdout" and check_frozen:
        problems = frozen_input_problems(
            seal_path=(ctx.seal_path if ctx else None), study_yaml=cfg.source_path
        )
        if problems:
            raise HoldoutSealError(
                "frozen inputs differ from the seal:\n  - " + "\n  - ".join(problems)
            )
    aligned_raw = pd.read_parquet(fdir / "dataset_daily.parquet")
    native_raw = pd.read_parquet(fdir / "dataset_daily_native_nse.parquet")
    aligned = load_for_decision(aligned_raw, phase, ctx=ctx, env=env)
    native = load_for_decision(native_raw, phase, ctx=ctx, env=env)
    return from_frames(aligned, native, phase, cfg, resolve_cutoff(cfg))


def load_local_vix(
    phase: Phase,
    *,
    final_dir: Path | None = None,
    ctx: GuardContext | None = None,
    env: Mapping[str, str] | None = None,
) -> pd.DataFrame | None:
    """Local-only VIX table through the guard (descriptive use only, never a model input
    [D-027, D-058]); None when the local file is absent (fresh clone)."""
    p = (final_dir or paths.FINAL_DIR) / "local" / "dataset_daily_vix.csv"
    if not p.exists():
        return None
    return _prep(load_for_decision(pd.read_csv(p), phase, ctx=ctx, env=env))


def phase_tag(phase: Phase) -> str:
    """Fact-ID segment for a phase: dev or holdout."""
    return "dev" if phase == "development" else "holdout"


def results_dir(phase: Phase, base: Path | None = None) -> Path:
    d = (base or paths.RESULTS_DIR) / "decision" / phase
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True, default=_json_default)
        fh.write("\n")


def _json_default(o: Any) -> Any:
    if isinstance(o, pd.Timestamp | dt.date):
        return o.isoformat()[:10]
    if hasattr(o, "item"):
        return o.item()
    if isinstance(o, Mapping):
        return dict(o)
    raise TypeError(f"not JSON serialisable: {type(o).__name__}")
