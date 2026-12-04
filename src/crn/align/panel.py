"""B3/B4 aligned daily panel, the native NSE panel and the Brent-INR identity.

Rules: inner join of the four core series on dates where each has a native
observation [D-003]; returns are 100 x ln(P_t / P_{t-1}) on consecutive aligned
rows, so one return can span a holiday (``gap_days`` says how far) [D-002];
nothing is forward-filled. Controls are attached on the same dates and are NaN
(with a flag) where their market was closed: they never shorten the panel.

USD/INR is INR per 1 USD; a positive return means the rupee weakens.
"""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

CORE_LEVELS = ("brent_usd", "usdinr", "n50_tri", "n500_tri")
LEVELS = (
    "brent_usd",
    "usdinr",
    "brent_inr",
    "n50_tri",
    "n500_tri",
    "n50_pri",
    "n500_pri",
)
CONTROL_LEVELS = ("usd_broad",)
RETURN_LEVELS = (*LEVELS, *CONTROL_LEVELS)
INDICES = ("n50", "n500")
IDENTITY_TOL = 1e-10


class IdentityError(AssertionError):
    """r_brent_inr != r_brent_usd + r_usdinr beyond tolerance."""


def log_ret(cur: pd.Series, prev: pd.Series) -> pd.Series:
    return 100.0 * np.log(cur / prev)


def _src(df: pd.DataFrame) -> pd.Series:
    return df["source_file"].astype(str) + "#" + df["source_row"].astype(str)


def build_aligned(
    s: dict[str, pd.DataFrame],
    analysis_start: dt.date,
    cutoff: dt.date,
    download_start: dt.date,
) -> pd.DataFrame:
    """Aligned daily panel on common core dates from download_start to cutoff.

    ``s`` maps series id to its interim frame (date, value or OHLC, provenance).
    """
    core = None
    for sid in CORE_LEVELS:
        d = s[sid][["date", "value"]].rename(columns={"value": sid})
        d[f"src_{sid}"] = _src(s[sid])
        core = d if core is None else core.merge(d, on="date", how="inner")
    assert core is not None
    p = core.loc[
        (core["date"] >= pd.Timestamp(download_start)) & (core["date"] <= pd.Timestamp(cutoff))
    ]
    p = p.sort_values("date").reset_index(drop=True)
    p["brent_inr"] = p["brent_usd"] * p["usdinr"]
    adm = s["usdinr"].set_index("date")["administrator"]
    p["usdinr_administrator"] = p["date"].map(adm)
    for idx in INDICES:
        pri = s[f"{idx}_pri"]
        add = pri[["date", "open", "close", "ohlc_ok"]].rename(
            columns={"open": f"{idx}_open", "close": f"{idx}_pri", "ohlc_ok": f"{idx}_ohlc_ok"}
        )
        add[f"src_{idx}_pri"] = _src(pri)
        p = p.merge(add, on="date", how="left", validate="one_to_one")
        if p[f"{idx}_pri"].isna().any():
            raise ValueError(f"{idx}_pri missing on an aligned date (TRI and PRI calendars differ)")
    ub = s["usd_broad"][["date", "value"]].rename(columns={"value": "usd_broad"})
    ub["src_usd_broad"] = _src(s["usd_broad"])
    p = p.merge(ub, on="date", how="left", validate="one_to_one")
    p["usd_broad_missing"] = p["usd_broad"].isna()
    p["src_usd_broad"] = p["src_usd_broad"].fillna("")

    p["gap_days"] = p["date"].diff().dt.days.astype("Int64")
    for lv in RETURN_LEVELS:
        p[f"r_{lv}"] = log_ret(p[lv], p[lv].shift(1))
    p = _open_components(p, s)
    p["in_sample"] = (p["date"] >= pd.Timestamp(analysis_start)) & (
        p["date"] <= pd.Timestamp(cutoff)
    )
    return p


