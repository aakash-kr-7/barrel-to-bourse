"""HAC regressions, the nested Q5 specifications and rolling two-factor betas.

methodology.md §c (HAC lag rule) and §d (Q5) [D-011, D-053].

* Newey-West covariance with the Newey-West (1994) rule of thumb
  L = floor(4 * (n / 100) ** (2 / 9)) [R-048].
* Four nested specs: Brent-USD only, Brent-INR only, USD/INR only, and the
  unconstrained two-factor model Brent-USD + USD/INR. Because
  r_brent_inr = r_brent_usd + r_usdinr exactly in logs, "Brent-INR only" is the
  two-factor model under the restriction beta_oil = beta_fx [D-011].
* Wald test of beta_oil = beta_fx with the HAC covariance (chi-square, 1 df),
  plus the classical F and likelihood-ratio comparison of the restricted
  (Brent-INR only) against the unrestricted model, built from the two SSRs.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats as sps

from crn.stats._base import Estimate


def nw_lags(n: int) -> int:
    """Newey-West (1994) automatic lag: floor(4 (n/100)^(2/9)), at least 1 [D-053]."""
    if n <= 1:
        return 0
    return max(1, int(math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0))))


@dataclass(frozen=True)
class RegResult:
    """One OLS fit with HAC standard errors."""

    params: Mapping[str, float]
    se: Mapping[str, float]
    pvalues: Mapping[str, float]
    n: int
    k: int
    r2: float
    adj_r2: float
    aic: float
    bic: float
    ssr: float
    hac_lags: int
    cov: pd.DataFrame = field(compare=False, repr=False)
    resid: pd.Series = field(compare=False, repr=False)

    def beta(self, name: str, level: float = 0.95) -> Estimate:
        """Coefficient ``name`` with its HAC normal interval."""
        b, s = float(self.params[name]), float(self.se[name])
        z = float(sps.norm.ppf(0.5 + level / 2.0))
        return Estimate(
            b,
            b - z * s,
            b + z * s,
            self.n,
            f"ols/hac_nw{self.hac_lags}",
            {"se": s, "p": float(self.pvalues[name])},
        )


def _clean(y: pd.Series, X: pd.DataFrame) -> tuple[pd.Series, pd.DataFrame]:
    df = pd.concat([y.rename("__y__"), X], axis=1).dropna()
    return df["__y__"], df.drop(columns="__y__")


def ols_hac(
    y: pd.Series,
    X: pd.DataFrame,
    *,
    lags: int | None = None,
    const: bool = True,
    cov: str = "hac",
) -> RegResult:
    """OLS of y on X (plus a constant) with Newey-West HAC covariance.

    Rows with any NaN are dropped. ``lags`` defaults to :func:`nw_lags` (n).
    ``cov="classical"`` gives the non-robust covariance (tests and teaching only).
    AIC/BIC are statsmodels' Gaussian log-likelihood versions; adjusted R² as usual.
    """
    yy, XX = _clean(y, X)
    n = len(yy)
    if n <= XX.shape[1] + 2:
        raise ValueError(f"too few observations ({n}) for {XX.shape[1]} regressors")
    L = nw_lags(n) if lags is None else int(lags)
    Xc = sm.add_constant(XX, has_constant="add") if const else XX
    model = sm.OLS(yy.to_numpy(), Xc)
    if cov == "hac":
        fit = model.fit(cov_type="HAC", cov_kwds={"maxlags": L})
    elif cov == "classical":  # homoskedastic s^2 (X'X)^-1; used by the SSR fixture test
        fit, L = model.fit(), 0
    else:
        raise ValueError(f"cov must be 'hac' or 'classical', got {cov!r}")
    names = list(Xc.columns)
    cov = pd.DataFrame(np.asarray(fit.cov_params()), index=names, columns=names)
    return RegResult(
        params=MappingProxyType(dict(zip(names, map(float, fit.params), strict=True))),
        se=MappingProxyType(dict(zip(names, map(float, fit.bse), strict=True))),
        pvalues=MappingProxyType(dict(zip(names, map(float, fit.pvalues), strict=True))),
        n=n,
        k=len(names),
        r2=float(fit.rsquared),
        adj_r2=float(fit.rsquared_adj),
        aic=float(fit.aic),
        bic=float(fit.bic),
        ssr=float(fit.ssr),
        hac_lags=L,
        cov=cov,
        resid=pd.Series(np.asarray(fit.resid), index=yy.index),
    )


def wald_equal(res: RegResult, a: str, b: str) -> Estimate:
    """HAC Wald test of beta_a = beta_b: point = beta_a - beta_b, extras chi2 and p.

    The interval is the HAC normal interval of the difference [D-011].
    """
    d = float(res.params[a]) - float(res.params[b])
    var = float(res.cov.loc[a, a] + res.cov.loc[b, b] - 2.0 * res.cov.loc[a, b])
    se = math.sqrt(max(var, 0.0))
    chi2 = d * d / var if var > 0 else float("inf")
    p = float(sps.chi2.sf(chi2, 1))
    z = float(sps.norm.ppf(0.975))
    return Estimate(d, d - z * se, d + z * se, res.n, "wald_hac_chi2_1", {"chi2": chi2, "p": p})


def ols_r2(y: np.ndarray, X: np.ndarray) -> float:
    """R² of an intercept OLS fit on finite rows, without covariance estimation."""
    design = sm.add_constant(X, has_constant="add")
    if np.linalg.matrix_rank(design) < design.shape[1] or np.ptp(y) == 0:
        return math.nan
    return float(sm.OLS(y, design).fit().rsquared)


def nested_f_lr(restricted: RegResult, unrestricted: RegResult) -> dict[str, float]:
    """Classical F and LR statistics from the two SSRs (same sample required)."""
    if restricted.n != unrestricted.n:
        raise ValueError("restricted and unrestricted fits use different samples")
    q = unrestricted.k - restricted.k
    if q <= 0:
        raise ValueError("unrestricted model must have more parameters")
    n, k = unrestricted.n, unrestricted.k
    f = ((restricted.ssr - unrestricted.ssr) / q) / (unrestricted.ssr / (n - k))
    lr = n * math.log(restricted.ssr / unrestricted.ssr)
    return {
        "q": float(q),
        "f": float(f),
        "f_p": float(sps.f.sf(f, q, n - k)),
        "lr": float(lr),
        "lr_p": float(sps.chi2.sf(lr, q)),
    }


@dataclass(frozen=True)
class Q5Result:
    """The four nested specifications for one equity series and frequency."""

    oil_only: RegResult
    inr_only: RegResult
    fx_only: RegResult
    two_factor: RegResult
    wald: Estimate
    nested: Any  # dict[str, float]

    def table(self) -> pd.DataFrame:
        rows = []
        for name, r in (
            ("brent_usd_only", self.oil_only),
            ("brent_inr_only", self.inr_only),
            ("usdinr_only", self.fx_only),
            ("two_factor", self.two_factor),
        ):
            rows.append(
                {
                    "spec": name,
                    "n": r.n,
                    "r2": r.r2,
                    "adj_r2": r.adj_r2,
                    "aic": r.aic,
                    "bic": r.bic,
                    "hac_lags": r.hac_lags,
                }
            )
        return pd.DataFrame(rows)


def q5_specs(
    df: pd.DataFrame,
    y: str,
    *,
    oil: str = "r_brent_usd",
    fx: str = "r_usdinr",
    inr: str = "r_brent_inr",
    lags: int | None = None,
) -> Q5Result:
    """Fit the four Q5 specs on the SAME rows (complete in y, oil, fx, inr).

    methodology.md §d [D-011]. The Wald test is on the two-factor fit; the
    F/LR comparison is Brent-INR-only (restricted) versus two-factor.
    """
    d = df[[y, oil, fx, inr]].dropna()
    L = nw_lags(len(d)) if lags is None else lags
    oil_only = ols_hac(d[y], d[[oil]], lags=L)
    inr_only = ols_hac(d[y], d[[inr]], lags=L)
    fx_only = ols_hac(d[y], d[[fx]], lags=L)
    two = ols_hac(d[y], d[[oil, fx]], lags=L)
    return Q5Result(
        oil_only=oil_only,
        inr_only=inr_only,
        fx_only=fx_only,
        two_factor=two,
        wald=wald_equal(two, oil, fx),
        nested=MappingProxyType(nested_f_lr(inr_only, two)),
    )


def rolling_betas(
    y: pd.Series,
    X: pd.DataFrame,
    *,
    window: int = 252,
    lags: int | None = None,
    level: float = 0.95,
    skip_singular: bool = False,
) -> pd.DataFrame:
    """Rolling-window OLS betas with HAC bands; row t uses rows t-window+1..t.

    Returns columns ``<name>``, ``<name>_lo``, ``<name>_hi`` per regressor and
    ``n``; rows before a full window are NaN (point-in-time: no future rows).
    With ``skip_singular``, constant targets and rank-deficient designs yield NaN.
    """
    yy, XX = _clean(y, X)
    names = list(XX.columns)
    cols = {
        c: np.full(len(yy), np.nan)
        for c in [*names, *(f"{c}_lo" for c in names), *(f"{c}_hi" for c in names)]
    }
    z = float(sps.norm.ppf(0.5 + level / 2.0))
    L = nw_lags(window) if lags is None else lags
    for end in range(window, len(yy) + 1):
        segment = slice(end - window, end)
        target, design = yy.iloc[segment], XX.iloc[segment]
        if skip_singular:
            matrix = sm.add_constant(design.to_numpy(), has_constant="add")
            if target.nunique() < 2 or np.linalg.matrix_rank(matrix) < matrix.shape[1]:
                continue
        r = ols_hac(target, design, lags=L)
        for c in names:
            b, s = r.params[c], r.se[c]
            cols[c][end - 1] = b
            cols[f"{c}_lo"][end - 1] = b - z * s
            cols[f"{c}_hi"][end - 1] = b + z * s
    out = pd.DataFrame(cols, index=yy.index)
    out["n"] = window
    return out


def regress_many(
    y: pd.Series, designs: Sequence[pd.DataFrame], lags: int | None = None
) -> list[RegResult]:
    """Convenience: fit several designs on y (each drops its own NaN rows)."""
    return [ols_hac(y, X, lags=lags) for X in designs]
