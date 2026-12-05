"""Build the real dashboard data bundle described by dashboard/CONTRACT.md."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import shutil
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from crn import facts, gitinfo, paths
from crn.align.resample import resample
from crn.analysis.common import FX_SIGN, SERIES, Analysis, short, write_json
from crn.config import load_config
from crn.logging_utils import now_ist_iso
from crn.stats import corr, leadlag, regress, rolling

Record = dict[str, Any]
LEVELS = (*SERIES, "n50_pri", "n500_pri")
RETURN_SOURCE = "data/final/dataset_daily.parquet"
FLAGS_SOURCE = "build/results/regimes/flags.parquet"
SHOCK_UNAVAILABLE = "Daily shock-type data is unavailable. See Regimes for bucket-level results."
LABELS = {
    "brent_usd": "Brent (USD)",
    "brent_inr": "Brent (INR)",
    "usdinr": "USD/INR",
    "n50_tri": "Nifty 50 TRI",
    "n500_tri": "Nifty 500 TRI",
    "n50_pri": "Nifty 50 PRI",
    "n500_pri": "Nifty 500 PRI",
    "usd_broad": "US broad dollar",
    "usdinr_fred": "USD/INR (New York noon)",
}


def _wrap(
    name: str,
    sources: Iterable[str],
    /,
    *,
    notes: str | None = None,
    placeholder: bool = False,
    **payload: Any,
) -> Record:
    return {
        "_meta": {
            "schema": f"{name}/1",
            "source_tables": list(sources),
            "placeholder": placeholder,
            "fixture": False,
            "notes": notes,
        },
        **payload,
    }


def clean(value: Any) -> Any:
    """Keep the schema JSON-native and represent missing numbers as null."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple | np.ndarray):
        return [clean(v) for v in value]
    if value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    return value


def _select(row: Record, fields: str) -> Record:
    return {field: row[field] for field in fields.split()}


def _dates(index: Any) -> list[str]:
    return pd.DatetimeIndex(index).strftime("%Y-%m-%d").tolist()


def daily_payload(d: pd.DataFrame, flags: pd.DataFrame) -> Record:
    """Map the signed-off rows with explicit masking of non-publishable daily labels."""
    public = flags.reindex(d.index)
    core = {f"r_{short(s)}": d[f"r_{s}"].tolist() for s in SERIES}
    if not np.isfinite(np.array(list(core.values()), dtype=float)).all():
        raise ValueError("daily export requires gap-free core return columns")
    for y in ("n50", "n500"):
        for component in ("overnight", "intraday"):
            key = f"r_{y}_{component}"
            core[key] = d[key].where(d[f"{y}_open_valid"]).tolist()
    out = _wrap(
        "returns_daily",
        [RETURN_SOURCE, FLAGS_SOURCE],
        notes=f"{SHOCK_UNAVAILABLE} {FX_SIGN}",
        unit="log return x 100",
        dates=_dates(d.index),
        columns={
            **core,
            **{f"regime_{k}": public[k].tolist() for k in ("oil_trend", "fx_trend", "vol")},
            "regime_shock_type": [None] * len(d),
        },
    )
    return clean(out)


def estimate_record(fact: facts.Fact | None, **fallback: Any) -> Record:
    """Use the fact fields for reading numbers and a source-table fallback for chart data."""
    if fact is None:
        return {k: fallback.get(k) for k in ("value", "ci_lo", "ci_hi", "n")} | {"fact_id": None}
    return {
        "value": fact.value,
        "ci_lo": fact.ci_low,
        "ci_hi": fact.ci_high,
        "n": fact.n,
        "fact_id": fact.id,
    }


