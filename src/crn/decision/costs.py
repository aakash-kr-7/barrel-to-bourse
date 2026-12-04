"""Hedge trading costs: dated STT plus a labelled non-STT assumption [D-033, D-064].

* STT: the statutory rate on the SELL leg of an index future (decimal of
  notional), chosen from config/stt_schedule.csv by the most recent
  ``effective_from`` on or before the trade date [R-033..R-037].
* Non-STT costs (brokerage, exchange transaction charges, SEBI fee, stamp duty,
  bid-ask and impact) are an ASSUMPTION: ``non_stt_bps_per_side`` basis points
  of traded notional on both legs, with a low/base/high sensitivity range.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from crn import paths


@dataclass(frozen=True)
class SttSchedule:
    table: pd.DataFrame  # effective_from (Timestamp), instrument, leg, rate

    @classmethod
    def load(cls, path: Path | None = None) -> SttSchedule:
        p = path or (paths.CONFIG_DIR / "stt_schedule.csv")
        df = pd.read_csv(p)
        df["effective_from"] = pd.to_datetime(df["effective_from"])
        return cls(df.sort_values("effective_from").reset_index(drop=True))

    def rate(
        self, dates: pd.DatetimeIndex, instrument: str = "index_future", leg: str = "sell"
    ) -> np.ndarray:
        """Rate in force on each date (decimal); NaN before the schedule starts, so a
        cost can never be invented for an undocumented period."""
        t = self.table[(self.table["instrument"] == instrument) & (self.table["leg"] == leg)]
        if t.empty:
            raise KeyError(f"no STT rows for {instrument}/{leg}")
        eff = t["effective_from"].to_numpy()
        pos = np.searchsorted(eff, dates.to_numpy(), side="right") - 1
        rates = t["rate"].to_numpy(dtype=float)
        return np.where(pos >= 0, rates[np.maximum(pos, 0)], np.nan)


def non_stt_rate(cost_cfg: Mapping[str, Any], scenario: str | None = None) -> float:
    """Assumed non-STT cost per side as a decimal of notional."""
    sc = scenario or str(cost_cfg.get("scenario", "base"))
    return float(cost_cfg["non_stt_bps_per_side"][sc]) / 1e4


def trade_costs(
    dates: pd.DatetimeIndex,
    sold: np.ndarray,
    bought: np.ndarray,
    stt: SttSchedule,
    non_stt: float,
) -> np.ndarray:
    """Cost per session as a fraction of NAV: STT on sold notional + non-STT on both legs."""
    s = np.asarray(sold, float)
    b = np.asarray(bought, float)
    return stt.rate(dates) * s + non_stt * (s + b)
