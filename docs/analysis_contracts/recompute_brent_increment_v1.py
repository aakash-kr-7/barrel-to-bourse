"""Independent recompute of the brent-increment-v1 primary point estimates.

Shares no code with crn: Python standard library plus pyarrow's Parquet reader only.
Recomputes the development thresholds, the four cells, the native next-open outcome, the
loss counts and the dual-minus-FX-only risk differences for both indices, then compares
them with build/results/brent_increment/evidence.json.

Run from the repository root:  python -I docs/analysis_contracts/recompute_brent_increment_v1.py
"""

from __future__ import annotations

import csv
import json
import math
import sys
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path.cwd()
CUTOFF = date(2026, 11, 27)
DEV = (date(2016, 4, 1), date(2023, 12, 31))
START = date(2016, 4, 1)


def quantile(values: list[float], q: float) -> float:
    """Linear interpolation between order statistics (NumPy's default)."""
    v = sorted(values)
    h = (len(v) - 1) * q
    lo = math.floor(h)
    return v[lo] + (h - lo) * (v[min(lo + 1, len(v) - 1)] - v[lo])


def as_date(x: object) -> date:
    return x.date() if hasattr(x, "date") else date.fromisoformat(str(x)[:10])


def main() -> None:
    rows = list(csv.DictReader((ROOT / "data/final/dataset_daily.csv").open(encoding="utf-8")))
    aligned = [r for r in rows if r["in_sample"] in ("True", "true", "1")]
    fl = lambda s: float(s) if s not in ("", "nan", "NaN") else math.nan  # noqa: E731

    dev = [r for r in aligned if DEV[0] <= date.fromisoformat(r["date"][:10]) <= DEV[1]]
    thr = {s: quantile([fl(r[s]) for r in dev if not math.isnan(fl(r[s]))], 0.95)
           for s in ("r_brent_usd", "r_usdinr")}

    t = pq.read_table(ROOT / "data/final/dataset_daily_native_nse.parquet").to_pydict()
    nd = [as_date(d) for d in t["date"]]
    npos = {d: i for i, d in enumerate(nd)}

    def outcome(idx: str, p: int) -> float:
        if p + 5 >= len(nd) or nd[p + 5] > CUTOFF or not t[f"{idx}_open_valid"][p + 1]:
            return math.nan
        o, c = t[f"{idx}_open"][p + 1], t[f"{idx}_pri"][p + 5]
        if o is None or c is None:
            return math.nan
        return (c / o - 1.0) * 100.0

    tally: dict[str, dict[str, list[int]]] = {}
    for r in aligned:
        d = date.fromisoformat(r["date"][:10])
        if d < START or d not in npos:
            continue
        p = npos[d]
        outs = {i: outcome(i, p) for i in ("n500", "n50")}
        if any(math.isnan(v) for v in outs.values()):
            continue
        b = fl(r["r_brent_usd"]) >= thr["r_brent_usd"]
        f = fl(r["r_usdinr"]) >= thr["r_usdinr"]
        cell = "dual" if b and f else "fx_only" if f else "oil_only" if b else "neither"
        c = tally.setdefault(cell, {"n500": [0, 0], "n50": [0, 0]})
        for i, v in outs.items():
            c[i][0] += 1
            c[i][1] += int(v <= -2.0)

    rate = lambda cell, i: tally[cell][i][1] / tally[cell][i][0]  # noqa: E731
    mine = {i: 100.0 * (rate("dual", i) - rate("fx_only", i)) for i in ("n500", "n50")}
    mine["paired"] = mine["n500"] - mine["n50"]

    ev = json.loads((ROOT / "build/results/brent_increment/evidence.json").read_text("utf-8"))
    p = ev["primary_dual_vs_fx_only"]
    theirs = {"n500": p["n500"]["rd_pp"], "n50": p["n50"]["rd_pp"],
              "paired": p["paired_n500_minus_n50"]["point"]}
    cells = ev["coverage"]["cells"]
    ok = all(abs(mine[k] - theirs[k]) < 1e-9 for k in mine)
    ok &= all(tally[c]["n500"][0] == cells[c]["days"] for c in tally)
    ok &= all(tally[c][i][1] == cells[c][f"losses_{i}"] for c in tally for i in ("n500", "n50"))
    ok &= all(abs(thr[k] - ev["thresholds"]["frozen"][k]) < 1e-9 for k in thr)
    print("thresholds", thr)
    print("cells (days, losses n500, losses n50)",
          {c: (v["n500"][0], v["n500"][1], v["n50"][1]) for c, v in sorted(tally.items())})
    print("independent RD pp", mine)
    print("module RD pp     ", theirs)
    print("MATCH" if ok else "MISMATCH")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