class DashboardData:
    """Sources and mechanical mappings for one export."""

    def __init__(self, ctx: Analysis) -> None:
        self.ctx = ctx
        self.store = facts.FactStore.load(ctx.facts_path)
        self.daily = ctx.frame()
        self.cutoffs = self.read_json(ctx.results_dir / "cutoffs.json")
        self.cutoff = dt.date.fromisoformat(self.cutoffs["analytical_cutoff"])
        self.dates = _dates(self.daily.index)

    @staticmethod
    def read_json(path: Path) -> Any:
        """Read a produced JSON artifact."""
        return json.loads(path.read_text(encoding="utf-8"))

    def table(self, relative: str) -> pd.DataFrame:
        """Read a tidy table without guessing missing analysis inputs."""
        return pd.read_parquet(self.ctx.results_dir / relative)

    def fact(self, fid: str | None) -> facts.Fact | None:
        """Resolve a nullable fact reference."""
        if not fid or pd.isna(fid):
            return None
        return self.store.fact(fid)

    def est(self, fid: str | None = None, **fallback: Any) -> Record:
        """Build the common estimate object."""
        return estimate_record(self.fact(fid), **fallback)

    def optional_est(self, fid: str, **fallback: Any) -> Record:
        """Use a fact if a parallel producer has supplied it."""
        return self.est(fid if fid in self.store else None, **fallback)

    def blob(self, name: str, tables: str, /, **kw: Any) -> Record:
        """Attach table provenance to a result payload."""
        return _wrap(name, [f"build/results/{t}" for t in tables.split()], **kw)

    def daily_and_levels(self) -> tuple[Record, Record, pd.DataFrame]:
        """Map daily series and add their one required seed levels row."""
        flags = self.table("regimes/flags.parquet")
        flags["date"] = pd.to_datetime(flags["date"])
        returns = daily_payload(self.daily, flags.set_index("date", verify_integrity=True))
        all_rows = self.ctx.frame(warmup=True)
        seed_date = pd.Timestamp(self.ctx.cfg.sample.seed_level_date)
        levels = all_rows.loc[[seed_date, *self.daily.index], list(LEVELS)]
        level_payload = _wrap(
            "levels_daily",
            [RETURN_SOURCE],
            notes=FX_SIGN,
            dates=_dates(levels.index),
            columns={s: levels[s].tolist() for s in LEVELS},
            units={s: self.ctx.cfg.series[s].unit for s in LEVELS},
        )
        return returns, level_payload, levels

    def _annual_notice(self, frequency: str, n: int) -> str:
        fact = self.store.fact(f"q1.r_crit.{frequency}.all.pearson")
        return f"n = {n} years; |r| must exceed {float(fact.value):.2f} to be significant at 5%"

    def q1(self) -> Record:
        """Combine Fisher, bootstrap and rank correlation rows into unique heatmap cells."""
        source = "q1/corr_long.parquet"
        tables = self.table(source)
        frequencies = {}
        for freq, frame in tables.groupby("frequency", sort=False):
            cells = []
            for (_, _), group in frame.groupby(["x", "y"], sort=False):
                p = group.loc[(group["method"] == "pearson") & (group["ci_method"] == "fisher")]
                if p.empty:
                    continue
                primary = p.iloc[0].to_dict()
                boot = group.loc[
                    (group["method"] == "pearson") & (group["ci_method"] == "bootstrap")
                ]
                boot_ci = boot[["ci_lo", "ci_hi"]].iloc[0].tolist() if len(boot) else [None, None]
                spearman = group.loc[group["method"] == "spearman", "r"].iloc[0]
                cells.append(
                    {
                        **_select(primary, "x y r ci_lo ci_hi ci_method n sig fact_id"),
                        "boot_lo": boot_ci[0],
                        "boot_hi": boot_ci[1],
                        "spearman": spearman,
                    }
                )
            annual = bool(frame["low_power"].iloc[0])
            n = int(frame["n"].iloc[0])
            frequencies[freq] = {
                "n_periods": n,
                "low_power": annual,
                "r_crit": frame["r_crit"].iloc[0] if annual else None,
                "caveat": self._annual_notice(freq, n) if annual else None,
                "cells": cells,
            }
        return self.blob(
            "q1_corr",
            source,
            notes=FX_SIGN,
            series=[short(s) for s in SERIES],
            frequencies=frequencies,
        )

    def bands(self, relative: str, by: list[str], point: str) -> list[Record]:
        """Pivot a dated band table without changing its date grid."""
        table = self.table(relative)
        table["date"] = pd.to_datetime(table["date"])
        series = []
        for keys, rows in table.groupby(by, sort=False):
            if not isinstance(keys, tuple):
                keys = (keys,)
            values = rows.set_index("date", verify_integrity=True).reindex(self.daily.index)
            series.append(
                dict(zip(by, keys, strict=True))
                | {k: values[k].round(6).tolist() for k in (point, "lo", "hi")}
            )
        return series

    def q2(self) -> dict[str, Record]:
        """Map rolling bands, signed-off KPIs and detected anomaly periods."""
        roll = "q2/rolling.parquet"
        kpi = "q2/kpi_corr60.parquet"
        anomaly = "q2/anomalies.parquet"
        kpis = []
        for pair, group in self.table(kpi).groupby("pair", sort=False):
            kpis.append(
                {"pair": pair, "window": 60, "latest_date": self.dates[-1]}
                | {
                    row["metric"]: self.est(row["fact_id"])
                    for row in group.to_dict("records")
                    if row["metric"] != "share_negative"
                }
            )
        return {
            "q2_rolling": self.blob(
                "q2_rolling",
                roll,
                notes=FX_SIGN,
                dates=self.dates,
                series=self.bands(roll, ["pair", "window"], "rho"),
            ),
            "q2_kpi": self.blob("q2_kpi", kpi, notes=FX_SIGN, pairs=kpis),
            "q2_anomalies": self.blob(
                "q2_anomalies",
                anomaly,
                threshold=self.store.get("protocol.anomaly_threshold.daily.rolling60.pooled"),
                false_alarm_rate=self.store.get(
                    "protocol.anomaly_false_alarm_rate.daily.rolling60.target"
                ),
                anomalies=[
                    _select(
                        row,
                        "anomaly_id pair window start end peak_date "
                        "peak_value reference_mean z_score",
                    )
                    for row in self.table(anomaly).to_dict("records")
                ],
            ),
        }

    def q3(self) -> dict[str, Record]:
        """Map the lag families and timing-decomposition coefficient rows."""
        lag, tz = "q3/leadlag.parquet", "q3/tz_split.parquet"
        curves = []
        for key, rs in self.table(lag).groupby(["x", "y", "freq", "y_return"], sort=False):
            rs = rs.sort_values("k")
            x, y, freq, variant = key
            curves.append(
                {
                    "x": x,
                    "y": y,
                    "freq": freq,
                    "y_return": variant,
                    "k": rs["k"].tolist(),
                    "n": rs["n"].tolist(),
                    "rho": rs["rho"].tolist(),
                    "pw_lo": rs["band_pointwise_lo"].tolist(),
                    "pw_hi": rs["band_pointwise_hi"].tolist(),
                    "maxstat_band": rs["band_maxstat"].iloc[0],
                    "fact_ids": {
                        str(r["k"]): r["fact_id"]
                        for r in rs.to_dict("records")
                        if r["k"] in (-1, 0, 1)
                    },
                }
            )
        timing = []
        for row in self.table(tz).to_dict("records"):
            timing.append(
                _select(row, "test y component x timing beta se n r2 fact_id")
                | {
                    "ci_lo": row["lo"],
                    "ci_hi": row["hi"],
                }
            )
        return {
            "q3_leadlag": self.blob("q3_leadlag", lag, notes=FX_SIGN, curves=curves),
            "q3_tz_split": self.blob("q3_tz_split", tz, notes=FX_SIGN, rows=timing),
        }

    def q4(self) -> Record:
        """Map the spread, rolling coefficient bands and publisher sector context."""
        betas = "q4/betas.parquet"
        boot = "q4/spread_diff_boot.parquet"
        cor = "q4/spread_corr.parquet"
        rolling_b = "q4/rolling_spread_betas.parquet"
        sector = "q4/sector_weights.parquet"
        weights = self.table(sector)
        grouped = [
            {"sector": label}
            | {row["y"]: self.est(row["fact_id"]) for row in part.to_dict("records")}
            for label, part in weights.groupby("sector", sort=False)
        ]
        return self.blob(
            "q4_spread",
            f"{betas} {boot} {cor} {rolling_b} {sector}",
            notes=FX_SIGN,
            betas=[
                _select(row, "y freq factor beta se ci_lo ci_hi n r2 fact_id")
                for row in self.table(betas).to_dict("records")
            ],
            diff_boot=[
                _select(row, "freq factor") | {"diff": self.est(row["fact_id"])}
                for row in self.table(boot).to_dict("records")
            ],
            spread_corr=[
                _select(row, "freq factor") | {"r": self.est(row["fact_id"])}
                for row in self.table(cor).to_dict("records")
            ],
            rolling={
                "window": 180,
                "dates": self.dates,
                "series": self.bands(rolling_b, ["factor"], "beta"),
            },
            sector_weights={
                "as_of": weights["as_of"].iloc[0],
                "source": "NSE Indices published factsheets [R-012]",
                "rows": grouped,
            },
        )

    def q5(self) -> dict[str, Record]:
        """Map model estimates, nested tests, the variance split and rolling bands."""
        model, test, oos = "q5/models.parquet", "q5/tests.parquet", "q5/oos_r2.parquet"
        variance, rolling_b = "q5/variance_anatomy.parquet", "q5/rolling_betas.parquet"
        full = self.table(model).query("regime == 'full'")
        oos_tab = self.table(oos).query("regime == 'full'").set_index(["y", "freq", "spec"])
        models = []
        for (y, freq, spec), rows in full.groupby(["y", "freq", "spec"], sort=False):
            first = rows.iloc[0].to_dict()
            performance = oos_tab.loc[(y, freq, spec)]
            models.append(
                _select(first, "y freq spec n")
                | {k: self.est(first[f"{k}_fact_id"]) for k in ("r2", "adj_r2", "aic", "bic")}
                | {
                    "coefs": [
                        _select(row, "term beta se ci_lo ci_hi fact_id")
                        for row in rows.to_dict("records")
                        if row["term"] != "const"
                    ],
                    "oos_r2": self.est(
                        performance["fact_id"], value=performance["value"], n=performance["n"]
                    ),
                }
            )
        tests = [
            _select(row, "y freq test df")
            | {k: self.est(row[f"{k}_fact_id"]) for k in ("stat", "p")}
            for row in self.table(test).query("regime == 'full'").to_dict("records")
        ]
        names = {
            "var_oil": "var_brent_usd",
            "var_fx": "var_usdinr",
            "var_inr": "var_brent_inr",
            "var_ratio_oil_to_fx": "var_ratio",
            "corr_inr_oil": "corr_inr_usd",
        }
        metrics = {
            names.get(row["metric"], row["metric"]): self.est(row["fact_id"])
            for row in self.table(variance).query("freq == 'daily'").to_dict("records")
            if row["metric"] != "identity_max_abs"
        }
        if abs(metrics["share_oil"]["value"] + metrics["share_fx"]["value"] - 1) >= 1e-9:
            raise ValueError("Brent-INR variance shares must sum to one [D-076]")
        return {
            "q5_models": self.blob(
                "q5_models",
                f"{model} {test} {oos}",
                models=models,
                tests=tests,
                notes=f"{FX_SIGN} Monthly OOS R² requires more training periods.",
            ),
            "q5_variance": self.blob(
                "q5_variance", variance, notes=FX_SIGN, freq="daily", **metrics
            ),
            "q5_rolling_betas": self.blob(
                "q5_rolling_betas",
                rolling_b,
                notes=FX_SIGN,
                window=int(self.ctx.cfg.descriptive["rolling_beta_window"]),
                dates=self.dates,
                series=self.bands(rolling_b, ["y", "factor"], "beta"),
            ),
        }

    def regimes(self) -> Record:
        """Export aggregate regime panels and H3/H6 summary estimates only."""
        path = "regimes/regime_stats.parquet"
        diffs, h3, h6 = ("regimes/diff_tests.parquet", "regimes/h3.parquet", "regimes/h6.parquet")
        comparison = self.table(diffs)
        state_names = {
            "oil_trend": ("Crude trend", (1, "Rising"), (-1, "Falling")),
            "fx_trend": ("Rupee trend", (1, "Weakening"), (-1, "Strengthening")),
            "vol": ("Equity volatility", (1, "High"), (0, "Low")),
            "shock_type": ("Shock-type mix", (1, "Demand"), (-1, "Supply / risk-off")),
        }
        splits = []
        for typ, group in self.table(path).groupby("split", sort=False):
            label, *states = state_names[typ]
            splits.append(
                {
                    "split": typ,
                    "label": label,
                    "states": [{"code": code, "label": name} for code, name in states],
                    "rows": [
                        _select(row, "state pair n")
                        | {k: self.est(row[f"{k}_fact_id"]) for k in ("rho", "rho_fr", "beta")}
                        for row in group.to_dict("records")
                    ],
                    "diff_tests": [
                        _select(row, "pair stat")
                        | {k: self.est(row[f"{k}_fact_id"]) for k in ("diff", "p")}
                        for row in comparison.loc[comparison["split"] == typ].to_dict("records")
                    ],
                }
            )
        demand_supply = self.table(h3).query("pair == 'brent_usd__n500'").iloc[0]
        years = self.table(h6).query("y == 'n500'").iloc[0]
        return self.blob(
            "regimes",
            f"{path} {diffs} {h3} {h6}",
            notes=(
                f"{FX_SIGN} {SHOCK_UNAVAILABLE} Calendar-window anchors: "
                f"{years['anchor_2022_date']} and {years['anchor_2026_date']} [D-084]."
            ),
            splits=splits,
            h3={"pair": demand_supply["pair"]}
            | {
                k: self.est(demand_supply[f"{k}_fact_id"])
                for k in ("rho_demand", "rho_supply", "diff")
            },
            h6={"y": years["y"]}
            | {
                f"window_{year}": {k: years[f"window_{year}_{k}"] for k in ("start", "end")}
                for year in (2022, 2026)
            }
            | {k: self.est(years[f"{k}_fact_id"]) for k in ("beta_2022", "beta_2026", "abs_diff")},
        )

    def controls(self) -> Record:
        """Export the matched-sample raw and controlled estimates."""
        src = "controls/controls.parquet"
        metrics = ("raw", "partial", "beta_raw", "beta_controlled", "survival_ratio")
        return self.blob(
            "controls",
            src,
            notes=FX_SIGN,
            rows=[
                _select(row, "pair controls") | {k: self.est(row[f"{k}_fact_id"]) for k in metrics}
                for row in self.table(src).to_dict("records")
            ],
        )

    def robustness(self) -> Record:
        """Export the comparison grid and fact-backed per-statistic counts."""
        src, summary = "robustness/robustness_matrix.parquet", "robustness/summary.parquet"
        return self.blob(
            "robustness",
            f"{src} {summary}",
            notes=FX_SIGN,
            rows=[
                _select(row, "stat_id label variant base value delta same_sign within_ci")
                for row in self.table(src).to_dict("records")
            ],
            summary=[
                _select(row, "stat_id label")
                | {k: self.est(row[f"{k}_fact_id"]) for k in ("n_variants", "n_same_sign")}
                for row in self.table(summary).to_dict("records")
            ],
        )

    def hypotheses(self) -> Record:
        """Export the registered hypothesis decisions and the IDs used to produce them."""
        src = "hypotheses.parquet"
        return self.blob(
            "hypotheses",
            src,
            notes=FX_SIGN,
            rows=[
                _select(row, "id claim status label fact_ids")
                for row in self.table(src).to_dict("records")
            ],
        )

    def data_audit(self) -> Record:
        """Map the alignment audit without copying source-level data or outlier rows."""
        cal, out, gap, dd = (
            "calendar_audit_summary.csv",
            "outlier_log.csv",
            "source_gap_explanations.csv",
            "data_dictionary.csv",
        )
        calendar = pd.read_csv(self.ctx.final_dir / cal, dtype={"year": str})
        outliers = pd.read_csv(self.ctx.final_dir / out)
        gaps = pd.read_csv(self.ctx.final_dir / gap)
        dictionary = (
            pd.read_csv(self.ctx.final_dir / dd)
            .fillna("")
            .rename(columns={"field": "column", "publisher": "source"})
        )
        counts = outliers.groupby("status").size().reset_index(name="count")
        return _wrap(
            "data_audit",
            [f"data/final/{path}" for path in (cal, out, gap, dd)],
            notes=FX_SIGN,
            calendar=calendar[["year", "union_rows", "aligned_rows", "excluded_rows"]].to_dict(
                "records"
            ),
            exclusion_reasons=[
                {"code": fid.rsplit(".", 1)[-1].upper(), "count": self.est(fid)}
                for fid in self.store.ids()
                if fid.startswith("data.calendar.excluded.daily.")
            ],
            outliers={
                "n_rows": self.est("data.outliers.rows.daily.all"),
                "n_excluded": self.est("data.outliers.excluded.daily.all"),
                "by_status": counts.to_dict("records"),
            },
            source_gaps={
                "n_explained": self.est("data.calendar.source_gaps.daily.explained"),
                "n_candidate": int(gaps["status"].eq("candidate").sum()),
            },
            identity_max_abs=self.est("data.panel.identity.daily.max_abs_residual"),
            dictionary=dictionary[
                ["file", "column", "unit", "source", "derivation", "timestamp"]
            ].to_dict("records"),
        )

    def events(self) -> Record:
        """Map the verified display set once available, otherwise provide an empty panel."""
        src = "events_display.json"
        file = self.ctx.results_dir / src
        if not file.exists():
            return self.blob(
                "events", src, placeholder=True, selection_rule="Event review pending.", events=[]
            )
        raw = self.read_json(file)
        events = []
        for row in raw["events"]:
            if row["status"] in (
                "accepted",
                "modified",
                "modified_then_accepted",
                "modified-then-accepted",
            ):
                fields = "event_id date label category source_url source_grade window_id"
                events.append(
                    _select(row, fields)
                    | {"status": "accepted" if row["status"] == "accepted" else "modified"}
                )
        return self.blob("events", src, selection_rule=raw["selection_rule"], events=events)

    def metadata(self, placeholders: list[str], raw: bytes, lock: Record | None) -> Record:
        """Record the published window, source clocks, fact hash and export status."""
        raw_sources = yaml.safe_load(paths.SOURCES_YAML.read_text(encoding="utf-8"))["series"]
        cutoff_fact = "data.analytical_cutoff.daily.core"
        native = [
            {"series": key, "label": LABELS[key], "date": value, "fact_id": fid}
            for key, value in self.cutoffs["native_latest"].items()
            if (fid := f"data.native_latest.daily.{key}") in self.store
        ]
        sources = []
        refs = {
            "brent_usd": ["R-026"],
            "usdinr": ["R-028", "R-029"],
            "n50": ["R-030"],
            "n500": ["R-030"],
        }
        for series, key in (
            ("brent_usd", "brent_usd"),
            ("usdinr", "usdinr_fbil"),
            ("n50", "n50_tri"),
            ("n500", "n500_tri"),
        ):
            entry = raw_sources[key]
            rbi = raw_sources["usdinr_rbi"] if series == "usdinr" else None
            sources.append(
                {
                    "series": series,
                    "label": LABELS.get(series, LABELS.get(key)),
                    "publisher": f"{rbi['publisher']} / {entry['publisher']}"
                    if rbi
                    else entry["publisher"],
                    "source_id": entry["native_id"],
                    "url": entry["series_page"],
                    "timestamp_note": entry["observation_clock"],
                    "unit": self.ctx.cfg.series["usdinr" if rbi else key].unit,
                    "licence_note": entry["licence"],
                    "r_ids": refs[series],
                }
            )
        sources.append(
            {
                "series": "brent_inr",
                "label": LABELS["brent_inr"],
                "publisher": "Derived",
                "source_id": "Brent-USD × USD/INR",
                "url": sources[0]["url"],
                "timestamp_note": self.ctx.cfg.series["brent_inr"].timestamp,
                "unit": self.ctx.cfg.series["brent_inr"].unit,
                "licence_note": "Inherits source restrictions.",
                "r_ids": ["R-026", "R-028", "R-029"],
            }
        )
        return _wrap(
            "meta",
            [
                "build/facts/facts.json",
                "build/facts/facts.lock.json",
                "build/results/cutoffs.json",
                "config/sources.yaml",
                "config/study.yaml",
                "LICENSING.md",
            ],
            title=self.ctx.cfg.project.name,
            data_source="real",
            watermark=None,
            frozen=lock is not None,
            facts_sha256=hashlib.sha256(raw).hexdigest(),
            facts_lock=lock,
            n_facts=len(self.store),
            build_time_ist=now_ist_iso(),
            git_commit=gitinfo.head_commit(),
            git_dirty=gitinfo.is_dirty(),
            analysis_start=self.ctx.cfg.sample.analysis_start,
            analytical_cutoff=self.cutoff,
            cutoff_fact_id=cutoff_fact,
            dev_end=self.ctx.cfg.split.dev_end,
            holdout_start=self.ctx.cfg.split.holdout_start,
            native_latest=native,
            sources=sources,
            licence_notes=[f"{row['publisher']}. {row['licence_note']}" for row in sources],
            placeholders=placeholders,
            fx_sign_phrase=FX_SIGN,
            annual_caveat=self._annual_notice("annual_fy", len(self.ctx.frame("annual_fy"))),
        )

    def parity(self, levels: pd.DataFrame) -> Record:
        """Check the emitted level grid and compute Python results for the explore engine."""
        tables = {"daily": self.daily}
        for freq in ("weekly", "monthly"):
            derived = resample(
                levels.rename_axis("date").reset_index(),
                freq,
                self.ctx.cfg.sample.analysis_start,
                self.cutoff,
                levels=SERIES,
            ).table
            derived = derived.loc[derived["in_sample"]].set_index("period_end_date")
            expected = self.ctx.frame(freq)
            cols = [f"r_{s}" for s in SERIES]
            if not derived.index.equals(expected.index):
                raise ValueError(
                    f"{freq}: dashboard level calendar disagrees with analytical calendar"
                )
            np.testing.assert_allclose(derived[cols], expected[cols], atol=1e-9, rtol=0)
            tables[freq] = derived
        start = self.ctx.cfg.sample.analysis_start.isoformat()
        end = self.cutoff.isoformat()
        holdout = self.ctx.cfg.split.holdout_start.isoformat()
        cov_a, cov_b = map(str, self.ctx.cfg.robustness["ex_covid"])
        pre_end = (dt.date.fromisoformat(cov_a) - dt.timedelta(days=1)).isoformat()
        cases = [
            ("full_daily_oil_n50", "brent_usd", "n50_tri", "daily", start, end, "usdinr"),
            ("full_daily_fx_n500", "usdinr", "n500_tri", "daily", start, end, "brent_usd"),
            ("full_daily_inr_n500", "brent_inr", "n500_tri", "daily", start, end, None),
            ("full_daily_oil_fx", "brent_usd", "usdinr", "daily", start, end, None),
            ("precovid_daily_oil_n500", "brent_usd", "n500_tri", "daily", start, pre_end, "usdinr"),
            ("covid_daily_fx_n50", "usdinr", "n50_tri", "daily", cov_a, cov_b, "brent_usd"),
            (
                "ru2022_daily_oil_n500",
                "brent_usd",
                "n500_tri",
                "daily",
                "2022-01-01",
                "2022-12-31",
                "usdinr",
            ),
            ("wa2026_daily_inr_n50", "brent_inr", "n50_tri", "daily", "2026-01-01", end, None),
            ("holdout_daily_fx_n500", "usdinr", "n500_tri", "daily", holdout, end, None),
            ("full_weekly_oil_n50", "brent_usd", "n50_tri", "weekly", start, end, "usdinr"),
            ("full_weekly_fx_n500", "usdinr", "n500_tri", "weekly", start, end, "brent_usd"),
            ("holdout_weekly_inr_n500", "brent_inr", "n500_tri", "weekly", holdout, end, None),
            ("full_monthly_oil_n500", "brent_usd", "n500_tri", "monthly", start, end, "usdinr"),
            ("full_monthly_fx_n50", "usdinr", "n50_tri", "monthly", start, end, "brent_usd"),
            ("precovid_monthly_inr_n50", "brent_inr", "n50_tri", "monthly", start, pre_end, None),
            ("covid_weekly_oil_n500", "brent_usd", "n500_tri", "weekly", cov_a, cov_b, None),
            *[
                (
                    f"tiny{n}_daily",
                    "brent_usd",
                    "n500_tri",
                    "daily",
                    self.dates[0],
                    self.dates[n - 1],
                    "usdinr",
                )
                for n in (5, 20, 30, 59)
            ],
            ("short_monthly", "brent_usd", "n50_tri", "monthly", "2025-01-01", "2026-06-30", None),
        ]
        fields = [
            _parity_case(tables[freq], key, x, y, freq, a, b, x2)
            for key, x, y, freq, a, b, x2 in cases
        ]
        return _wrap(
            "parity_cases",
            [RETURN_SOURCE, "data/final/dataset_weekly.csv", "data/final/dataset_monthly.csv"],
            tolerance=1e-9,
            cases=fields,
        )


