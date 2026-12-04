"""Load and validate ``config/study.yaml`` into frozen dataclasses.

``load_config()`` is the only way code reads study parameters. ``config_hash()``
is the SHA-256 of the canonical YAML form of the parsed file: comments, key
order and whitespace do not change it; any value change does. The hash is
stamped into ``facts.lock.json`` by :func:`crn.facts.freeze`.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal

import yaml

from crn import paths

ALLOWED_FREQUENCIES = ("daily", "weekly", "monthly", "annual_fy", "annual_cy")
ALLOWED_RETURN_TYPES = ("log", "simple")


class ConfigError(ValueError):
    """study.yaml is missing a key, has a wrong type or breaks an ordering rule."""


@dataclass(frozen=True)
class ProjectCfg:
    name: str
    timezone: str


@dataclass(frozen=True)
class SampleCfg:
    download_start: dt.date
    seed_level_date: dt.date
    analysis_start: dt.date
    analytical_cutoff: dt.date | Literal["auto"]


@dataclass(frozen=True)
class SplitCfg:
    dev_end: dt.date
    holdout_start: dt.date


@dataclass(frozen=True)
class ReturnsCfg:
    type: str
    scale: float


@dataclass(frozen=True)
class RollingCfg:
    windows: tuple[int, ...]
    min_obs_fraction: float


@dataclass(frozen=True)
class LeadLagCfg:
    max_lag: int


@dataclass(frozen=True)
class BootstrapCfg:
    method: str
    reps: int
    block_length: str | int
    ci: float


@dataclass(frozen=True)
class RegimesCfg:
    oil_trend_window: int
    fx_trend_window: int
    vol_window: int
    vol_threshold: str
    vol_index: str


@dataclass(frozen=True)
class SeriesCfg:
    id: str
    unit: str
    source: str
    timestamp: str
    sign: str
    role: str


@dataclass(frozen=True)
class StudyConfig:
    project: ProjectCfg
    seed: int
    sample: SampleCfg
    split: SplitCfg
    returns: ReturnsCfg
    frequencies: tuple[str, ...]
    weekly_anchor: str
    rolling: RollingCfg
    leadlag: LeadLagCfg
    bootstrap: BootstrapCfg
    regimes: RegimesCfg
    shock_study: MappingProxyType[str, Any]
    hedge: MappingProxyType[str, Any]
    downside_model: MappingProxyType[str, Any]
    series: MappingProxyType[str, SeriesCfg]
    source_path: Path = field(compare=False)
    # Optional protocol blocks added in P03 (CR-P03-02); empty mapping when absent.
    anomaly: MappingProxyType[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    shock_type: MappingProxyType[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    robustness: MappingProxyType[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    descriptive: MappingProxyType[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def series_ids(self, role: str | None = None) -> tuple[str, ...]:
        return tuple(k for k, s in self.series.items() if role is None or s.role == role)


# ---------------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------------


def _req(d: dict[str, Any], key: str, where: str) -> Any:
    if not isinstance(d, dict) or key not in d:
        raise ConfigError(f"missing key '{where}.{key}'" if where else f"missing key '{key}'")
    return d[key]


def _date(v: Any, where: str) -> dt.date:
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if isinstance(v, str):
        try:
            return dt.date.fromisoformat(v)
        except ValueError as e:
            raise ConfigError(f"{where}: not an ISO date: {v!r}") from e
    raise ConfigError(f"{where}: expected a date, got {type(v).__name__}")


def _int(v: Any, where: str, minimum: int | None = None) -> int:
    if isinstance(v, bool) or not isinstance(v, int):
        raise ConfigError(f"{where}: expected an integer, got {v!r}")
    if minimum is not None and v < minimum:
        raise ConfigError(f"{where}: must be >= {minimum}, got {v}")
    return v


def _float(v: Any, where: str, lo: float | None = None, hi: float | None = None) -> float:
    if isinstance(v, bool) or not isinstance(v, int | float):
        raise ConfigError(f"{where}: expected a number, got {v!r}")
    f = float(v)
    if lo is not None and f < lo:
        raise ConfigError(f"{where}: must be >= {lo}, got {f}")
    if hi is not None and f > hi:
        raise ConfigError(f"{where}: must be <= {hi}, got {f}")
    return f


def _str(v: Any, where: str) -> str:
    if not isinstance(v, str) or not v.strip():
        raise ConfigError(f"{where}: expected a non-empty string, got {v!r}")
    return v


def _freeze(obj: Any) -> Any:
    if isinstance(obj, dict):
        return MappingProxyType({k: _freeze(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return tuple(_freeze(v) for v in obj)
    return obj


def _series(raw: dict[str, Any]) -> dict[str, SeriesCfg]:
    out: dict[str, SeriesCfg] = {}

    def add(sid: str, spec: dict[str, Any]) -> None:
        where = f"series.{sid}"
        if sid in out:
            raise ConfigError(f"{where}: duplicate series id")
        out[sid] = SeriesCfg(
            id=sid,
            unit=_str(_req(spec, "unit", where), f"{where}.unit"),
            source=_str(_req(spec, "source", where), f"{where}.source"),
            timestamp=_str(_req(spec, "timestamp", where), f"{where}.timestamp"),
            sign=_str(_req(spec, "sign", where), f"{where}.sign"),
            role=_str(_req(spec, "role", where), f"{where}.role"),
        )

    for sid, spec in raw.items():
        if sid == "controls":
            for cid, cspec in spec.items():
                add(cid, cspec)
        else:
            add(sid, spec)
    return out


# ---------------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------------


def read_raw(path: Path | None = None) -> dict[str, Any]:
    p = path or paths.STUDY_YAML
    with p.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ConfigError(f"{p}: top level must be a mapping")
    return data


def parse_config(raw: dict[str, Any], source_path: Path) -> StudyConfig:
    """Validate a parsed study.yaml mapping and build the frozen config."""
    pr = _req(raw, "project", "")
    project = ProjectCfg(
        name=_str(_req(pr, "name", "project"), "project.name"),
        timezone=_str(_req(pr, "timezone", "project"), "project.timezone"),
    )
    seed = _int(_req(raw, "seed", ""), "seed", minimum=0)

    sm = _req(raw, "sample", "")
    cutoff_raw = _req(sm, "analytical_cutoff", "sample")
    cutoff: dt.date | Literal["auto"] = (
        "auto" if cutoff_raw == "auto" else _date(cutoff_raw, "sample.analytical_cutoff")
    )
    sample = SampleCfg(
        download_start=_date(_req(sm, "download_start", "sample"), "sample.download_start"),
        seed_level_date=_date(_req(sm, "seed_level_date", "sample"), "sample.seed_level_date"),
        analysis_start=_date(_req(sm, "analysis_start", "sample"), "sample.analysis_start"),
        analytical_cutoff=cutoff,
    )
    sp = _req(raw, "split", "")
    split = SplitCfg(
        dev_end=_date(_req(sp, "dev_end", "split"), "split.dev_end"),
        holdout_start=_date(_req(sp, "holdout_start", "split"), "split.holdout_start"),
    )

    # Date ordering rules.
    if not sample.download_start <= sample.seed_level_date < sample.analysis_start:
        raise ConfigError(
            "sample dates out of order: need download_start <= seed_level_date < analysis_start"
        )
    if not sample.analysis_start < split.dev_end < split.holdout_start:
        raise ConfigError("split out of order: need analysis_start < dev_end < holdout_start")
    if (split.holdout_start - split.dev_end).days != 1:
        raise ConfigError("split: holdout_start must be the day after dev_end")
    if cutoff != "auto" and cutoff <= split.holdout_start:
        raise ConfigError("sample.analytical_cutoff must fall after split.holdout_start")

    rt = _req(raw, "returns", "")
    rtype = _str(_req(rt, "type", "returns"), "returns.type")
    if rtype not in ALLOWED_RETURN_TYPES:
        raise ConfigError(f"returns.type must be one of {ALLOWED_RETURN_TYPES}")
    returns = ReturnsCfg(
        type=rtype, scale=_float(_req(rt, "scale", "returns"), "returns.scale", lo=1)
    )

    freqs = _req(raw, "frequencies", "")
    if not isinstance(freqs, list) or not freqs:
        raise ConfigError("frequencies: expected a non-empty list")
    for f in freqs:
        if f not in ALLOWED_FREQUENCIES:
            raise ConfigError(f"frequencies: unknown frequency {f!r}")

    ro = _req(raw, "rolling", "")
    wins = _req(ro, "windows", "rolling")
    if not isinstance(wins, list) or not wins:
        raise ConfigError("rolling.windows: expected a non-empty list")
    rolling = RollingCfg(
        windows=tuple(_int(w, "rolling.windows[]", minimum=2) for w in wins),
        min_obs_fraction=_float(
            _req(ro, "min_obs_fraction", "rolling"), "rolling.min_obs_fraction", lo=0.0, hi=1.0
        ),
    )
    leadlag = LeadLagCfg(
        max_lag=_int(_req(_req(raw, "leadlag", ""), "max_lag", "leadlag"), "leadlag.max_lag", 1)
    )
    bs = _req(raw, "bootstrap", "")
    bl = _req(bs, "block_length", "bootstrap")
    bootstrap = BootstrapCfg(
        method=_str(_req(bs, "method", "bootstrap"), "bootstrap.method"),
        reps=_int(_req(bs, "reps", "bootstrap"), "bootstrap.reps", minimum=1),
        block_length=bl if isinstance(bl, str) else _int(bl, "bootstrap.block_length", 1),
        ci=_float(_req(bs, "ci", "bootstrap"), "bootstrap.ci", lo=0.5, hi=0.999),
    )
    rg = _req(raw, "regimes", "")
    regimes = RegimesCfg(
        oil_trend_window=_int(
            _req(rg, "oil_trend_window", "regimes"), "regimes.oil_trend_window", 2
        ),
        fx_trend_window=_int(_req(rg, "fx_trend_window", "regimes"), "regimes.fx_trend_window", 2),
        vol_window=_int(_req(rg, "vol_window", "regimes"), "regimes.vol_window", 2),
        vol_threshold=_str(_req(rg, "vol_threshold", "regimes"), "regimes.vol_threshold"),
        vol_index=_str(_req(rg, "vol_index", "regimes"), "regimes.vol_index"),
    )
    for block in ("shock_study", "hedge", "downside_model"):
        if not isinstance(_req(raw, block, ""), dict):
            raise ConfigError(f"{block}: expected a mapping")

    optional: dict[str, Any] = {}
    for block in ("anomaly", "shock_type", "robustness", "descriptive"):
        v = raw.get(block, {})
        if not isinstance(v, dict):
            raise ConfigError(f"{block}: expected a mapping")
        optional[block] = _freeze(v)

    series = _series(_req(raw, "series", ""))
    for core in ("brent_usd", "usdinr", "brent_inr", "n50_tri", "n500_tri"):
        if core not in series:
            raise ConfigError(f"series: required series {core!r} missing")

    return StudyConfig(
        project=project,
        seed=seed,
        sample=sample,
        split=split,
        returns=returns,
        frequencies=tuple(freqs),
        weekly_anchor=_str(_req(raw, "weekly_anchor", ""), "weekly_anchor"),
        rolling=rolling,
        leadlag=leadlag,
        bootstrap=bootstrap,
        regimes=regimes,
        shock_study=_freeze(raw["shock_study"]),
        hedge=_freeze(raw["hedge"]),
        downside_model=_freeze(raw["downside_model"]),
        series=MappingProxyType(series),
        source_path=source_path,
        **optional,
    )


def load_config(path: Path | None = None) -> StudyConfig:
    p = path or paths.STUDY_YAML
    return parse_config(read_raw(p), p)


def resolve_cutoff(cfg: StudyConfig | None = None, cutoffs_path: Path | None = None) -> dt.date:
    """The analytical cutoff: the study.yaml date, or ``cutoffs.json`` when it is ``auto``.

    ``build/results/cutoffs.json`` is generated by ``crn align`` (min native
    latest date over the core series, D-031); it is never hand-edited.
    """
    import json

    c = cfg or load_config()
    if c.sample.analytical_cutoff != "auto":
        return c.sample.analytical_cutoff
    p = cutoffs_path or paths.CUTOFFS_JSON
    if not p.exists():
        raise ConfigError(f"analytical_cutoff is 'auto' but {p} does not exist; run `crn align`")
    with p.open(encoding="utf-8") as fh:
        raw = json.load(fh)
    cutoff = _date(_req(raw, "analytical_cutoff", "cutoffs.json"), "cutoffs.json.analytical_cutoff")
    if cutoff <= c.split.holdout_start:
        raise ConfigError("cutoffs.json analytical_cutoff must fall after split.holdout_start")
    return cutoff


def canonical_yaml(path: Path | None = None) -> str:
    """Canonical text form of study.yaml: parsed, keys sorted, comments dropped."""
    return yaml.safe_dump(
        read_raw(path), sort_keys=True, default_flow_style=False, allow_unicode=True
    )


def config_hash(path: Path | None = None) -> str:
    return hashlib.sha256(canonical_yaml(path).encode("utf-8")).hexdigest()
