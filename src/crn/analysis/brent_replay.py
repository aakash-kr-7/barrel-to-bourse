"""Timing-aware replay of one dual-stress episode (descriptive; contract brent-increment-v1).

Selection rule, fixed before any outcome was read: the latest eligible dual-stress day
(Brent in dollars and USD/INR both at or above their frozen development 95th
percentiles on the same aligned date). Only dates and cell labels choose it.

The replay sets the two entry clocks side by side for that day:

* next NSE open after t, the daily scenario the study calls retrospective because the
  first public time of each EIA Brent observation is unproven;
* the first NSE session after the first ALFRED DCOILBRENTEU vintage dated after t, the
  provable lower bound on public availability (contract ``timing``).

It also reads the frozen monitoring rule [D-062 monitoring thresholds as registered] on
the same aligned date: the 20-session USD/INR sum against its development 90th
percentile and the rupee-priced Brent return against its 95th percentile. Everything
here is descriptive; 2024-26 is already seen. Statistics are pure functions; I/O is in
:func:`run`. USD/INR is INR per 1 USD; a positive return means the rupee weakens.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from crn.analysis import brent_increment as bi
from crn.decision.shock_study import eligible_days

INDICES = ("n500", "n50")
MONITOR_FACTS = {
    "fx20": "protocol.stress_fx20.daily.usdinr.q90",
    "brent_inr": "protocol.threshold.daily.brent_inr.q95",
}


def select_day(cells: pd.Series) -> pd.Timestamp:
    """Latest dual-stress date; outcomes play no part in the choice."""
    dual = cells.index[(cells == "dual").to_numpy()]
    if not len(dual):
        raise ValueError("no dual-stress day in the eligible sample")
    return pd.Timestamp(dual.max())


def monitor_state(
    aligned: pd.DataFrame, t: pd.Timestamp, fx20: float, brent_inr: float
) -> dict[str, Any]:
    """Frozen monitoring inputs read at aligned date t (20-session FX sum; INR Brent)."""
    a = aligned[aligned["in_sample"].astype(bool)] if "in_sample" in aligned else aligned
    upto = a.loc[:t]
    fx_sum = float(upto["r_usdinr"].tail(20).sum())
    inr = float(upto["r_brent_inr"].iloc[-1])
    return {
        "usdinr_20_session_sum": fx_sum,
        "usdinr_20_session_threshold": fx20,
        "fx_leg_fires": bool(fx_sum >= fx20),
        "brent_inr_return": inr,
        "brent_inr_threshold": brent_inr,
        "brent_inr_leg_fires": bool(inr >= brent_inr),
        "alert_fires": bool(fx_sum >= fx20 or inr >= brent_inr),
    }


def replay_day(
    t: pd.Timestamp,
    elig: pd.DataFrame,
    native: pd.DataFrame,
    vintages: pd.DatetimeIndex,
    thr: Mapping[str, float],
) -> dict[str, Any]:
    """Entry dates, delays and both index outcomes for day t under the two clocks."""
    pos = int(elig.loc[t, "pos"])
    nat_dates = native.index
    entry_open = np.array([pos + 1])
    entry_rel = bi.release_entry_positions(pd.DatetimeIndex([t]), vintages, nat_dates)
    v = np.sort(vintages.to_numpy("datetime64[ns]"))
    first_vintage = pd.Timestamp(v[np.searchsorted(v, np.datetime64(t), side="right")])
    out: dict[str, Any] = {
        "date": str(t.date()),
        "r_brent_usd": float(elig.loc[t, "r_brent_usd"]),
        "r_usdinr": float(elig.loc[t, "r_usdinr"]),
        "thresholds": dict(thr),
        "first_alfred_vintage_after_t": str(first_vintage.date()),
    }
    for name, entry in (("next_open", entry_open), ("weekly_release", entry_rel)):
        e = int(entry[0])
        if e < 0 or e + 4 >= len(native):
            raise ValueError(f"{name}: outcome window incomplete for {t.date()}")
        row: dict[str, Any] = {
            "entry_date": str(nat_dates[e].date()),
            "exit_date": str(nat_dates[e + 4].date()),
            "delay_sessions": e - pos,
        }
        for idx in INDICES:
            r = float(bi.window_outcome(native, idx, np.array([e]))[0])
            row[f"outcome_{idx}"] = r
            row[f"loss_{idx}"] = bool(r <= -2.0)
        out[name] = row
    # Consistency: the next-open outcome is the frozen eligible-day outcome [D-060].
    for idx in INDICES:
        frozen = float(elig.loc[t, f"outcome_{idx}"])
        if abs(out["next_open"][f"outcome_{idx}"] - frozen) > 1e-9:
            raise ValueError(f"{idx}: replay outcome differs from the eligible-day outcome")
    return out


def run(root: Path, out_dir: Path) -> Path:
    """Write ``out_dir/replay.json`` (sorted keys, LF) from the same inputs as the study."""
    contract, sha = bi.load_contract(root)
    inputs = bi.load_inputs(root)
    if inputs["vintages"] is None:
        raise FileNotFoundError("local ALFRED vintage dates are required for the replay")
    aligned, native = inputs["aligned"], inputs["native"]
    cutoff = bi.common_cutoff(inputs["latest"])
    thr = {k: float(contract["thresholds"][k]) for k in ("r_brent_usd", "r_usdinr")}
    start = pd.Timestamp(str(contract["data"]["sample"]["start"]))
    elig = eligible_days(aligned, native, start, cutoff, trigger_series=("r_brent_usd", "r_usdinr"))
    cells = bi.assign_cells(elig, thr)
    t = select_day(cells)
    facts = json.loads((root / "build/facts/facts.json").read_text(encoding="utf-8"))["facts"]
    mon = {k: float(facts[v]["value"]) for k, v in MONITOR_FACTS.items()}
    rec = {
        "contract": {"version": contract["version"], "sha256": sha},
        "status": "descriptive replay; 2024-26 already seen",
        "selection_rule": "latest eligible dual-stress day; chosen by date before outcomes",
        "replay": replay_day(t, elig, native, inputs["vintages"], thr),
        "monitoring": monitor_state(aligned, t, mon["fx20"], mon["brent_inr"]),
        "monitoring_fact_ids": MONITOR_FACTS,
        "inputs_sha256": inputs["hashes"],
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "replay.json"
    path.write_text(
        json.dumps(bi._clean(rec), indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return path


if __name__ == "__main__":  # pragma: no cover
    import sys

    from crn import paths

    target = (
        Path(sys.argv[1]) if len(sys.argv) > 1 else paths.ROOT / "build/results/brent_increment"
    )
    print(run(paths.ROOT, target))