def _parity_case(
    table: pd.DataFrame,
    key: str,
    x: str,
    y: str,
    freq: str,
    start: str,
    end: str,
    x2: str | None,
) -> Record:
    selected = table.loc[start:end]
    n = len(selected)
    xcol, ycol = f"r_{x}", f"r_{y}"
    a, b = selected[xcol], selected[ycol]
    insufficient: list[str] = []
    out = {
        "case_id": key,
        "x": f"r_{short(x)}",
        "y": f"r_{short(y)}",
        "freq": freq,
        "start": start,
        "end": end,
        "n": n,
        "pearson": None,
        "spearman": None,
        "fisher_lo": None,
        "fisher_hi": None,
        "ols_beta": None,
        "ols_beta2": None,
        "rho_k": {"-1": None, "0": None, "1": None},
        "rolling60_last": None,
    }
    if n >= 20:
        est = corr.corr_ci(a, b)
        out.update(
            pearson=est.point,
            spearman=corr.corr_ci(a, b, method="spearman").point,
            fisher_lo=est.ci_lo,
            fisher_hi=est.ci_hi,
        )
    else:
        insufficient.extend(("pearson", "spearman"))
    if n >= 30:
        out["ols_beta"] = regress.ols_hac(b, selected[[xcol]]).params[xcol]
        if x2:
            x2_col = f"r_{x2}"
            beta = regress.ols_hac(b, selected[[xcol, x2_col]]).params
            out["ols_beta2"] = {"x2": f"r_{short(x2)}", "b1": beta[xcol], "b2": beta[x2_col]}
    else:
        insufficient.append("ols_beta")
    if n >= 21:
        if a.isna().any() or b.isna().any():
            raise ValueError(f"{key}: lead-lag parity requires gap-free inputs [D-086]")
        out["rho_k"] = {str(k): v for k, v in leadlag.cross_corr(a, b, max_lag=1).items()}
    else:
        insufficient.append("leadlag")
    if n >= 60:
        out["rolling60_last"] = rolling.rolling_corr(a, b, 60).iloc[-1]
    else:
        insufficient.append("rolling60")
    out["expect_insufficient"] = insufficient
    return out