def _open_components(p: pd.DataFrame, s: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Overnight and intraday PRI components with P01's eligibility rule [D-029, D-042].

    * ``<idx>_open_valid``: the day's OHLC passes the consistency rule (finite,
      positive, low <= min(open, close) <= max(open, close) <= high).
    * ``<idx>_gap_valid``: open_valid, the previous aligned row exists, is the
      immediately previous native NSE session and its PRI close is valid.
    * ``r_<idx>_intraday`` = 100 ln(close_t / open_t) where open_valid.
    * ``r_<idx>_overnight`` = 100 ln(open_t / close_{t-1}) where gap_valid.
    * ``<idx>_open_eq_prev_close``: open equals the previous native close at
      published precision (kept in the primary split; a sensitivity drops it).
    """
    for idx in INDICES:
        nat = s[f"{idx}_pri"].sort_values("date").reset_index(drop=True)
        prev_native = pd.Series(nat["date"].shift(1).to_numpy(), index=nat["date"])
        prev_close_native = pd.Series(nat["close"].shift(1).to_numpy(), index=nat["date"])
        pn = p["date"].map(prev_native)
        pc_native = p["date"].map(prev_close_native)
        prev_aligned = p["date"].shift(1)
        open_valid = p[f"{idx}_ohlc_ok"].fillna(False).astype(bool)
        adjacent = prev_aligned.notna() & (pn == prev_aligned)
        gap_valid = open_valid & adjacent & pc_native.notna() & (pc_native > 0)
        p[f"{idx}_open_valid"] = open_valid
        p[f"{idx}_gap_valid"] = gap_valid.astype(bool)
        p[f"{idx}_open_eq_prev_close"] = (
            (p[f"{idx}_open"].round(2) == pc_native.round(2)) & pc_native.notna()
        ).astype(bool)
        p[f"r_{idx}_intraday"] = log_ret(p[f"{idx}_pri"], p[f"{idx}_open"]).where(open_valid)
        p[f"r_{idx}_overnight"] = log_ret(p[f"{idx}_open"], pc_native).where(gap_valid)
    return p


def build_native_nse(
    s: dict[str, pd.DataFrame],
    aligned_dates: set[pd.Timestamp],
    analysis_start: dt.date,
    cutoff: dt.date,
) -> pd.DataFrame:
    """Nifty on its own NSE calendar (every native session, no other series needed)."""
    out = None
    for idx in INDICES:
        pri = s[f"{idx}_pri"].sort_values("date")
        tri = s[f"{idx}_tri"].sort_values("date")
        d = pri[["date", "open", "high", "low", "close", "ohlc_ok"]].rename(
            columns={
                "open": f"{idx}_open",
                "high": f"{idx}_high",
                "low": f"{idx}_low",
                "close": f"{idx}_pri",
                "ohlc_ok": f"{idx}_open_valid",
            }
        )
        d[f"src_{idx}_pri"] = _src(pri).to_numpy()
        t = tri[["date", "value"]].rename(columns={"value": f"{idx}_tri"})
        t[f"src_{idx}_tri"] = _src(tri).to_numpy()
        d = d.merge(t, on="date", how="outer", validate="one_to_one")
        out = d if out is None else out.merge(d, on="date", how="outer", validate="one_to_one")
    assert out is not None
    out = out.sort_values("date").reset_index(drop=True)
    out["gap_days"] = out["date"].diff().dt.days.astype("Int64")
    for idx in INDICES:
        for lv in (f"{idx}_tri", f"{idx}_pri"):
            out[f"r_{lv}"] = log_ret(out[lv], out[lv].shift(1))
        ok = out[f"{idx}_open_valid"].fillna(False).astype(bool)
        prev_ok = out[f"{idx}_pri"].shift(1).notna()
        out[f"{idx}_open_valid"] = ok
        out[f"{idx}_open_eq_prev_close"] = (
            out[f"{idx}_open"].round(2) == out[f"{idx}_pri"].shift(1).round(2)
        ).astype(bool)
        out[f"r_{idx}_overnight"] = log_ret(out[f"{idx}_open"], out[f"{idx}_pri"].shift(1)).where(
            ok & prev_ok
        )
        out[f"r_{idx}_intraday"] = log_ret(out[f"{idx}_pri"], out[f"{idx}_open"]).where(ok)
    out["in_aligned_panel"] = out["date"].isin(aligned_dates)
    out["in_sample"] = (out["date"] >= pd.Timestamp(analysis_start)) & (
        out["date"] <= pd.Timestamp(cutoff)
    )
    return out


def identity_residual(df: pd.DataFrame) -> pd.Series:
    """r_brent_inr - (r_brent_usd + r_usdinr) on rows where all three exist."""
    return df["r_brent_inr"] - (df["r_brent_usd"] + df["r_usdinr"])


def check_identity(df: pd.DataFrame, tol: float = IDENTITY_TOL) -> float:
    """Raise IdentityError if any row breaks the log identity; return the max residual."""
    res = identity_residual(df)
    both = df[["r_brent_inr", "r_brent_usd", "r_usdinr"]].notna().all(axis=1)
    if (df[["r_brent_inr", "r_brent_usd", "r_usdinr"]].notna().any(axis=1) & ~both).any():
        raise IdentityError("identity inputs are partially missing on some rows")
    worst = float(res[both].abs().max()) if both.any() else 0.0
    if worst > tol:
        raise IdentityError(f"Brent-INR identity broken: max |residual| = {worst:.3e} > {tol}")
    return worst
