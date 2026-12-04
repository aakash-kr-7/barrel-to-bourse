"""Logging and clock helpers.

Every log line goes to ``build/logs/crn.log`` (git-ignored) and, at INFO and
above, to the console through rich. Timestamps are IST, the project timezone.
"""

from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path
from zoneinfo import ZoneInfo

from crn import paths

IST = ZoneInfo("Asia/Kolkata")
_LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def now_ist() -> dt.datetime:
    """Current time in IST, second precision."""
    return dt.datetime.now(tz=IST).replace(microsecond=0)


def now_ist_iso() -> str:
    return now_ist().isoformat()


class _ISTFormatter(logging.Formatter):
    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:  # noqa: N802
        return dt.datetime.fromtimestamp(record.created, tz=IST).isoformat(timespec="seconds")


def get_logger(name: str = "crn", log_dir: Path | None = None) -> logging.Logger:
    """Return a logger that writes to build/logs/crn.log and the console.

    Handlers are attached once per logger name, so repeated calls are cheap.
    """
    logger = logging.getLogger(name)
    if getattr(logger, "_crn_configured", False):
        return logger
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    target_dir = log_dir or paths.LOGS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    fh = logging.FileHandler(target_dir / "crn.log", encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(_ISTFormatter(_LOG_FORMAT))
    logger.addHandler(fh)

    try:
        from rich.logging import RichHandler

        ch: logging.Handler = RichHandler(show_path=False, markup=False)
    except ImportError:  # pragma: no cover - rich is a pinned dependency
        ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    logger.addHandler(ch)

    logger._crn_configured = True  # type: ignore[attr-defined]
    return logger
