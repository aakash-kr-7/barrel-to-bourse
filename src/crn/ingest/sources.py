"""Read-only access to ``config/sources.yaml`` and ``config/validation.yaml``.

``sources.yaml`` is the P01 source contract (series identity, raw globs, parse
selectors). ``validation.yaml`` holds the P02 plausibility bounds and audit
thresholds; each value there cites the decision that set it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from crn import paths

VALIDATION_YAML = paths.CONFIG_DIR / "validation.yaml"

# Series parsed from raw files, in build order. usdinr is the stitched series.
RAW_SERIES = (
    "brent_usd",
    "usdinr_rbi",
    "usdinr_fbil",
    "n50_pri",
    "n50_tri",
    "n500_pri",
    "n500_tri",
    "usdinr_fred",
    "usd_broad",
    "vix",
)
CORE_SERIES = ("brent_usd", "usdinr", "n50_tri", "n500_tri")
FAMILY = {
    "brent_usd": "eia_xls",
    "usdinr_rbi": "rbi",
    "usdinr_fbil": "fbil",
    "n50_pri": "nifty_pri",
    "n500_pri": "nifty_pri",
    "n50_tri": "nifty_tri",
    "n500_tri": "nifty_tri",
    "usdinr_fred": "h10",
    "usd_broad": "h10",
    "vix": "cboe",
}
# Series whose values are licence-restricted to local storage [D-027].
LOCAL_ONLY_SERIES = ("vix",)


@dataclass(frozen=True)
class Sources:
    raw: dict[str, Any]

    def series(self, sid: str) -> dict[str, Any]:
        return dict(self.raw["series"][sid])

    def raw_globs(self) -> dict[str, str]:
        return {sid: spec["raw_glob"] for sid, spec in self.raw["series"].items()}

    def stitch(self) -> dict[str, Any]:
        return dict(self.raw["stitch"])


def load_sources(path: Path | None = None) -> Sources:
    with (path or paths.SOURCES_YAML).open(encoding="utf-8") as fh:
        return Sources(yaml.safe_load(fh))


def load_validation(path: Path | None = None) -> dict[str, Any]:
    with (path or VALIDATION_YAML).open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict) or "bounds" not in data:
        raise ValueError("validation.yaml must define 'bounds'")
    return data
