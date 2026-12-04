"""Decision replay: the one episode shown step by step (methodology.md §h.4) [D-067].

Selection rule, fixed before the holdout is read: among the evaluated phase's
primary-trigger episodes, take the one with the LARGEST single-day primary
trigger magnitude (max r_brent_inr within the episode); ties go to the earlier
episode. The rule never looks at outcomes.
"""

from __future__ import annotations

import pandas as pd


def select_episode(episodes: pd.DataFrame) -> pd.Series | None:
    """The replay episode, or None when there are no episodes."""
    if episodes.empty:
        return None
    return episodes.sort_values(["max_magnitude", "start"], ascending=[False, True]).iloc[0]


def replay_window(
    native: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp, horizon: int = 5
) -> pd.DatetimeIndex:
    """Native sessions from the episode's first trigger to ``horizon`` sessions after its last."""
    idx = native.index
    i0 = int(idx.searchsorted(start))
    i1 = min(int(idx.searchsorted(end)) + horizon, len(idx) - 1)
    return idx[i0 : i1 + 1]
