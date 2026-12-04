"""Brent-INR variance anatomy (methodology.md §d) [D-011, D-076].

Because r_inr = r_oil + r_fx exactly, var(inr) = var(oil) + var(fx) + 2 cov(oil, fx),
and the FX share of Brent-INR variance is

    share_fx = [var(fx) + cov(oil, fx)] / var(inr)

(the oil share is the complement). corr(Brent-INR, Brent-USD) shows how close
"crude in rupees" is to "crude in dollars".
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from crn.stats._base import pairwise_complete
from crn.stats.corr import pearson


@dataclass(frozen=True)
class VarianceAnatomy:
    var_oil: float
    var_fx: float
    cov_oil_fx: float
    var_inr: float
    share_fx: float
    share_oil: float
    var_ratio_oil_to_fx: float
    corr_inr_oil: float
    identity_max_abs: float
    n: int


def brent_inr_anatomy(r_oil: object, r_fx: object, r_inr: object | None = None) -> VarianceAnatomy:
    """Decompose var(r_brent_inr) into oil and FX parts (sample moments, ddof=1).

    If ``r_inr`` is given it is checked against r_oil + r_fx (max |residual|
    reported); otherwise it is built from the identity.
    """
    o, f = pairwise_complete(r_oil, r_fx)
    if r_inr is None:
        inr = o + f
        resid = 0.0
    else:
        a = np.column_stack(
            [np.asarray(r_oil, float), np.asarray(r_fx, float), np.asarray(r_inr, float)]
        )
        a = a[np.isfinite(a).all(axis=1)]
        o, f, inr = a[:, 0], a[:, 1], a[:, 2]
        resid = float(np.max(np.abs(inr - o - f))) if inr.size else 0.0
    c = np.cov(np.vstack([o, f, inr]), ddof=1)
    var_o, var_f, cov_of, var_i = float(c[0, 0]), float(c[1, 1]), float(c[0, 1]), float(c[2, 2])
    share_fx = (var_f + cov_of) / var_i
    return VarianceAnatomy(
        var_oil=var_o,
        var_fx=var_f,
        cov_oil_fx=cov_of,
        var_inr=var_i,
        share_fx=share_fx,
        share_oil=1.0 - share_fx,
        var_ratio_oil_to_fx=var_o / var_f,
        corr_inr_oil=pearson(inr, o),
        identity_max_abs=resid,
        n=int(o.size),
    )
