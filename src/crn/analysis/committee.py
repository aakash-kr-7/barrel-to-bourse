"""Reproduce the v2 committee exhibits from the existing compiled study panel."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from crn import paths
from crn.config import load_config
from crn.stats.bootstrap import pw_block_length, stationary_indices

SERIES = ("r_brent_usd", "r_usdinr", "r_n500_tri", "r_n50_tri")
SOURCE_COLUMNS = tuple(f"src_{series[2:]}" for series in SERIES)
PAIRS = {
    "oil_fx": (0, 1),
    "oil_n500": (0, 2),
    "fx_n500": (1, 2),
    "oil_n50": (0, 3),
    "fx_n50": (1, 3),
}
WINDOW = 20
EXHIBIT_PATH = paths.DASHBOARD_DATA_DIR / "committee.json"


def _dates(index: pd.Index) -> dict:
    return {
        "first": index.min().date().isoformat(),
        "last": index.max().date().isoformat(),
        "n": len(index),
    }


def _estimate(point: float, draws: np.ndarray, level: float) -> dict:
    lo, hi = np.quantile(draws, [(1 - level) / 2, (1 + level) / 2])
    return {"r": float(point), "lo": float(lo), "hi": float(hi)}


def _sample(
    segments: list[pd.DataFrame],
    pairs: dict[str, tuple[int, int]],
    rng: np.random.Generator,
    reps: int,
    level: float,
    minimum: int,
) -> tuple[dict, dict[str, np.ndarray]]:
    values = [segment.to_numpy(dtype=float) for segment in segments]
    rows = np.concatenate(values)
    point = np.corrcoef(rows, rowvar=False)
    mean, std = rows.mean(axis=0), rows.std(axis=0)
    # Select one block length per segment across the Pearson influence series.
    blocks = []
    for value in values:
        z = (value - mean) / std
        blocks.append(
            pw_block_length(
                *(
                    z[:, i] * z[:, j] - point[i, j] * (z[:, i] ** 2 + z[:, j] ** 2) / 2
                    for i, j in pairs.values()
                ),
                minimum=minimum,
            )
        )
    draws = {key: np.empty(reps) for key in pairs}
    for start in range(0, reps, 250):
        stop = min(start + 250, reps)
        resample = np.concatenate(
            [
                v[stationary_indices(len(v), b, stop - start, rng)]
                for v, b in zip(values, blocks, strict=True)
            ],
            axis=1,
        )
        resample -= resample.mean(axis=1, keepdims=True)
        norms = np.linalg.norm(resample, axis=1)
        for key, (i, j) in pairs.items():
            numerator = (resample[:, :, i] * resample[:, :, j]).sum(axis=1)
            draws[key][start:stop] = numerator / (norms[:, i] * norms[:, j])
    return {
        **_dates(pd.concat(segments).index),
        "segments": [
            {**_dates(segment.index), "mean_block": block}
            for segment, block in zip(segments, blocks, strict=True)
        ],
        "pairs": {key: _estimate(point[i, j], draws[key], level) for key, (i, j) in pairs.items()},
    }, draws


def build(panel: pd.DataFrame, cutoff: str) -> dict:
    config = load_config()
    rng = np.random.default_rng(config.seed)
    reps, level = config.bootstrap.reps, config.bootstrap.ci
    panel = panel.set_index("date").sort_index()
    study = panel.loc[config.sample.analysis_start.isoformat() : cutoff]
    returns = study[list(SERIES)].replace([np.inf, -np.inf], np.nan)
    assert study.index.is_unique and study["in_sample"].all()
    assert study.index.max().date().isoformat() == cutoff
    samples = {
        "full": returns,
        "recent": returns.loc[config.split.holdout_start.isoformat() :],
        "2024_25": returns.loc["2024":"2025"],
        "2026": returns.loc["2026"],
    }
    returns_by_period, draws_by_period = {}, {}
    for key, sample in samples.items():
        returns_by_period[key], draws_by_period[key] = _sample(
            [sample.dropna()], PAIRS, rng, reps, level, minimum=5
        )

    # Compute windows before filtering. Dropping 2020 returns first would bridge the gap.
    cols = [SERIES[i] for i in (0, 2, 3)]
    rolling = returns[cols].rolling(WINDOW, min_periods=WINDOW).std(ddof=1).dropna()
    has_2020 = pd.Series(returns.index.year == 2020, index=returns.index).rolling(WINDOW).sum()
    eligible = rolling.loc[has_2020.reindex(rolling.index).eq(0)]
    pre = eligible.loc[:"2019"]
    post = eligible.loc["2021":]
    vol_samples = {"full": [rolling], "recent": [rolling.loc["2024":]], "ex_2020": [pre, post]}
    vol_pairs = {"oil_n500": (0, 1), "oil_n50": (0, 2)}
    volatility = {
        key: _sample(segments, vol_pairs, rng, reps, level, minimum=WINDOW)[0]
        for key, segments in vol_samples.items()
    }
    changes = {
        key: _estimate(
            returns_by_period["2026"]["pairs"][key]["r"]
            - returns_by_period["2024_25"]["pairs"][key]["r"],
            draws_by_period["2026"][key] - draws_by_period["2024_25"][key],
            level,
        )
        for key in PAIRS
    }
    excluded = rolling.index.difference(eligible.index)
    assert len(excluded) == len(returns.loc["2020"]) + WINDOW - 1
    previous = returns_by_period["2024_25"]["pairs"]["fx_n500"]["r"]
    current = returns_by_period["2026"]["pairs"]["fx_n500"]["r"]
    vol_full = volatility["full"]["pairs"]["oil_n500"]["r"]
    vol_ex = volatility["ex_2020"]["pairs"]["oil_n500"]["r"]
    vol_recent = volatility["recent"]["pairs"]["oil_n500"]["r"]
    return {
        "cutoff": cutoff,
        "bootstrap": {"seed": config.seed, "reps": reps, "level": level},
        "daily": returns_by_period,
        "change_2026_vs_2024_25": changes,
        "volatility": volatility,
        "volatility_window": WINDOW,
        "excluded_volatility_endpoints": _dates(excluded),
        "usable_return_dates": [d.date().isoformat() for d in returns.dropna().index],
        "headline": (
            f"The Nifty 500 tended to fall when the rupee weakened in 2026 "
            f"(daily correlation {current:.2f})."
        ).replace("-", "−"),
        "period_note": (
            f"The correlation was {previous:.2f} in 2024–25. "
            "The interval for the change includes zero, so a lasting shift is uncertain. "
            "Nifty 50 shows the same broad pattern."
        ).replace("-", "−"),
        "timing_note": (
            "USD/INR rises when the rupee weakens. FX fixing, NSE close and Brent assessment "
            "occur at different times. Same-date correlations describe co-movement and "
            "cannot establish a lead or a cause."
        ),
        "action": (
            "Keep the equity allocation in place. Watch USD/INR alongside equity exposure, "
            "check Brent as its price becomes available, and review exposure at the next meeting "
            "if an existing alert fires. The frozen shock, hedge and downside-model tests "
            "did not support a mechanical hedge or rebalance."
        ),
        "volatility_note": (
            f"Brent and Nifty 500 volatility correlated {vol_full:.2f} over the full study "
            f"and {vol_ex:.2f} after the exclusion, a drop of {vol_full - vol_ex:.2f}. "
            "The exclusion removes every window touching 2020, including early 2021 windows. "
            f"It was {vol_recent:.2f} in 2024–26, with an interval spanning zero."
        ),
        "volatility_method": (
            "Exploratory. Each point is the sample standard deviation of the latest 20 "
            "aligned daily returns, including the endpoint. Windows are dated by their endpoint. "
            "Block resampling accounts for the overlap."
        ),
    }


def main() -> None:
    parquet = paths.FINAL_DIR / "dataset_daily.parquet"
    source = parquet if parquet.exists() else paths.FINAL_DIR / "dataset_daily.csv"
    panel = (
        pd.read_parquet(source) if parquet.exists() else pd.read_csv(source, parse_dates=["date"])
    )
    # The panel ends on the frozen common-date cutoff, also recorded in cutoffs.json.
    cutoff = panel["date"].max().date().isoformat()
    if paths.CUTOFFS_JSON.exists():
        cutoff = json.loads(paths.CUTOFFS_JSON.read_text(encoding="utf-8"))["analytical_cutoff"]
    result = build(panel, cutoff)
    # A return uses today's levels and the preceding aligned observation, including the seed.
    provenance = panel.loc[
        panel["date"].between(str(load_config().sample.seed_level_date), cutoff),
        list(SOURCE_COLUMNS),
    ]
    files = {ref.rsplit("#", 1)[0] for ref in provenance.to_numpy().ravel()}
    manifest = pd.read_csv(paths.RAW_MANIFEST_CSV)
    records = manifest.loc[manifest["source_file"].isin(files)].drop_duplicates("source_file")
    assert set(records["source_file"]) == files
    result["source"] = {
        "panel": source.relative_to(paths.ROOT).as_posix(),
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "manifest": paths.RAW_MANIFEST_CSV.relative_to(paths.ROOT).as_posix(),
        "manifest_sha256": hashlib.sha256(paths.RAW_MANIFEST_CSV.read_bytes()).hexdigest(),
        "records": records[
            ["series_id", "publisher", "url", "retrieved_at_utc", "sha256", "source_file"]
        ].to_dict("records"),
    }
    path: Path = EXHIBIT_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
