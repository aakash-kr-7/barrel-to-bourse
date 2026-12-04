from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd
import pytest

from crn.config import load_config
from crn.facts import Fact, build_fact
from crn.stats._base import Estimate


class AnalysisInputs:
    def __init__(self, root: Path) -> None:
        self.root = root
        config = load_config()
        self.cfg = replace(
            config,
            rolling=replace(config.rolling, windows=(5, 10)),
            bootstrap=replace(config.bootstrap, reps=40),
            descriptive=MappingProxyType(
                {**config.descriptive, "oos_min_train": 32, "rolling_beta_window": 12}
            ),
        )
        rng = np.random.default_rng(config.seed)
        self.frames: dict[str, pd.DataFrame] = {}
        for freq, periods, step in (
            ("daily", 80, "B"),
            ("weekly", 48, "W-FRI"),
            ("monthly", 24, "ME"),
            ("annual_fy", 10, "YE-MAR"),
            ("annual_cy", 9, "YE"),
        ):
            oil, fx, common_noise, basis_noise = rng.standard_normal((4, periods))
            self.frames[freq] = pd.DataFrame(
                {
                    "r_brent_usd": oil,
                    "r_usdinr": fx / 3,
                    "r_brent_inr": oil + fx / 3,
                    "r_n50_tri": 0.3 * oil + 0.6 * fx / 3 + common_noise,
                    "r_n500_tri": 0.5 * oil + 0.2 * fx / 3 + common_noise + 0.1 * basis_noise,
                },
                index=pd.date_range("2017-01-02", periods=periods, freq=step, name="date"),
            )
        self.facts: dict[str, Fact] = {}

    def frame(self, freq: str = "daily", *, warmup: bool = False) -> pd.DataFrame:
        return self.frames[freq]

    def write(self, rel: str, frame: pd.DataFrame) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(path, index=False)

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
    ) -> str:
        lo = hi = None
        value = estimate
        if isinstance(estimate, Estimate):
            value, n, method = estimate.point, estimate.n, estimate.method
            if np.isfinite([estimate.ci_lo, estimate.ci_hi]).all():
                lo, hi = estimate.ci_lo, estimate.ci_hi
        self.facts[fid] = build_fact(
            fid,
            value,
            source_table=source,
            notes=notes,
            kind=kind,
            unit=unit,
            method=method,
            n=n,
            ci_low=lo,
            ci_high=hi,
            pass_id="P05",
        )
        return fid


def test_q4_uses_paired_rows_for_both_equities(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from crn.analysis import q4

    ctx = AnalysisInputs(tmp_path)
    daily = ctx.frame()
    daily.loc[daily.index[2], "r_n50_tri"] = np.nan
    daily.loc[daily.index[8], "r_n500_tri"] = np.nan
    monkeypatch.setattr(q4, "_write_sector_weights", lambda _: None)
    q4.run(ctx)

    rows = pd.read_parquet(tmp_path / "q4/betas.parquet")
    paired = rows.query("freq == 'daily' and factor == 'brent_usd'").set_index("y")
    assert set(paired.n) == {78}
    diff = ctx.facts["q4.beta_diff.daily.n500_minus_n50.brent_usd"]
    assert diff.value == pytest.approx(paired.beta.n500 - paired.beta.n50)
    assert diff.value == pytest.approx(paired.beta.spread)
    assert diff.ci_low is not None and diff.ci_high is not None
    assert set(pd.read_parquet(tmp_path / "q4/spread_corr.parquet").freq) == set(ctx.frames)


def test_sector_parser_can_represent_a_missing_published_sector() -> None:
    from crn.analysis.q4 import _sector_weights_from_text

    text = (
        "November 30, 2026\nSector Representation\nSector Weight(%)\n"
        "Financial Services 39.18 Correlation (NIFTY 50) 1.00 1.00 1.00\n"
        "Capital Goods 1.22 Larsen & Toubro Ltd. 4.07\n"
        "## Based on Price Return Index.\nChemicals 8.99"
    )
    assert _sector_weights_from_text(text) == {"Financial Services": 39.18, "Capital Goods": 1.22}


def test_q5_fits_only_on_common_rows_and_marks_unavailable_monthly_oos(tmp_path: Path) -> None:
    from crn.analysis import q5

    ctx = AnalysisInputs(tmp_path)
    daily = ctx.frame()
    daily.loc[daily.index[2], "r_brent_inr"] = np.nan
    q5.run(ctx)

    models = pd.read_parquet(tmp_path / "q5/models.parquet")
    n500 = models.query("freq == 'daily' and y == 'n500'")
    assert set(n500.n) == {79}
    assert n500.spec.nunique() == 4
    assert ctx.facts["q5.beta.daily.n500_tri.usdinr_two_factor"].ci_low is not None
    assert ctx.facts["q5.wald_p.monthly.n500_tri.two_factor"].n == 24
    oos = pd.read_parquet(tmp_path / "q5/oos_r2.parquet")
    assert oos.query("freq == 'monthly'").value.isna().all()
    assert set(oos.query("freq == 'monthly'").status) == {"insufficient_training_rows"}
    assert (oos.query("freq == 'daily'").n > 0).all()


def test_weekly_q5_regime_is_fixed_before_the_period_returns() -> None:
    from crn.analysis.q5 import _period_flags

    daily = pd.date_range("2023-01-02", periods=10, freq="B").as_unit("ms")
    flags = pd.DataFrame({"vol": [np.nan, 0, 0, 0, 0, 1, 0, 0, 0, 0]}, index=daily)
    weekly = pd.DatetimeIndex(["2023-01-06", "2023-01-13"])
    base_dates = pd.DatetimeIndex(["2022-12-30", "2023-01-06"]).as_unit("us")
    grouped = _period_flags(flags, weekly, base_dates)
    assert pd.isna(grouped.loc[weekly[0], "vol"])
    assert grouped.loc[weekly[1], "vol"] == 1
