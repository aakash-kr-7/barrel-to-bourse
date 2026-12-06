"""Verify the private evaluator package from its compiled data using Python alone."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from datetime import date
from pathlib import Path
from statistics import NormalDist, fmean

HEADLINE = "q5.beta.daily.n500_tri.usdinr_two_factor"
SERIES = ("brent_usd", "usdinr", "n500_tri", "brent_inr")
TOL = 1e-10


def sha256(path: Path) -> str:
    """Hash bytes exactly as they were shipped."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_manifest(dataset: Path) -> int:
    """Require every shipped dataset file to match its manifest entry."""
    manifest = dataset / "manifest.sha256"
    if not manifest.is_file():
        raise ValueError(
            "data/final/manifest.sha256 is missing. Run from the extracted evaluator ZIP."
        )

    verified: set[str] = set()
    for entry in manifest.read_text(encoding="utf-8").splitlines():
        digest, name = entry.split("  ", 1)
        if Path(name).name != name or name == manifest.name or name in verified:
            raise ValueError(f"Invalid compiled-data manifest entry: {name}")
        if sha256(dataset / name) != digest:
            raise ValueError(f"Compiled data hash mismatch: {name}")
        verified.add(name)
    actual = {path.name for path in dataset.iterdir() if path.is_file() and path != manifest}
    if "dataset_daily.csv" not in verified or verified != actual:
        raise ValueError("Compiled-data manifest does not cover the files in data/final.")
    return len(verified)


def read_returns(path: Path) -> tuple[list[tuple[float, float, float]], float]:
    """Recompute headline inputs from consecutive aligned levels and verify the return identity."""
    study: list[tuple[float, float, float]] = []
    worst_identity = 0.0
    previous: list[float] = []
    previous_date = date.min
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            today = date.fromisoformat(row["date"])
            if today <= previous_date:
                raise ValueError(f"Daily dates must be strictly increasing: {today}")
            levels = [float(row[key]) for key in SERIES]
            if not all(math.isfinite(level) and level > 0 for level in levels):
                raise ValueError(f"Invalid aligned level on {today}")
            if previous:
                recomputed = [
                    100.0 * math.log(level / base)
                    for level, base in zip(levels, previous, strict=True)
                ]
                for key, ret in zip(SERIES, recomputed, strict=True):
                    if not math.isclose(float(row[f"r_{key}"]), ret, rel_tol=0, abs_tol=TOL):
                        raise ValueError(f"Shipped {key} return mismatch on {today}")
                brent, rupee, equity, brent_inr = recomputed
                worst_identity = max(worst_identity, abs(brent_inr - (brent + rupee)))
                if row["in_sample"] == "True":
                    study.append((brent, rupee, equity))
                elif row["in_sample"] != "False":
                    raise ValueError(f"Invalid in-sample flag on {today}")
            previous, previous_date = levels, today
    if worst_identity > TOL:
        raise ValueError(
            f"Brent-in-rupees return identity residual {worst_identity:.3e} exceeds {TOL:g}"
        )
    return study, worst_identity


def fit_fx(rows: list[tuple[float, float, float]]) -> tuple[float, float, float]:
    """OLS with an intercept and the frozen Bartlett-weighted Newey-West normal interval."""
    n = len(rows)
    if n <= 4:
        raise ValueError("Too few study rows for two-factor regression.")
    # Centering accounts for the intercept; solve the two normal equations.
    raw_oil, raw_fx, raw_equity = zip(*rows, strict=True)
    mean_oil, mean_fx, mean_equity = fmean(raw_oil), fmean(raw_fx), fmean(raw_equity)
    oil = [x - mean_oil for x in raw_oil]
    fx = [x - mean_fx for x in raw_fx]
    equity = [x - mean_equity for x in raw_equity]
    oo = math.fsum(x * x for x in oil)
    ff = math.fsum(x * x for x in fx)
    of = math.fsum(x * z for x, z in zip(oil, fx, strict=True))
    oy = math.fsum(x * y for x, y in zip(oil, equity, strict=True))
    fy = math.fsum(x * y for x, y in zip(fx, equity, strict=True))
    determinant = oo * ff - of**2
    if determinant <= 0:
        raise ValueError("The two factors are collinear.")
    beta_oil = (ff * oy - of * fy) / determinant
    beta_fx = (oo * fy - of * oy) / determinant

    # Project residual scores onto the FX row of the inverse design cross-product.
    score = [
        (y - beta_oil * x - beta_fx * z) * (oo * z - of * x) / determinant
        for x, z, y in zip(oil, fx, equity, strict=True)
    ]
    lags = max(1, math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)))
    variance = math.fsum(s * s for s in score)
    for lag in range(1, lags + 1):
        autocovariance = math.fsum(a * b for a, b in zip(score[lag:], score[:-lag], strict=True))
        variance += 2 * (1 - lag / (lags + 1)) * autocovariance
    half_width = NormalDist().inv_cdf(0.975) * math.sqrt(variance)
    return beta_fx, beta_fx - half_width, beta_fx + half_width


def main() -> None:
    """Print the independently reproduced headline and its integrity checks."""
    root = Path(__file__).resolve().parent
    dataset = root / "data" / "final"
    facts = root / "build" / "facts"
    try:
        checked = verify_manifest(dataset)
        lock = json.loads((facts / "facts.lock.json").read_text(encoding="utf-8"))
        if sha256(facts / "facts.json") != lock["sha256"]:
            raise ValueError("Fact registry does not match its SHA-256 lock.")
        registry = json.loads((facts / "facts.json").read_text(encoding="utf-8"))["facts"]
        frozen = registry[HEADLINE]
        study, identity = read_returns(dataset / "dataset_daily.csv")
        beta, low, high = fit_fx(study)
        matches = all(
            math.isclose(value, frozen[key], rel_tol=0, abs_tol=TOL)
            for key, value in (("value", beta), ("ci_low", low), ("ci_high", high))
        )
        if not matches or len(study) != frozen["n"]:
            raise ValueError(f"Reproduced estimate or sample differs from {HEADLINE}.")
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"Verification failed: {error}") from error

    print(f"Daily rupee sensitivity: {beta:+.2f}% Nifty 500 return per 1% weaker rupee,")
    print(f"with Brent held fixed (95% CI {low:+.2f}% to {high:+.2f}%; n = {len(study):,}).")
    print(f"Maximum Brent-in-rupees log-return identity residual: {identity:.3e}")
    print(f"Compiled-data SHA-256 manifest: PASS ({checked} files)")
    print(f"Fact registry SHA-256: PASS ({lock['sha256']})")


if __name__ == "__main__":
    main()
