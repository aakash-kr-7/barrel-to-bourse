"""Generate SCHEMA-VALID SYNTHETIC dashboard data: FIXTURE — NOT REAL DATA.

Run from the repository root::

    uv run python dashboard/fixtures/make_fixture.py

Writes every file listed in dashboard/schema/files.json into
dashboard/fixtures/out/ so the dashboard can be built and tested (P06) before
real results exist (P05, P07, P08). Nothing here reads data/, build/ or any
licensed file: the calendar, levels and returns are simulated from the study
seed, so the output is deterministic and safe to commit.

Every number is fake. Every file carries ``_meta.fixture = true``; meta.json
carries the watermark, and the dashboard shows a red banner for this build.

The parity cases are computed here with plain numpy (two-pass sums) and, for
weekly and monthly cases, with the production resampler
``crn.align.resample.resample`` on the fixture levels, so the TypeScript engine
is checked against the same end-of-period rule the Python pipeline uses
[D-004, D-040].
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as sps

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / "out"  # tests pass a tmp dir
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "src"))

from crn.align.resample import resample  # noqa: E402 - production rule [D-004]
from crn.facts import build_fact  # noqa: E402

SEED = 20261204  # config/study.yaml seed (fixed here so the fixture needs no config)
WATERMARK = "FIXTURE — NOT REAL DATA"
SEED_DATE = dt.date(2016, 3, 31)
ANALYSIS_START = dt.date(2016, 4, 1)
CUTOFF = dt.date(2026, 11, 27)
DEV_END = dt.date(2023, 12, 31)
HOLDOUT_START = dt.date(2024, 1, 1)
Z975 = 1.959963984540054

SERIES = ["brent_usd", "brent_inr", "usdinr", "n50", "n500"]
RCOL = {s: f"r_{s}" for s in SERIES}
KEY_PAIRS = [
    "brent_usd__n50",
    "brent_usd__n500",
    "brent_inr__n50",
    "brent_inr__n500",
    "usdinr__n50",
    "usdinr__n500",
    "brent_usd__usdinr",
]

rng = np.random.default_rng(SEED)
FACTS: dict[str, dict[str, Any]] = {}


# ---------------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------------


def meta_block(schema: str, sources: list[str], placeholder: bool = False) -> dict[str, Any]:
    return {
        "schema": f"{schema}/1",
        "source_tables": sources,
        "placeholder": placeholder,
        "fixture": True,
        "notes": WATERMARK,
    }


def fact(
    fid: str,
    value: Any,
    kind: str,
    unit: str,
    lo: float | None = None,
    hi: float | None = None,
    n: int | None = None,
) -> str:
    if lo is not None and hi is not None and kind != "date":
        lo, hi = min(lo, float(value)), max(hi, float(value))
    fid = tri_id(fid)
    f = build_fact(
        fid,
        value,
        unit=unit,
        kind=kind,
        method=WATERMARK,
        source_table="dashboard/fixtures/make_fixture.py",
        pass_id="P04",
        ci_low=lo,
        ci_high=hi,
        n=n,
        sample="fixture",
        notes=WATERMARK,
    )
    FACTS[fid] = f.to_json()
    return fid


def tri_id(fid: str) -> str:
    """Fact IDs name the TRI series (n50_tri, n500_tri), as docs/engine_api.md requires."""
    fid = re.sub(r"(?<=__)n(50|500)(?=\.|$)", r"n\1_tri", fid)
    return re.sub(r"(?<=\.)n(50|500)(?=__|\.|$)", r"n\1_tri", fid)


def est(
    fid: str | None,
    value: float | None,
    kind: str = "statistic",
    unit: str = "",
    lo: float | None = None,
    hi: float | None = None,
    n: int | None = None,
) -> dict[str, Any]:
    if value is not None and fid is not None:
        fact(fid, value, kind, unit or kind, lo, hi, n)
        fid = tri_id(fid)
        rec = FACTS[fid]
        lo, hi = rec["ci_low"], rec["ci_high"]
    return {"value": value, "ci_lo": lo, "ci_hi": hi, "n": n, "fact_id": fid if value is not None else None}


def r6(a: Any) -> list[float | None]:
    return [None if (v is None or not math.isfinite(v)) else round(float(v), 6) for v in a]


def full(a: Any) -> list[float | None]:
    return [None if (v is None or not math.isfinite(v)) else float(v) for v in a]


def pearson(x: np.ndarray, y: np.ndarray) -> float:
    xc, yc = x - x.mean(), y - y.mean()
    return float(xc @ yc) / math.sqrt(float(xc @ xc) * float(yc @ yc))


def fisher(r: float, n: int) -> tuple[float, float]:
    h = Z975 / math.sqrt(n - 3)
    z = math.atanh(r)
    return math.tanh(z - h), math.tanh(z + h)


def ols1(y: np.ndarray, x: np.ndarray) -> float:
    xc = x - x.mean()
    return float(xc @ (y - y.mean())) / float(xc @ xc)


def ols2(y: np.ndarray, x1: np.ndarray, x2: np.ndarray) -> tuple[float, float]:
    a, b, c = x1 - x1.mean(), x2 - x2.mean(), y - y.mean()
    s11, s22, s12 = float(a @ a), float(b @ b), float(a @ b)
    s1y, s2y = float(a @ c), float(b @ c)
    det = s11 * s22 - s12 * s12
    return (s22 * s1y - s12 * s2y) / det, (s11 * s2y - s12 * s1y) / det


def lagged(x: np.ndarray, y: np.ndarray, k: int) -> float:
    n = x.size
    a, b = (x[: n - k], y[k:]) if k >= 0 else (x[-k:], y[: n + k])
    return pearson(a, b)


def rolling(x: np.ndarray, y: np.ndarray, w: int) -> np.ndarray:
    out = np.full(x.size, np.nan)
    for t in range(w - 1, x.size):
        out[t] = pearson(x[t - w + 1 : t + 1], y[t - w + 1 : t + 1])
    return out


def band(r: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray]:
    h = Z975 / math.sqrt(n - 3)
    z = np.arctanh(np.clip(r, -0.999999, 0.999999))
    return np.tanh(z - h), np.tanh(z + h)


def write(rel: str, payload: Any) -> None:
    p = OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
        fh.write("\n")


def iso(d: Any) -> str:
    return pd.Timestamp(d).date().isoformat()


# ---------------------------------------------------------------------------------
# 1. synthetic aligned panel
# ---------------------------------------------------------------------------------

bdays = pd.bdate_range(SEED_DATE, CUTOFF)
keep = rng.random(bdays.size) > 0.045  # ~ the share of weekdays lost to holidays
keep[0] = keep[-1] = True
dates = bdays[keep]
N = dates.size - 1  # number of returns (seed row has no return)

t = np.linspace(0, 1, N)
# a slowly rotating crude-equity link so rolling charts move (sign change mid-sample)
link = 0.25 * np.sin(2 * np.pi * (1.7 * t + 0.1))
fx_link = -0.30 + 0.12 * np.sin(2 * np.pi * 3.1 * t)
vol = 1 + 0.9 * np.exp(-(((t - 0.38) / 0.025) ** 2)) + 0.5 * np.exp(-(((t - 0.93) / 0.03) ** 2))
z = rng.standard_t(df=5, size=(N, 4)) / math.sqrt(5 / 3)
r_oil = 2.1 * vol * z[:, 0]
r_fx = 0.33 * vol * (0.25 * z[:, 0] * 0.1 + z[:, 1])
eq_common = link * z[:, 0] + fx_link * z[:, 1] + np.sqrt(np.clip(1 - link**2 - fx_link**2, 0.05, 1)) * z[:, 2]
r_n50 = 0.035 + 0.95 * vol * eq_common
r_n50[1:] += 0.06 * r_oil[:-1] / 2.1  # a small lag +1 crude effect (overnight transmission)
r_n500 = 0.04 + 1.04 * r_n50 + 0.32 * vol * z[:, 3]
r_inr = r_oil + r_fx  # the exact log identity [D-011]

levels0 = {"brent_usd": 38.67, "usdinr": 66.2547, "n50_tri": 10150.33, "n500_tri": 9120.41}
lv = {
    "brent_usd": levels0["brent_usd"] * np.exp(np.r_[0, np.cumsum(r_oil)] / 100),
    "usdinr": levels0["usdinr"] * np.exp(np.r_[0, np.cumsum(r_fx)] / 100),
    "n50_tri": levels0["n50_tri"] * np.exp(np.r_[0, np.cumsum(r_n50)] / 100),
    "n500_tri": levels0["n500_tri"] * np.exp(np.r_[0, np.cumsum(r_n500)] / 100),
}
lv["brent_usd"] = np.round(lv["brent_usd"], 2)
lv["usdinr"] = np.round(lv["usdinr"], 4)
lv["n50_tri"] = np.round(lv["n50_tri"], 2)
lv["n500_tri"] = np.round(lv["n500_tri"], 2)
lv["brent_inr"] = lv["brent_usd"] * lv["usdinr"]
div_drag = np.exp(-np.arange(N + 1) * 0.0055 / 100)
lv["n50_pri"] = np.round(lv["n50_tri"] * 0.7735 * div_drag, 2)
lv["n500_pri"] = np.round(lv["n500_tri"] * 0.7398 * div_drag, 2)


def lr(a: np.ndarray) -> np.ndarray:
    return 100 * np.log(a[1:] / a[:-1])


# returns are recomputed from the rounded levels, exactly as the pipeline does [D-003]
R = {
    "brent_usd": lr(lv["brent_usd"]),
    "usdinr": lr(lv["usdinr"]),
    "brent_inr": lr(lv["brent_inr"]),
    "n50": lr(lv["n50_tri"]),
    "n500": lr(lv["n500_tri"]),
}
rdates = dates[1:]
on50 = 0.55 * R["n50"] + 0.2 * rng.standard_normal(N)
on500 = 0.55 * R["n500"] + 0.2 * rng.standard_normal(N)
invalid = rng.random(N) < 0.04
# as in the real panel: intraday (open to close) is always defined; the overnight
# return is null where the opening print is not a valid gap (D-042)
INTRA = {"n50": R["n50"] - on50, "n500": R["n500"] - on500}
on50[invalid] = np.nan
on500[invalid] = np.nan


def regime(series: np.ndarray, window: int) -> list[int | None]:
    s = pd.Series(series).rolling(window).sum().shift(1)
    return [None if not math.isfinite(v) else (1 if v > 0 else -1) for v in s]


rv = pd.Series(R["n50"]).rolling(20).std().shift(1)
med = rv.expanding().median()
vol_flag = [None if not (math.isfinite(a) and math.isfinite(b)) else int(a > b) for a, b in zip(rv, med, strict=True)]
shock = []
for i in range(N):
    u = rng.random()
    shock.append(None if i < 60 else (1 if u < 0.45 else (-1 if u < 0.85 else 0)))

write(
    "returns_daily.json",
    {
        "_meta": meta_block("returns_daily", ["data/final/dataset_daily.parquet", "build/results/regimes/flags.parquet"]),
        "unit": "log return x 100",
        "dates": [iso(d) for d in rdates],
        "columns": {
            "r_brent_usd": full(R["brent_usd"]),
            "r_brent_inr": full(R["brent_inr"]),
            "r_usdinr": full(R["usdinr"]),
            "r_n50": full(R["n50"]),
            "r_n500": full(R["n500"]),
            "r_n50_overnight": full(on50),
            "r_n50_intraday": full(INTRA["n50"]),
            "r_n500_overnight": full(on500),
            "r_n500_intraday": full(INTRA["n500"]),
            "regime_oil_trend": regime(R["brent_usd"], 60),
            "regime_fx_trend": regime(R["usdinr"], 60),
            "regime_vol": vol_flag,
            "regime_shock_type": shock,
        },
    },
)

LEVEL_UNITS = {
    "brent_usd": "USD/bbl",
    "brent_inr": "INR/bbl",
    "usdinr": "INR per USD",
    "n50_tri": "index points",
    "n500_tri": "index points",
    "n50_pri": "index points",
    "n500_pri": "index points",
}
write(
    "levels_daily.json",
    {
        "_meta": meta_block("levels_daily", ["data/final/dataset_daily.parquet"]),
        "units": LEVEL_UNITS,
        "dates": [iso(d) for d in dates],
        "columns": {k: full(lv[k]) for k in LEVEL_UNITS},
    },
)

panel = pd.DataFrame({"date": dates, **{k: lv[k] for k in LEVEL_UNITS}})
RES_LEVELS = ("brent_usd", "brent_inr", "usdinr", "n50_tri", "n500_tri")


def lowfreq(freq: str) -> pd.DataFrame:
    t_ = resample(panel, freq, ANALYSIS_START, CUTOFF, levels=RES_LEVELS).table
    t_ = t_.loc[t_["in_sample"]].reset_index(drop=True)
    return t_.rename(columns={"r_n50_tri": "r_n50", "r_n500_tri": "r_n500"})


LOW = {f: lowfreq(f) for f in ("weekly", "monthly", "annual_fy", "annual_cy")}


def freq_returns(freq: str) -> dict[str, np.ndarray]:
    if freq == "daily":
        return R
    t_ = LOW[freq]
    return {s: t_[RCOL[s]].to_numpy(float) for s in SERIES}


# ---------------------------------------------------------------------------------
# 2. facts that exist from P02 (fake values under real IDs) and meta
# ---------------------------------------------------------------------------------

fact("data.analytical_cutoff.daily.core", CUTOFF.isoformat(), "date", "date")
NATIVE = {
    "brent_usd": ("Brent (USD)", "2026-12-01"),
    "usdinr": ("USD/INR", CUTOFF.isoformat()),
    "n50_tri": ("Nifty 50 TRI", "2026-12-03"),
    "n500_tri": ("Nifty 500 TRI", "2026-12-03"),
    "n50_pri": ("Nifty 50", "2026-12-03"),
    "n500_pri": ("Nifty 500", "2026-12-03"),
}
for s, (_, d) in NATIVE.items():
    fact(f"data.native_latest.daily.{s}", d, "date", "date")
KPI_SERIES = ("brent_usd", "brent_inr", "usdinr", "n50_pri", "n500_pri", "n50_tri", "n500_tri")
for s in KPI_SERIES:
    last = float(lv[s][-1]) * (1.004 if s in ("n50_pri", "n500_pri", "n50_tri", "n500_tri") else 1.0)
    fact(f"kpi.level.native.{s}", round(last, 2), "level", LEVEL_UNITS[s])
    fact(
        f"kpi.level.native_date.{s}",
        (NATIVE.get(s, ("", CUTOFF.isoformat()))[1]),
        "date",
        "date",
    )
    fact(f"kpi.ytd.cy2026.{s}", round(float(rng.normal(3, 12)), 2), "pct_change", "% (simple)")
    fact(f"kpi.ytd.fy27.{s}", round(float(rng.normal(2, 9)), 2), "pct_change", "% (simple)")

# ---------------------------------------------------------------------------------
# 3. Q1 correlation matrices
# ---------------------------------------------------------------------------------

q1: dict[str, Any] = {}
for freq in ("daily", "weekly", "monthly", "annual_fy", "annual_cy"):
    rr = freq_returns(freq)
    n = int(rr["n50"].size)
    annual = freq.startswith("annual")
    rcrit = None
    if annual:
        tcrit = float(sps.t.ppf(0.975, n - 2))
        rcrit = tcrit / math.sqrt(tcrit**2 + n - 2)
    cells = []
    for i, x in enumerate(SERIES):
        for y in SERIES[i + 1 :]:
            r = pearson(rr[x], rr[y])
            lo, hi = fisher(r, n) if n > 3 else (-1.0, 1.0)
            sig = (abs(r) > rcrit) if annual else not (lo <= 0 <= hi)
            sp = pearson(sps.rankdata(rr[x]), sps.rankdata(rr[y]))
            fid = fact(f"q1.corr.{freq}.{x}__{y}.pearson", r, "correlation", "Pearson r", lo, hi, n)
            cells.append(
                {
                    "x": x,
                    "y": y,
                    "r": r,
                    "ci_lo": lo,
                    "ci_hi": hi,
                    "ci_method": "fisher",
                    "boot_lo": None if annual else max(-1.0, lo - 0.01),
                    "boot_hi": None if annual else min(1.0, hi + 0.01),
                    "spearman": sp,
                    "n": n,
                    "sig": bool(sig),
                    "fact_id": fid,
                }
            )
    q1[freq] = {
        "n_periods": n,
        "low_power": annual,
        "r_crit": rcrit,
        "caveat": (
            f"n = {n} years; |r| must exceed {rcrit:.2f} to be significant at 5%" if annual else None
        ),
        "cells": cells,
    }
write(
    "results/q1_corr.json",
    {
        "_meta": meta_block("q1_corr", ["build/results/q1/corr_long.parquet"]),
        "series": SERIES,
        "frequencies": q1,
    },
)

# ---------------------------------------------------------------------------------
# 4. Q2 rolling, KPI strip, anomalies
# ---------------------------------------------------------------------------------

roll_series = []
roll60: dict[str, np.ndarray] = {}
for pair in KEY_PAIRS:
    x, y = pair.split("__")
    for w in (60, 180):
        r = rolling(R[x], R[y], w)
        lo, hi = band(r, w)
        if w == 60:
            roll60[pair] = r
        roll_series.append({"pair": pair, "window": w, "rho": r6(r), "lo": r6(lo), "hi": r6(hi)})
write(
    "results/q2_rolling.json",
    {
        "_meta": meta_block("q2_rolling", ["build/results/q2/rolling.parquet"]),
        "dates": [iso(d) for d in rdates],
        "series": roll_series,
    },
)

kpi_pairs = []
for pair in KEY_PAIRS:
    r = roll60[pair]
    h = r[np.isfinite(r)]
    latest = float(h[-1])
    pct = float((h <= latest).mean())

    def e(metric: str, v: float, kind: str = "correlation", unit: str = "Pearson r", pair_: str = pair) -> dict[str, Any]:
        return est(f"kpi.corr60.{metric}.{pair_}", v, kind, unit, n=int(h.size))

    kpi_pairs.append(
        {
            "pair": pair,
            "window": 60,
            "latest_date": iso(rdates[-1]),
            "latest": {**est(f"kpi.corr60.latest.{pair}", latest, "correlation", "Pearson r", *fisher(latest, 60), 60)},
            "hist_mean": e("histmean", float(h.mean())),
            "hist_median": e("histmedian", float(np.median(h))),
            "hist_p10": e("histp10", float(np.quantile(h, 0.1))),
            "hist_p90": e("histp90", float(np.quantile(h, 0.9))),
            "hist_min": e("histmin", float(h.min())),
            "hist_max": e("histmax", float(h.max())),
            "pctile": e("pctile", pct, "probability", "percentile rank"),
            "share_positive": e("sharepos", float((h > 0).mean()), "probability", "share of windows"),
            "n_sign_regimes_ge60": e("nsignregimes", int(rng.integers(2, 9)), "count", "regimes"),
        }
    )
write(
    "results/q2_kpi.json",
    {"_meta": meta_block("q2_kpi", ["build/results/q2/kpi_corr60.parquet"]), "pairs": kpi_pairs},
)

anoms = []
for j, (pair, frac) in enumerate(
    [("brent_usd__n50", 0.38), ("usdinr__n500", 0.62), ("brent_inr__n500", 0.93), ("usdinr__n50", 0.2)]
):
    i0 = int(frac * N)
    anoms.append(
        {
            "anomaly_id": f"A{j + 1:02d}",
            "pair": pair,
            "window": 60,
            "start": iso(rdates[i0]),
            "end": iso(rdates[min(i0 + 25, N - 1)]),
            "peak_date": iso(rdates[i0 + 12]),
            "peak_value": float(np.nan_to_num(roll60[pair][i0 + 12])),
            "reference_mean": float(np.nanmean(roll60[pair][: i0 - 60])),
            "z_score": float(3.1 + 0.4 * j),
        }
    )
write(
    "results/q2_anomalies.json",
    {
        "_meta": meta_block("q2_anomalies", ["build/results/q2/anomalies.parquet"]),
        "threshold": 3.0,
        "false_alarm_rate": 0.01,
        "anomalies": anoms,
    },
)

# ---------------------------------------------------------------------------------
# 5. Q3 lead-lag and time-zone split
# ---------------------------------------------------------------------------------

curves = []
for freq, maxk in (("daily", 20), ("weekly", 8)):
    rr = freq_returns(freq)
    for x in ("brent_usd", "brent_inr", "usdinr"):
        for y in ("n50", "n500"):
            variants = [("close_to_close", rr[y])]
            if freq == "daily":
                variants.append(("open_to_close", INTRA[y]))  # gap-free, so cross_corr is exact
            for yret, yy in variants:
                ks = list(range(-maxk, maxk + 1))
                rho, lo, hi, ns = [], [], [], []
                for k in ks:
                    xa, ya = rr[x], yy
                    n0 = xa.size
                    a, b = (xa[: n0 - k], ya[k:]) if k >= 0 else (xa[-k:], ya[: n0 + k])
                    ok = np.isfinite(a) & np.isfinite(b)
                    v = pearson(a[ok], b[ok])
                    h = Z975 / math.sqrt(int(ok.sum()))
                    rho.append(v)
                    lo.append(-h)
                    hi.append(h)
                    ns.append(int(ok.sum()))
                fids = {}
                if yret == "close_to_close":
                    for k in (-1, 0, 1):
                        fids[str(k)] = fact(
                            f"q3.leadlag.{freq}.{x}__{y}.lag{'m' if k < 0 else ''}{abs(k)}",
                            rho[ks.index(k)],
                            "correlation",
                            "Pearson r",
                            rho[ks.index(k)] + lo[ks.index(k)],
                            rho[ks.index(k)] + hi[ks.index(k)],
                            ns[ks.index(k)],
                        )
                curves.append(
                    {
                        "x": x,
                        "y": y,
                        "freq": freq,
                        "y_return": yret,
                        "k": ks,
                        "rho": r6(rho),
                        "pw_lo": r6(lo),
                        "pw_hi": r6(hi),
                        "n": ns,
                        "maxstat_band": round(3.25 / math.sqrt(ns[maxk]), 6),
                        "fact_ids": fids,
                    }
                )
write(
    "results/q3_leadlag.json",
    {"_meta": meta_block("q3_leadlag", ["build/results/q3/leadlag.parquet"]), "curves": curves},
)

tz_rows = []
for y, on in (("n50", on50), ("n500", on500)):
    for comp, yy in (("overnight", on), ("intraday", INTRA[y])):
        for x in ("brent_usd", "usdinr"):
            a, b = R[x][:-1], yy[1:]
            ok = np.isfinite(b)
            beta = ols1(b[ok], a[ok])
            se = abs(beta) * 0.25 + 0.004
            tz_rows.append(
                {
                    "test": "tz_split",
                    "y": y,
                    "component": comp,
                    "x": x,
                    "timing": f"{x} on day t vs {y} {comp} return on t+1",
                    "beta": beta,
                    "se": se,
                    "ci_lo": beta - Z975 * se,
                    "ci_hi": beta + Z975 * se,
                    "n": int(ok.sum()),
                    "r2": float(rng.uniform(0, 0.03)),
                    "fact_id": fact(
                        f"q3.tz_split.daily.{x}__{y}.{comp}", beta, "beta", "% per %", beta - Z975 * se, beta + Z975 * se, int(ok.sum())
                    ),
                }
            )
    beta = ols1(R["usdinr"][1:], R[y][:-1])
    tz_rows.append(
        {
            "test": "fx_lag_minus1",
            "y": y,
            "component": "close_to_close",
            "x": "usdinr",
            "timing": f"{y} on day t vs USD/INR fixing on t+1",
            "beta": beta,
            "se": 0.01,
            "ci_lo": beta - 0.0196,
            "ci_hi": beta + 0.0196,
            "n": N - 1,
            "r2": None,
            "fact_id": fact(f"q3.fx_lagm1.daily.usdinr__{y}.beta", beta, "beta", "% per %", beta - 0.0196, beta + 0.0196, N - 1),
        }
    )
write(
    "results/q3_tz_split.json",
    {"_meta": meta_block("q3_tz_split", ["build/results/q3/tz_split.parquet"]), "rows": tz_rows},
)

# ---------------------------------------------------------------------------------
# 6. Q5 models, variance anatomy, rolling betas
# ---------------------------------------------------------------------------------

SPECS = {
    "brent_usd_only": ["brent_usd"],
    "brent_inr_only": ["brent_inr"],
    "usdinr_only": ["usdinr"],
    "two_factor": ["brent_usd", "usdinr"],
}
models, tests = [], []
for freq in ("daily", "weekly", "monthly"):
    rr = freq_returns(freq)
    n = int(rr["n50"].size)
    for y in ("n50", "n500"):
        for spec, terms in SPECS.items():
            X = np.column_stack([np.ones(n)] + [rr[t_] for t_ in terms])
            b, *_ = np.linalg.lstsq(X, rr[y], rcond=None)
            resid = rr[y] - X @ b
            ssr = float(resid @ resid)
            sst = float(((rr[y] - rr[y].mean()) ** 2).sum())
            k = X.shape[1]
            r2 = 1 - ssr / sst
            sigma2 = ssr / (n - k)
            cov = sigma2 * np.linalg.inv(X.T @ X)
            ll = -n / 2 * (math.log(2 * math.pi * ssr / n) + 1)
            coefs = []
            for j, term in enumerate(terms, start=1):
                se = math.sqrt(cov[j, j]) * 1.15  # fixture stand-in for a HAC SE
                coefs.append(
                    {
                        "term": term,
                        "beta": float(b[j]),
                        "se": se,
                        "ci_lo": float(b[j] - Z975 * se),
                        "ci_hi": float(b[j] + Z975 * se),
                        "fact_id": fact(
                            f"q5.beta.{freq}.{y}.{term}_{spec}",
                            float(b[j]),
                            "beta",
                            "% per %",
                            float(b[j] - Z975 * se),
                            float(b[j] + Z975 * se),
                            n,
                        ),
                    }
                )
            base = f"q5.{{m}}.{freq}.{y}.{spec}"
            models.append(
                {
                    "y": y,
                    "freq": freq,
                    "spec": spec,
                    "coefs": coefs,
                    "r2": est(base.format(m="r2"), r2, "r2", "R2", n=n),
                    "adj_r2": est(base.format(m="adjr2"), max(0.0, 1 - (1 - r2) * (n - 1) / (n - k)), "r2", "adj R2", n=n),
                    "aic": est(base.format(m="aic"), 2 * k - 2 * ll, "aic", "AIC", n=n),
                    "bic": est(base.format(m="bic"), k * math.log(n) - 2 * ll, "aic", "BIC", n=n),
                    "oos_r2": est(base.format(m="oosr2"), float(rng.uniform(-0.02, 0.08)), "statistic", "OOS R2", n=n),
                    "n": n,
                }
            )
        stat = float(rng.uniform(2, 40))
        tests.append(
            {
                "y": y,
                "freq": freq,
                "test": "wald_equal_betas",
                "stat": est(f"q5.wald_stat.{freq}.{y}.two_factor", stat, "statistic", "chi2(1)", n=n),
                "p": est(f"q5.wald_p.{freq}.{y}.two_factor", float(sps.chi2.sf(stat, 1)), "pvalue", "p-value", n=n),
                "df": 1,
            }
        )
write(
    "results/q5_models.json",
    {
        "_meta": meta_block("q5_models", ["build/results/q5/models.parquet", "build/results/q5/tests.parquet", "build/results/q5/oos_r2.parquet"]),
        "models": models,
        "tests": tests,
    },
)

vo, vf = float(np.var(R["brent_usd"], ddof=1)), float(np.var(R["usdinr"], ddof=1))
cv = float(np.cov(R["brent_usd"], R["usdinr"])[0, 1])
vi = float(np.var(R["brent_inr"], ddof=1))
write(
    "results/q5_variance.json",
    {
        "_meta": meta_block("q5_variance", ["build/results/q5/variance_anatomy.parquet"]),
        "freq": "daily",
        "var_brent_usd": est("q5.var.daily.brent_usd.var", vo, "statistic", "(% log return)^2", n=N),
        "var_usdinr": est("q5.var.daily.usdinr.var", vf, "statistic", "(% log return)^2", n=N),
        "cov_oil_fx": est("q5.var.daily.brent_usd__usdinr.cov", cv, "statistic", "(% log return)^2", n=N),
        "var_brent_inr": est("q5.var.daily.brent_inr.var", vi, "statistic", "(% log return)^2", n=N),
        "var_ratio": est("q5.var.daily.brent_usd__usdinr.ratio", vo / vf, "ratio", "x", n=N),
        "share_fx": est("q5.var.daily.brent_inr.share_fx", (vf + cv) / vi, "probability", "share", n=N),
        "share_oil": est("q5.var.daily.brent_inr.share_oil", (vo + cv) / vi, "probability", "share", n=N),
        "corr_inr_usd": est(
            "q5.var.daily.brent_inr__brent_usd.corr", pearson(R["brent_inr"], R["brent_usd"]), "correlation", "Pearson r", n=N
        ),
    },
)

rb = []
W = 252
for y in ("n50", "n500"):
    b1 = np.full(N, np.nan)
    b2 = np.full(N, np.nan)
    for i in range(W - 1, N, 1):
        s = slice(i - W + 1, i + 1)
        b1[i], b2[i] = ols2(R[y][s], R["brent_usd"][s], R["usdinr"][s])
    for fac, bb, se in (("brent_usd", b1, 0.012), ("usdinr", b2, 0.09)):
        rb.append({"y": y, "factor": fac, "beta": r6(bb), "lo": r6(bb - Z975 * se), "hi": r6(bb + Z975 * se)})
write(
    "results/q5_rolling_betas.json",
    {
        "_meta": meta_block("q5_rolling_betas", ["build/results/q5/rolling_betas.parquet"]),
        "window": 252,
        "dates": [iso(d) for d in rdates],
        "series": rb,
    },
)

# ---------------------------------------------------------------------------------
# 7. Q4 spread
# ---------------------------------------------------------------------------------

betas, diffs, scorr = [], [], []
for freq in ("daily", "weekly", "monthly"):
    rr = freq_returns(freq)
    n = int(rr["n50"].size)
    spread = rr["n500"] - rr["n50"]
    for y, yy in (("n50", rr["n50"]), ("n500", rr["n500"]), ("spread", spread)):
        bo, bf = ols2(yy, rr["brent_usd"], rr["usdinr"])
        for fac, b, se in (("brent_usd", bo, 0.01), ("usdinr", bf, 0.08)):
            betas.append(
                {
                    "y": y,
                    "freq": freq,
                    "factor": fac,
                    "beta": b,
                    "se": se,
                    "ci_lo": b - Z975 * se,
                    "ci_hi": b + Z975 * se,
                    "n": n,
                    "r2": None,
                    "fact_id": fact(f"q4.beta.{freq}.{y}.{fac}", b, "beta", "% per %", b - Z975 * se, b + Z975 * se, n),
                }
            )
    for fac in ("brent_usd", "usdinr"):
        b500 = next(r for r in betas if r["y"] == "n500" and r["freq"] == freq and r["factor"] == fac)["beta"]
        b50 = next(r for r in betas if r["y"] == "n50" and r["freq"] == freq and r["factor"] == fac)["beta"]
        d = b500 - b50
        diffs.append(
            {"freq": freq, "factor": fac, "diff": est(f"q4.beta_diff.{freq}.n500_minus_n50.{fac}", d, "beta", "% per %", d - 0.03, d + 0.03, n)}
        )
for freq in ("daily", "weekly", "monthly", "annual_fy", "annual_cy"):
    rr = freq_returns(freq)
    spread = rr["n500"] - rr["n50"]
    for fac in ("brent_usd", "brent_inr", "usdinr"):
        r = pearson(spread, rr[fac])
        n = int(spread.size)
        scorr.append({"freq": freq, "factor": fac, "r": est(f"q4.spreadcorr.{freq}.spread__{fac}.pearson", r, "correlation", "Pearson r", *fisher(r, n), n)})
rs = []
spread_d = R["n500"] - R["n50"]
for fac in ("brent_usd", "usdinr"):
    bb = np.full(N, np.nan)
    for i in range(179, N):
        s = slice(i - 179, i + 1)
        bb[i] = ols2(spread_d[s], R["brent_usd"][s], R["usdinr"][s])[0 if fac == "brent_usd" else 1]
    se = 0.02 if fac == "brent_usd" else 0.12
    rs.append({"factor": fac, "beta": r6(bb), "lo": r6(bb - Z975 * se), "hi": r6(bb + Z975 * se)})
SECTORS = ["Financial Services", "Oil, Gas & Consumable Fuels", "Information Technology", "Capital Goods", "Healthcare", "Automobile and Auto Components", "Chemicals"]
sw = []
for s in SECTORS:
    slug = "".join(ch if ch.isalnum() else "_" for ch in s.lower()).strip("_")
    while "__" in slug:
        slug = slug.replace("__", "_")
    a, b = float(rng.uniform(2, 35)), float(rng.uniform(2, 30))
    sw.append(
        {
            "sector": s,
            "n50": est(f"context.sector_weight.n50.{slug}.pct", a / 100, "probability", "% of index weight"),
            "n500": est(f"context.sector_weight.n500.{slug}.pct", b / 100, "probability", "% of index weight"),
        }
    )
write(
    "results/q4_spread.json",
    {
        "_meta": meta_block("q4_spread", ["build/results/q4/betas.parquet", "build/results/q4/spread_diff_boot.parquet", "build/results/q4/spread_corr.parquet", "build/results/q4/rolling_spread_betas.parquet", "build/results/q4/sector_weights.parquet"]),
        "betas": betas,
        "diff_boot": diffs,
        "spread_corr": scorr,
        "rolling": {"window": 180, "dates": [iso(d) for d in rdates], "series": rs},
        "sector_weights": {"as_of": "2026-11-30", "source": "NSE Indices factsheets, 30 Nov 2026 (fixture values)", "rows": sw},
    },
)

# ---------------------------------------------------------------------------------
# 8. regimes, controls, robustness, hypotheses
# ---------------------------------------------------------------------------------

SPLITS = {
    "oil_trend": ("Crude trend (trailing 60 sessions)", [(1, "Crude rising"), (-1, "Crude falling")]),
    "fx_trend": ("Rupee trend (trailing 60 sessions)", [(1, "Rupee weakening"), (-1, "Rupee strengthening")]),
    "vol": ("Nifty 50 volatility vs its expanding median", [(1, "High volatility"), (0, "Low volatility")]),
    "shock_type": ("Shock type (crude vs global risk)", [(1, "Demand-dominated"), (-1, "Supply-dominated")]),
}
flags = {
    "oil_trend": regime(R["brent_usd"], 60),
    "fx_trend": regime(R["usdinr"], 60),
    "vol": vol_flag,
    "shock_type": shock,
}
splits = []
for split, (label, states) in SPLITS.items():
    fl = np.array([np.nan if v is None else v for v in flags[split]], dtype=float)
    rows, dt_ = [], []
    for pair in ("brent_usd__n500", "usdinr__n500", "brent_usd__n50", "usdinr__n50"):
        x, y = pair.split("__")
        for code, _ in states:
            m = fl == code
            n = int(m.sum())
            r = pearson(R[x][m], R[y][m])
            b = ols1(R[y][m], R[x][m])
            rfr = r / math.sqrt(1 + 0.4 * (1 - r * r)) if code in (1,) and split == "vol" else r * 0.95
            sfx = {1: "hi", -1: "lo", 0: "zero"}[code]
            rows.append(
                {
                    "state": code,
                    "pair": pair,
                    "n": n,
                    "rho": est(f"regime.corr.{split}_{sfx}.{pair}.raw", r, "correlation", "Pearson r", *fisher(r, n), n),
                    "rho_fr": est(f"regime.corr.{split}_{sfx}.{pair}.fr", rfr, "correlation", "Pearson r (Forbes-Rigobon)", *fisher(rfr, n), n),
                    "beta": est(f"regime.beta.{split}_{sfx}.{pair}.hac", b, "beta", "% per %", b - 0.05, b + 0.05, n),
                }
            )
        for stat in ("rho", "beta"):
            d = float(rng.normal(0, 0.06))
            dt_.append(
                {
                    "pair": pair,
                    "stat": stat,
                    "diff": est(f"regime.diff.{split}.{pair}.{stat}", d, "beta" if stat == "beta" else "correlation", "difference", d - 0.07, d + 0.07),
                    "p": est(f"regime.diffp.{split}.{pair}.{stat}", float(rng.uniform(0.01, 0.9)), "pvalue", "p-value"),
                }
            )
    splits.append({"split": split, "label": label, "states": [{"code": c, "label": lab} for c, lab in states], "rows": rows, "diff_tests": dt_})
write(
    "results/regimes.json",
    {
        "_meta": meta_block("regimes", ["build/results/regimes/regime_stats.parquet", "build/results/regimes/diff_tests.parquet", "build/results/regimes/h3.parquet", "build/results/regimes/h6.parquet"]),
        "splits": splits,
        "h3": {
            "pair": "brent_usd__n500",
            "rho_demand": est("h3.corr.daily.brent_usd__n500_tri.demand", 0.21, "correlation", "Pearson r", 0.15, 0.27, 900),
            "rho_supply": est("h3.corr.daily.brent_usd__n500_tri.supply", -0.12, "correlation", "Pearson r", -0.19, -0.05, 780),
            "diff": est("h3.corr_diff.daily.brent_usd__n500_tri.demand_minus_supply", 0.33, "statistic", "difference", 0.24, 0.42),
        },
        "h6": {
            "y": "n500",
            "window_2022": {"start": "2022-01-01", "end": "2022-12-31"},
            "window_2026": {"start": "2026-01-01", "end": CUTOFF.isoformat()},
            "beta_2022": est("regime.h6.daily.n500.beta_2022", -0.071, "beta", "% per %", -0.11, -0.03, 146),
            "beta_2026": est("regime.h6.daily.n500.beta_2026", -0.038, "beta", "% per %", -0.07, -0.006, 196),
            "abs_diff": est("h6.abs_beta_diff.daily.n500_tri.brent_usd_2022_minus_2026", 0.033, "beta", "% per %", -0.02, 0.08),
        },
    },
)

ctrl = []
for pair in ("usdinr__n50", "usdinr__n500", "brent_usd__n50", "brent_usd__n500"):
    raw = float(rng.uniform(-0.4, 0.2))
    part = raw * 0.7
    ctrl.append(
        {
            "pair": pair,
            "controls": ["vix_change_t", "vix_change_tm1", "usd_broad_change"],
            "raw": est(f"controls.corr.daily.{pair}.raw", raw, "correlation", "Pearson r", raw - 0.04, raw + 0.04, N),
            "partial": est(f"controls.corr.daily.{pair}.partial", part, "correlation", "partial r", part - 0.04, part + 0.04, N - 200),
            "beta_raw": est(f"controls.beta.daily.{pair}.raw", raw * 0.9, "beta", "% per %", raw * 0.9 - 0.05, raw * 0.9 + 0.05, N),
            "beta_controlled": est(f"controls.beta.daily.{pair}.controlled", part * 0.9, "beta", "% per %", part * 0.9 - 0.05, part * 0.9 + 0.05, N - 200),
            "survival_ratio": est(f"controls.survival.daily.{pair}.ratio", 0.7, "ratio", "controlled / raw", 0.55, 0.85),
        }
    )
write("results/controls.json", {"_meta": meta_block("controls", ["build/results/controls/controls.parquet"]), "rows": ctrl})

rob_rows, rob_sum = [], []
VARIANTS = ["Spearman", "Winsorised 1/99%", "PRI instead of TRI", "Forward-filled join", "Ex-COVID", "Pre-2026 sample", "Brent-INR via DEXINUS"]
for sid, label in (("q1.corr.daily.usdinr__n500_tri.pearson", "Daily USD/INR vs Nifty 500 correlation"), ("q5.beta.daily.n500_tri.usdinr_two_factor", "Nifty 500 beta to USD/INR (two-factor, daily)")):
    base = FACTS[sid]["value"] if sid in FACTS else -0.2
    same = 0
    for v in VARIANTS:
        val = float(base) + float(rng.normal(0, 0.02))
        s = (val > 0) == (float(base) > 0)
        same += int(s)
        rob_rows.append({"stat_id": sid, "label": label, "variant": v, "base": float(base), "value": val, "delta": val - float(base), "same_sign": s, "within_ci": bool(abs(val - float(base)) < 0.04)})
    slug = sid.split(".")[3].replace("_tri", "")
    rob_sum.append(
        {
            "stat_id": sid,
            "label": label,
            "n_variants": est(f"robust.{slug}.daily.summary.n_variants", len(VARIANTS), "count", "variants"),
            "n_same_sign": est(f"robust.{slug}.daily.summary.n_same_sign", same, "count", "variants"),
        }
    )
write(
    "results/robustness.json",
    {"_meta": meta_block("robustness", ["build/results/robustness/robustness_matrix.parquet"]), "rows": rob_rows, "summary": rob_sum},
)

HYP = [
    ("H1", "The rupee explains more Nifty variance than crude in stress periods", "supported", "descriptive"),
    ("H2", "Crude in rupees is redundant given its two components", "supported", "descriptive"),
    ("H3", "The crude-Nifty correlation flips sign with the shock type", "pending_P07", "confirmatory"),
    ("H4", "No multi-day lead once the time-zone split is applied", "inconclusive", "descriptive"),
    ("H5", "Nifty 500 responds differently from Nifty 50 to the two factors", "not_supported", "descriptive"),
    ("H6", "The 2026 crude beta is smaller in magnitude than 2022's", "inconclusive", "descriptive"),
]
write(
    "results/hypotheses.json",
    {
        "_meta": meta_block("hypotheses", ["build/results/hypotheses.parquet"]),
        "rows": [
            {"id": h, "claim": c, "status": s, "label": lab, "fact_ids": ["q1.corr.daily.usdinr__n500_tri.pearson"]}
            for h, c, s, lab in HYP
        ],
    },
)

# ---------------------------------------------------------------------------------
# 9. decision layer (fake holdout results)
# ---------------------------------------------------------------------------------

hold = [d for d in rdates if d.date() >= HOLDOUT_START]
summary = []
for trig, elig in (("primary", True), ("brent_usd", False), ("usdinr", False), ("joint", False)):
    for idx in ("n50", "n500", "n500_minus_n50"):
        pt, pb = float(rng.uniform(0.12, 0.3)), float(rng.uniform(0.06, 0.12))
        rd = (pt - pb) * 100
        pre = f"decision.shock.{{m}}.{trig}.{idx}"
        summary.append(
            {
                "trigger": trig,
                "index": idx,
                "headline_eligible": elig and idx == "n500",
                "n_trigger_days": est(pre.format(m="ndays"), int(rng.integers(25, 45)), "count", "days"),
                "n_episodes": est(pre.format(m="nepisodes"), int(rng.integers(9, 20)), "count", "episodes"),
                "p_loss_trigger": est(pre.format(m="ploss"), pt, "probability", "probability", max(0, pt - 0.1), min(1, pt + 0.1)),
                "p_loss_baseline": est(pre.format(m="pbase"), pb, "probability", "probability", max(0, pb - 0.02), pb + 0.02),
                "rd_pp": est(pre.format(m="rd"), rd, "pp_difference", "pp", rd - 12, rd + 12),
                "rr": est(pre.format(m="rr"), pt / pb, "ratio", "x", pt / pb * 0.5, pt / pb * 1.8),
            }
        )
gate = [
    ("min_episodes", "Independent holdout episodes", "at least 15", 12, False, "count", "episodes"),
    ("min_rd", "Risk difference (Nifty 500)", "at least +10 pp", 9.4, False, "pp_difference", "pp"),
    ("ci_lower", "Lower 95% bound of the risk difference", "above 0 pp", -3.1, False, "pp_difference", "pp"),
    ("direction_p90_p975", "Same direction at P90 and P97.5 triggers", "both positive", 1, True, "count", "pass"),
    ("ex_largest", "Survives dropping the largest episode cluster", "still positive", 1, True, "count", "pass"),
    ("not_one_year", "Not driven by one calendar year", "no year above half", 1, True, "count", "pass"),
]
write(
    "results/decision_shock.json",
    {
        "_meta": meta_block("decision_shock", ["build/results/decision/shock_summary.parquet", "build/results/decision/shock_gate.parquet", "build/results/decision/shock_events.parquet", "build/results/decision/shock_per_year.parquet", "build/results/decision/shock_robustness.parquet"]),
        "status": "complete",
        "holdout": {"start": HOLDOUT_START.isoformat(), "end": CUTOFF.isoformat()},
        "summary": summary,
        "gate": [
            {
                "condition_id": cid,
                "label": lab,
                "threshold_text": thr,
                "value": est(f"decision.shock.gate.{cid}.value", v, kind, unit),
                "passed": p,
            }
            for cid, lab, thr, v, p, kind, unit in gate
        ],
        "gate_status": {"value": "MONITOR", "fact_id": None},
        "events": [
            {
                "trigger_date": iso(hold[i]),
                "episode_id": f"E{j + 1:02d}",
                "magnitude": float(rng.uniform(3.5, 9)),
                "outcome_n50": float(rng.normal(-0.5, 2.2)),
                "outcome_n500": float(rng.normal(-0.6, 2.5)),
                "loss_n50": bool(rng.random() < 0.2),
                "loss_n500": bool(rng.random() < 0.25),
            }
            for j, i in enumerate(sorted(rng.choice(len(hold) - 10, 14, replace=False)))
        ],
        "per_year": [{"year": y, "n_episodes": int(rng.integers(2, 7)), "rd_pp": float(rng.normal(8, 6))} for y in (2024, 2025, 2026)],
        "robustness": [
            {"quantile": q, "rd_pp": est(f"decision.shock.rd_q{int(q * 1000)}.primary.n500", float(rng.normal(9, 3)), "pp_difference", "pp", 0.0, 20.0)}
            for q in (0.9, 0.975)
        ],
    },
)

hd = [iso(d) for d in hold]
nh = len(hd)
paths = {}
for s, sd in (("U", 1.0), ("S", 0.8), ("B", 0.75), ("C", 0.78)):
    paths[s] = r6(100 * np.exp(np.cumsum(rng.normal(0.03, sd, nh)) / 100))
months = sorted({d[:7] for d in hd})
month_ends = [max(d for d in hd if d.startswith(m)) for m in months]
stress = [bool(rng.random() < 0.3) for _ in months]
mets = []
for s in ("U", "S", "B", "C"):
    mets.append(
        {
            "strategy": s,
            "ann_vol": est(f"decision.hedge.annvol.holdout.{s.lower()}", float(rng.uniform(0.1, 0.18)), "probability", "annualised", 0.08, 0.2),
            "cvar5": est(f"decision.hedge.cvar5.holdout.{s.lower()}", float(rng.uniform(-0.07, -0.04)), "pct_change", "5-day return", -0.09, -0.02),
            "max_dd": est(f"decision.hedge.maxdd.holdout.{s.lower()}", float(rng.uniform(-0.2, -0.08)), "pct_change", "drawdown"),
            "cost_drag": est(f"decision.hedge.costdrag.holdout.{s.lower()}", 0.0 if s == "U" else float(rng.uniform(0.0005, 0.004)), "probability", "annualised"),
            "turnover": est(f"decision.hedge.turnover.holdout.{s.lower()}", 0.0 if s == "U" else float(rng.uniform(1, 9)), "ratio", "x per year"),
            "avg_notional": est(f"decision.hedge.notional.holdout.{s.lower()}", 0.0 if s == "U" else 0.31, "probability", "share of portfolio"),
        }
    )
write(
    "results/decision_hedge.json",
    {
        "_meta": meta_block("decision_hedge", ["build/results/decision/hedge_metrics.parquet", "build/results/decision/hedge_diffs.parquet", "build/results/decision/hedge_paths.parquet", "build/results/decision/hedge_ratio.parquet"]),
        "status": "complete",
        "portfolio": "n500_tri",
        "metrics": mets,
        "diffs": [
            {"comparison": c, "metric": m, "diff": est(f"decision.hedge.diff_{m}.holdout.{c.replace('-', '_').lower()}", float(rng.normal(0, 0.01)), "pp_difference", "difference", -0.02, 0.02)}
            for c in ("C-S", "C-U")
            for m in ("ann_vol", "cvar5", "max_dd")
        ],
        "confirmatory": {"answer": "no", "fact_id": None},
        "paths": {"dates": hd, **paths},
        "hedge_ratio": {
            "months": month_ends,
            "S": r6(np.full(len(months), 0.31)),
            "B": r6(rng.uniform(0.6, 1.0, len(months))),
            "C": r6([0.95 if s else 0.0 for s in stress]),
            "stress_on": stress,
        },
        "cost_sensitivity": [
            {"scenario": sc, "cvar5_diff_c_s": est(f"decision.hedge.costsens.holdout.{sc}", float(rng.normal(0, 0.004)), "pp_difference", "difference")}
            for sc in ("low", "base", "high")
        ],
    },
)

p = np.clip(rng.beta(1.5, 12, nh), 0, 1)
write(
    "results/decision_model.json",
    {
        "_meta": meta_block("decision_model", ["build/results/decision/model_metrics.parquet", "build/results/decision/model_calibration.parquet", "build/results/decision/model_path.parquet", "build/results/decision/model_coefficients.parquet"]),
        "status": "complete",
        "index": "n500",
        "metrics": [
            {
                "model": m,
                "brier": est(f"decision.model.brier.holdout.{m}", float(rng.uniform(0.07, 0.09)), "statistic", "Brier"),
                "log_loss": est(f"decision.model.logloss.holdout.{m}", float(rng.uniform(0.27, 0.33)), "statistic", "log loss"),
                "auc": est(f"decision.model.auc.holdout.{m}", float(rng.uniform(0.5, 0.62)), "statistic", "AUC") if m != "climatology" else est(None, None),
            }
            for m in ("logit", "vol_only", "climatology")
        ],
        "bss": [
            {"vs": "vol_only", "value": est("decision.model.bss.holdout.vs_vol_only", -0.012, "statistic", "BSS", -0.04, 0.02)},
            {"vs": "climatology", "value": est("decision.model.bss.holdout.vs_climatology", 0.018, "statistic", "BSS", -0.01, 0.05)},
        ],
        "verdict": {"value": "no_incremental_skill", "fact_id": None},
        "calibration": [
            {"bin": b, "p_mean": (b + 0.5) / 20, "obs_rate": float(np.clip((b + 0.5) / 20 + rng.normal(0, 0.03), 0, 1)), "n": int(rng.integers(30, 90))}
            for b in range(10)
        ],
        "path": {"dates": hd, "p": r6(p), "outcome": [int(v) for v in (rng.random(nh) < p)]},
        "coefficients": [
            {"feature": f, "coef": float(rng.normal(0, 0.3)), "ci_lo": None, "ci_hi": None}
            for f in ("brent_usd_ret_1", "brent_usd_ret_5", "brent_usd_ret_20", "usdinr_ret_1", "usdinr_ret_5", "usdinr_ret_20", "equity_rvol_20")
        ],
    },
)

ep = write(
    "results/decision_replay.json",
    {
        "_meta": meta_block("decision_replay", ["build/results/decision/replay.parquet"]),
        "status": "complete",
        "episode": {
            "trigger_date": "2026-03-09",
            "episode_id": "E09",
            "magnitude": est("decision.replay.magnitude.holdout.primary", 8.7, "statistic", "% log return"),
            "selection_rule": "The holdout episode with the largest primary-trigger magnitude (frozen before the holdout was read).",
        },
        "timeline": [
            {"step": 0, "clock": "brent_close", "label": "Brent closes in London", "ts_ist": "t, ~21:30 IST", "known": "Brent-INR trigger fires on day t", "value": est(None, None)},
            {"step": 1, "clock": "fbil_fix", "label": "FBIL fixes USD/INR", "ts_ist": "t+1, ~12:00-13:00 IST", "known": "Rupee move confirmed", "value": est(None, None)},
            {"step": 2, "clock": "nse_open", "label": "NSE opens", "ts_ist": "t+1, 09:15 IST", "known": "Model probability and hedge state known", "value": est("decision.replay.prob.holdout.n500", 0.21, "probability", "probability")},
            *[
                {"step": 2 + s, "clock": "session", "label": f"Session t+{s}", "ts_ist": f"t+{s}, 15:30 IST", "known": "Realised Nifty 500 path", "value": est(None, None)}
                for s in range(1, 6)
            ],
        ],
        "path": {
            "sessions": [0, 1, 2, 3, 4, 5],
            "realised_n50": [0, -0.8, -1.9, -1.2, -2.4, -2.1],
            "realised_n500": [0, -1.1, -2.3, -1.6, -2.9, -2.6],
            "baseline_p05": [0, -1.9, -2.7, -3.3, -3.8, -4.2],
            "baseline_p25": [0, -0.6, -0.9, -1.1, -1.3, -1.4],
            "baseline_p50": [0, 0.05, 0.1, 0.15, 0.2, 0.25],
            "baseline_p75": [0, 0.7, 1.0, 1.3, 1.5, 1.7],
            "baseline_p95": [0, 1.8, 2.6, 3.2, 3.7, 4.1],
        },
    },
)

write(
    "results/decision_costs.json",
    {
        "_meta": meta_block("decision_costs", ["build/results/decision/cost_table.parquet", "docs/costs_and_regulation.md"]),
        "rows": [
            {"instrument": "Nifty futures", "cost_round_trip_bps": est("context.cost.roundtrip.base.nifty_futures", 6.5, "statistic", "bps"), "constraint": "STT on the sell leg", "domestic": "Available", "fpi": "Available", "source": "NSE circular (fixture)"},
            {"instrument": "Nifty options (bought puts)", "cost_round_trip_bps": est("context.cost.roundtrip.base.nifty_options", 18.0, "statistic", "bps"), "constraint": "STT on premium", "domestic": "Available", "fpi": "Available", "source": "NSE circular (fixture)"},
            {"instrument": "USD/INR futures", "cost_round_trip_bps": est("context.cost.roundtrip.base.usdinr_futures", 3.0, "statistic", "bps"), "constraint": "Exposure limit without underlying", "domestic": "Capped", "fpi": "Underlying needed", "source": "RBI / SEBI (fixture)"},
        ],
    },
)

# ---------------------------------------------------------------------------------
# 10. data audit, events, narrative, meta, facts, parity
# ---------------------------------------------------------------------------------

years = sorted({d.year for d in dates})
write(
    "results/data_audit.json",
    {
        "_meta": meta_block("data_audit", ["data/final/calendar_audit_summary.csv", "data/final/outlier_log.csv", "data/final/source_gap_explanations.csv", "data/final/data_dictionary.csv"]),
        "calendar": [
            {"year": str(y), "union_rows": 365, "aligned_rows": int(sum(d.year == y for d in dates)), "excluded_rows": 365 - int(sum(d.year == y for d in dates))}
            for y in years
        ]
        + [{"year": "total", "union_rows": 365 * len(years), "aligned_rows": int(dates.size), "excluded_rows": 365 * len(years) - int(dates.size)}],
        "exclusion_reasons": [
            {"code": c, "count": est(f"data.calendar.excluded.daily.{c.lower()}", v, "count", "dates")}
            for c, v in (("WEEKEND", 1200), ("NSE_HOLIDAY", 150), ("UK_HOLIDAY", 50), ("FBIL_NOT_PUBLISHED", 45), ("SOURCE_GAP", 10))
        ],
        "outliers": {
            "n_rows": est("data.outliers.rows.daily.all", 130, "count", "rows"),
            "n_excluded": est("data.outliers.excluded.daily.all", 0, "count", "rows"),
            "by_status": [{"status": "real_move_second_source", "count": 70}, {"status": "raw_confirmed_single_source", "count": 60}],
        },
        "source_gaps": {"n_explained": est("data.source_gaps.explained.daily.all", 70, "count", "gaps"), "n_candidate": 8},
        "identity_max_abs": est("data.identity.max_abs.daily.brent_inr", 4.0e-14, "statistic", "log points"),
        "dictionary": [
            {"file": "dataset_daily.csv", "column": "r_brent_usd", "unit": "log return x 100", "source": "EIA RBRTE", "derivation": "100 ln(P_t/P_t-1) on aligned dates", "timestamp": "London close"},
            {"file": "dataset_daily.csv", "column": "r_usdinr", "unit": "log return x 100", "source": "RBI to 2018-07-09, FBIL after", "derivation": "100 ln(P_t/P_t-1)", "timestamp": "Mumbai midday fixing"},
        ],
    },
)

EVENTS = [
    ("2016-11-30", "OPEC adopts Vienna production agreement", "oil supply"),
    ("2020-03-11", "WHO characterises COVID-19 as a pandemic", "global risk-off"),
    ("2020-03-24", "India announces national lockdown", "demand/macro"),
    ("2020-04-12", "OPEC+ agrees phased output cuts", "oil supply"),
    ("2022-02-24", "Russian military operations in Ukraine begin", "geopolitics"),
    ("2022-05-04", "RBI raises repo rate off-cycle", "RBI/FX policy"),
    ("2023-04-01", "Revised STT on futures and options", "Indian fiscal/fuel policy"),
    ("2026-03-11", "IEA members agree oil stock release", "oil supply"),
    ("2026-03-27", "India cuts fuel excise", "Indian fiscal/fuel policy"),
    ("2026-10-10", "RBI changes FX derivative exposure rules", "RBI/FX policy"),
]
write(
    "events.json",
    {
        "_meta": meta_block("events", ["build/results/events_display.json", "docs/event_log.csv"]),
        "selection_rule": "One event per anomaly window, largest anomaly first (fixture).",
        "events": [
            {
                "event_id": f"EV{i + 1:03d}",
                "date": d,
                "label": f"{lab}",
                "category": cat,
                "source_url": "https://example.invalid/fixture",
                "source_grade": "A",
                "window_id": f"W{i + 1:02d}",
                "status": "accepted",
            }
            for i, (d, lab, cat) in enumerate(EVENTS)
        ],
    },
)


def S(fid: str) -> str:
    """Fact sentinel, the same syntax crn.templating uses in check mode."""
    return f"⟦F:{fid}⟧{FACTS[fid]['display']}⟦/F⟧"


key = "q5.beta.daily.n500_tri.usdinr_two_factor"  # headline branch A key fact (docs/engine_api.md)
write(
    "narrative.json",
    {
        "_meta": meta_block("narrative", ["docs/headline.md", "docs/commentary.md", "docs/limitations.md", "docs/methodology.md", "docs/ai_usage_note.md", "docs/event_log.csv"]),
        "headline": {
            "branch": "rupee_not_crude",
            "sentence": (
                f"[{WATERMARK}] For every 1% the rupee weakens, the Nifty 500 moves {S(key)}% on the same day, "
                "while crude's coefficient changes sign across periods."
            ),
            "key_fact_id": key,
            "ci_fact_ids": [key],
            "action": "MONITOR",
            "action_sentence": f"[{WATERMARK}] Monitor and stress-test; no mechanical rebalance.",
            "confidence_line": f"[{WATERMARK}] Descriptive, full sample to {S('data.analytical_cutoff.daily.core')}; the decision gate did not pass.",
        },
        "commentary": [
            {"type": "h", "level": 2, "text": "What the committee should take away"},
            {"type": "p", "text": f"[{WATERMARK}] The daily correlation of USD/INR with the Nifty 500 is {S('q1.corr.daily.usdinr__n500_tri.pearson')}."},
            {"type": "ul", "items": [f"[{WATERMARK}] Placeholder bullet one.", f"[{WATERMARK}] Placeholder bullet two."]},
        ],
        "playbook": {
            "header": ["Signal state (known by the t+1 open)", "Evidence it rests on", "Action"],
            "rows": [
                ["Rupee-led stress", "H1 plus the out-of-sample hedge test", "Cut beta with Nifty futures"],
                ["Supply-driven crude spike", "H3, sector betas", "Rotate within equities"],
                ["Demand-driven crude rise", "H3", "Do nothing"],
                ["Crude crash in risk-off", "H3", "Watch the rupee signal"],
                ["Anything else", "Wide confidence intervals", "Monitor; no mechanical rebalance"],
            ],
        },
        "limitations": [{"type": "ul", "items": [f"[{WATERMARK}] Correlation is not causation.", f"[{WATERMARK}] Brent ends at the last EIA observation."]}],
        "methodology_summary": [{"type": "p", "text": f"[{WATERMARK}] Log returns x 100 on common trading dates; Fisher-z and block-bootstrap intervals."}],
        "ai_usage": [{"type": "p", "text": f"[{WATERMARK}] AI proposed candidate events; each was verified against a primary source."}],
        "event_log": {
            "header": ["event_id", "proposed_date", "proposed_title", "status", "change_or_rejection_reason"],
            "rows": [["EV001", "2016-11-30", "OPEC agreement", "accepted", ""], ["EV099", "2019-02-30", "Invented event", "rejected", "date does not exist"]],
        },
    },
)

# ---- parity cases --------------------------------------------------------------


def parity_case(cid: str, x: str, y: str, freq: str, start: str, end: str, x2: str | None = None) -> dict[str, Any]:
    if freq == "daily":
        m = (rdates >= pd.Timestamp(start)) & (rdates <= pd.Timestamp(end))
        cols = {k: v[m] for k, v in R.items()}
    else:
        t_ = LOW[freq]
        m = (t_["period_end_date"] >= pd.Timestamp(start)) & (t_["period_end_date"] <= pd.Timestamp(end))
        cols = {s: t_.loc[m, RCOL[s]].to_numpy(float) for s in SERIES}
    a, b = cols[x[2:]], cols[y[2:]]
    n = int(a.size)
    insuff: list[str] = []
    out: dict[str, Any] = {"case_id": cid, "x": x, "y": y, "freq": freq, "start": start, "end": end, "n": n}
    if n >= 20:
        r = pearson(a, b)
        lo, hi = fisher(r, n)
        out.update(pearson=r, spearman=pearson(sps.rankdata(a), sps.rankdata(b)), fisher_lo=lo, fisher_hi=hi)
    else:
        insuff += ["pearson", "spearman"]
        out.update(pearson=None, spearman=None, fisher_lo=None, fisher_hi=None)
    if n >= 30:
        out["ols_beta"] = ols1(b, a)
        if x2:
            b1, b2 = ols2(b, a, cols[x2[2:]])
            out["ols_beta2"] = {"x2": x2, "b1": b1, "b2": b2}
        else:
            out["ols_beta2"] = None
    else:
        insuff.append("ols_beta")
        out["ols_beta"] = None
        out["ols_beta2"] = None
    if n - 1 >= 20:
        out["rho_k"] = {str(k): lagged(a, b, k) for k in (-1, 0, 1)}
    else:
        insuff.append("leadlag")
        out["rho_k"] = {"-1": None, "0": None, "1": None}
    if n >= 60:
        out["rolling60_last"] = pearson(a[-60:], b[-60:])
    else:
        insuff.append("rolling60")
        out["rolling60_last"] = None
    out["expect_insufficient"] = insuff
    return out


CASES = [
    ("full_daily_oil_n50", "r_brent_usd", "r_n50", "daily", "2016-04-01", CUTOFF.isoformat(), "r_usdinr"),
    ("full_daily_fx_n500", "r_usdinr", "r_n500", "daily", "2016-04-01", CUTOFF.isoformat(), "r_brent_usd"),
    ("full_daily_inr_n500", "r_brent_inr", "r_n500", "daily", "2016-04-01", CUTOFF.isoformat(), None),
    ("full_daily_oil_fx", "r_brent_usd", "r_usdinr", "daily", "2016-04-01", CUTOFF.isoformat(), None),
    ("precovid_daily_oil_n500", "r_brent_usd", "r_n500", "daily", "2016-04-01", "2020-02-14", "r_usdinr"),
    ("covid_daily_fx_n50", "r_usdinr", "r_n50", "daily", "2020-02-15", "2020-06-30", "r_brent_usd"),
    ("ru2022_daily_oil_n500", "r_brent_usd", "r_n500", "daily", "2022-01-01", "2022-12-31", "r_usdinr"),
    ("wa2026_daily_inr_n50", "r_brent_inr", "r_n50", "daily", "2026-01-01", CUTOFF.isoformat(), None),
    ("holdout_daily_fx_n500", "r_usdinr", "r_n500", "daily", "2024-01-01", CUTOFF.isoformat(), "r_brent_usd"),
    ("full_weekly_oil_n50", "r_brent_usd", "r_n50", "weekly", "2016-04-01", CUTOFF.isoformat(), "r_usdinr"),
    ("full_weekly_fx_n500", "r_usdinr", "r_n500", "weekly", "2016-04-01", CUTOFF.isoformat(), "r_brent_usd"),
    ("holdout_weekly_inr_n500", "r_brent_inr", "r_n500", "weekly", "2024-01-01", CUTOFF.isoformat(), None),
    ("full_monthly_oil_n500", "r_brent_usd", "r_n500", "monthly", "2016-04-01", CUTOFF.isoformat(), "r_usdinr"),
    ("full_monthly_fx_n50", "r_usdinr", "r_n50", "monthly", "2016-04-01", CUTOFF.isoformat(), "r_brent_usd"),
    ("precovid_monthly_inr_n50", "r_brent_inr", "r_n50", "monthly", "2016-04-01", "2020-02-14", None),
    ("covid_weekly_oil_n500", "r_brent_usd", "r_n500", "weekly", "2020-02-15", "2020-06-30", None),
    # tiny selections of exactly 5, 20, 30 and 59 sessions (the guard boundaries)
    *[
        (f"tiny{k}_daily", x_, y_, "daily", iso(rdates[i0]), iso(rdates[i0 + k - 1]), x2_)
        for k, i0, x_, y_, x2_ in (
            (5, 1300, "r_brent_usd", "r_n50", None),
            (20, 1310, "r_usdinr", "r_n500", None),
            (30, 1400, "r_brent_usd", "r_n500", "r_usdinr"),
            (59, 700, "r_brent_inr", "r_n500", "r_usdinr"),
        )
    ],
    ("short_monthly", "r_brent_usd", "r_n50", "monthly", "2025-01-01", "2026-06-30", None),
]
write(
    "parity_cases.json",
    {
        "_meta": meta_block("parity_cases", ["computed by dashboard/fixtures/make_fixture.py (fixture) / crn.export.dashboard_data (real)"]),
        "tolerance": 1e-9,
        "cases": [parity_case(*c) for c in CASES],
    },
)

# facts last, so every fact registered above is included
facts_payload = {"facts": {k: FACTS[k] for k in sorted(FACTS)}}
write("facts.json", facts_payload)
facts_bytes = (OUT / "facts.json").read_bytes()
sha = hashlib.sha256(facts_bytes).hexdigest()

SOURCES = [
    ("brent_usd", "Brent crude (USD/bbl)", "U.S. Energy Information Administration", "EIA RBRTE daily spot", "https://www.eia.gov/dnav/pet/hist/RBRTEd.htm", "European trading-day closing spot", "USD/bbl", "Local copy only; manifest entry ships", ["R-001"]),
    ("usdinr", "USD/INR reference rate", "RBI (to 2018-07-09) and FBIL (from 2018-07-10)", "RBI reference rate; FBIL USD/INR", "https://www.fbil.org.in/", "Mumbai fixing, about 11:30-12:30 IST", "INR per USD", "Raw data local; FBIL redistribution needs a licence", ["R-001"]),
    ("n50", "Nifty 50 TRI and PRI", "NSE Indices", "NIFTY 50 historical data", "https://www.niftyindices.com/reports/historical-data", "15:30 IST close", "index points", "Raw data local; NSE terms forbid automated collection", ["R-001"]),
    ("n500", "Nifty 500 TRI and PRI", "NSE Indices", "NIFTY 500 historical data", "https://www.niftyindices.com/reports/historical-data", "15:30 IST close", "index points", "Raw data local; NSE terms forbid automated collection", ["R-001"]),
    ("brent_inr", "Brent crude (INR/bbl)", "Derived", "brent_usd x usdinr on common dates", "-", "Mixed: Brent close x Mumbai fixing", "INR/bbl", "Inherits the restrictions of its inputs", ["R-001"]),
]
write(
    "meta.json",
    {
        "_meta": meta_block("meta", ["build/facts/facts.json", "build/facts/facts.lock.json", "build/results/cutoffs.json", "config/sources.yaml", "config/study.yaml"]),
        "title": "Crude, Rupee and Nifty Correlation Dashboard",
        "data_source": "fixture",
        "watermark": WATERMARK,
        "frozen": False,
        "facts_sha256": sha,
        "facts_lock": None,
        "n_facts": len(FACTS),
        "build_time_ist": "2026-12-04T00:00:00+05:30",
        "git_commit": None,
        "git_dirty": False,
        "analysis_start": ANALYSIS_START.isoformat(),
        "analytical_cutoff": CUTOFF.isoformat(),
        "cutoff_fact_id": "data.analytical_cutoff.daily.core",
        "dev_end": DEV_END.isoformat(),
        "holdout_start": HOLDOUT_START.isoformat(),
        "native_latest": [
            {"series": s, "label": lab, "date": d, "fact_id": f"data.native_latest.daily.{s}"} for s, (lab, d) in NATIVE.items()
        ],
        "sources": [
            {"series": s, "label": lab, "publisher": pub, "source_id": sid, "url": url, "timestamp_note": ts, "unit": u, "licence_note": lic, "r_ids": rids}
            for s, lab, pub, sid, url, ts, u, lic, rids in SOURCES
        ],
        "licence_notes": [WATERMARK, "Licensed raw data never enters this file; see LICENSING.md."],
        "placeholders": [],
        "fx_sign_phrase": "USD/INR is INR per 1 USD; a positive return means the rupee weakens.",
        "annual_caveat": "n = 10 years; |r| must exceed 0.63 to be significant at 5%",
    },
)

total = sum(f.stat().st_size for f in OUT.rglob("*.json"))
print(f"fixture: {len(list(OUT.rglob('*.json')))} files, {len(FACTS)} facts, {total / 1e6:.2f} MB in {OUT}")