def export(
    out: Path = paths.DASHBOARD_DATA_DIR,
    *,
    ctx: Analysis | None = None,
    lock_path: Path = paths.FACTS_LOCK_JSON,
) -> Path:
    """Validate a staging bundle with the dashboard's own validator, then publish it."""
    from crn.dashboard_cmd import validate
    from crn.export import dashboard_decision, dashboard_narrative

    ctx = ctx or Analysis(load_config())
    data = DashboardData(ctx)
    raw = ctx.facts_path.read_bytes()
    lock = data.read_json(lock_path) if lock_path.exists() else None
    if lock is not None and lock["sha256"] != hashlib.sha256(raw).hexdigest():
        # The unresolved lock remains on disk for the owner. Never copy it to the export.
        lock = None
    returns, level_payload, levels = data.daily_and_levels()
    narratives = dashboard_narrative.narrative(data.store)
    docs = (
        "docs/headline.md",
        "docs/commentary.md",
        "docs/playbook.md",
        "docs/limitations.md",
        "docs/methodology.md",
        "docs/ai_usage_note.md",
        "docs/event_log.csv",
    )
    results = {
        "q1_corr": data.q1(),
        **data.q2(),
        **data.q3(),
        "q4_spread": data.q4(),
        **data.q5(),
        "regimes": data.regimes(),
        "controls": data.controls(),
        "robustness": data.robustness(),
        "hypotheses": data.hypotheses(),
        "data_audit": data.data_audit(),
        **dashboard_decision.build(data),
    }
    files = {
        "returns_daily.json": returns,
        "levels_daily.json": level_payload,
        "events.json": data.events(),
        "parity_cases.json": data.parity(levels),
        "narrative.json": _wrap(
            "narrative",
            docs,
            placeholder=narratives["headline"]["action"] == "PENDING",
            **narratives,
        ),
        **{f"results/{key}.json": value for key, value in results.items()},
    }
    placeholders = [file for file, payload in files.items() if payload["_meta"]["placeholder"]]
    files["meta.json"] = data.metadata(placeholders, raw, lock)
    out.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix=".p05-export-", dir=out.parent) as work:
        staging = Path(work)
        (staging / "facts.json").write_bytes(raw)
        if lock is not None:
            shutil.copyfile(lock_path, staging / "facts.lock.json")
        for file, payload in files.items():
            write_json(staging / file, clean(payload))
        validate(staging)
        for file in ("facts.json", *(("facts.lock.json",) if lock else ()), *files):
            target = out / file
            target.parent.mkdir(parents=True, exist_ok=True)
            (staging / file).replace(target)
        if lock is None:
            (out / "facts.lock.json").unlink(missing_ok=True)
    return out
