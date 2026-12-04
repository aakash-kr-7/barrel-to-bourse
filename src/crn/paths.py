"""Every project directory and well-known file as a pathlib constant.

No other module builds project paths by hand: import the constant from here.
The repository root is found by walking up from this file to the directory
that holds ``pyproject.toml``; the ``CRN_ROOT`` environment variable overrides
it (tests use this to point the whole package at a temporary tree).
"""

from __future__ import annotations

import os
from pathlib import Path


def _find_root() -> Path:
    override = os.environ.get("CRN_ROOT")
    if override:
        return Path(override).resolve()
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file() and (parent / "src" / "crn").is_dir():
            return parent
    raise RuntimeError(f"cannot locate repository root above {here}")


ROOT: Path = _find_root()

# --- configuration -------------------------------------------------------------
CONFIG_DIR = ROOT / "config"
STUDY_YAML = CONFIG_DIR / "study.yaml"
NUMCHECK_WHITELIST_YAML = CONFIG_DIR / "numcheck_whitelist.yaml"
PACKAGE_YAML = CONFIG_DIR / "package.yaml"
SOURCES_YAML = CONFIG_DIR / "sources.yaml"
DICTIONARY_YAML = CONFIG_DIR / "dictionary.yaml"
HOLIDAYS_DIR = CONFIG_DIR / "holidays"

# --- data ------------------------------------------------------------------------
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
RAW_BRENT_DIR = RAW_DIR / "brent"
RAW_FX_DIR = RAW_DIR / "fx"
RAW_FX_RBI_DIR = RAW_FX_DIR / "rbi"
RAW_FX_FBIL_DIR = RAW_FX_DIR / "fbil"
RAW_FX_FRED_DIR = RAW_FX_DIR / "fred"
RAW_NIFTY_DIR = RAW_DIR / "nifty"
RAW_NIFTY_FACTSHEETS_DIR = RAW_NIFTY_DIR / "factsheets"
RAW_CONTROLS_DIR = RAW_DIR / "controls"
RAW_MANIFEST_CSV = RAW_DIR / "manifest.csv"
DOWNLOAD_LOG_CSV = RAW_DIR / "download_log.csv"
INTERIM_DIR = DATA_DIR / "interim"
INTERIM_LOCAL_DIR = INTERIM_DIR / "local"  # licence-restricted derived tables [D-027]
VALIDATION_REPORT_MD = INTERIM_DIR / "validation_report.md"
FINAL_DIR = DATA_DIR / "final"
FINAL_LOCAL_DIR = FINAL_DIR / "local"  # licence-restricted derived tables [D-027]

# --- build outputs -------------------------------------------------------------
BUILD_DIR = ROOT / "build"
RESULTS_DIR = BUILD_DIR / "results"
CUTOFFS_JSON = RESULTS_DIR / "cutoffs.json"
KPI_LEVELS_PARQUET = RESULTS_DIR / "kpi_levels.parquet"
FACTS_DIR = BUILD_DIR / "facts"
FACTS_STAGING_DIR = FACTS_DIR / "staging"
FACTS_JSON = FACTS_DIR / "facts.json"
FACTS_LOCK_JSON = FACTS_DIR / "facts.lock.json"
FIGURES_DIR = BUILD_DIR / "figures"
DASHBOARD_DATA_DIR = BUILD_DIR / "dashboard_data"
LOGS_DIR = BUILD_DIR / "logs"

# --- source ----------------------------------------------------------------------
SRC_DIR = ROOT / "src"
PACKAGE_DIR = SRC_DIR / "crn"

# --- product folders -------------------------------------------------------------
DASHBOARD_DIR = ROOT / "dashboard"
DOCS_DIR = ROOT / "docs"
DOCS_AI_DIR = DOCS_DIR / "ai"
DOCS_AI_PROMPTS_DIR = DOCS_AI_DIR / "prompts"
DOCS_AI_TRANSCRIPTS_DIR = DOCS_AI_DIR / "transcripts"
DOCS_AI_CACHE_DIR = DOCS_AI_DIR / "cache"
EVENT_LOG_CSV = DOCS_DIR / "event_log.csv"
EVENT_ANCHOR_LIST_CSV = DOCS_DIR / "event_anchor_list.csv"
DATA_DICTIONARY_MD = DOCS_DIR / "data_dictionary.md"
METHODOLOGY_MD = DOCS_DIR / "methodology.md"
METHODOLOGY_FROZEN_MD = DOCS_DIR / "methodology_frozen.md"
BRIEF_DIR = ROOT / "brief"
SLIDES_DIR = ROOT / "slides"
SUBMISSION_DIR = ROOT / "submission"
NOTEBOOKS_DIR = ROOT / "notebooks"
TESTS_DIR = ROOT / "tests"

# --- governance (local-only except the seal) --------------------------------------
BUILD_CONTROL_DIR = ROOT / "build_control"
PASS_LOGS_DIR = BUILD_CONTROL_DIR / "pass_logs"
PASS_INDEX_MD = PASS_LOGS_DIR / "PASS_INDEX.md"
HANDOFF_MD = BUILD_CONTROL_DIR / "HANDOFF.md"
RESEARCH_LEDGER_MD = BUILD_CONTROL_DIR / "research_ledger.md"
DECISION_LEDGER_MD = BUILD_CONTROL_DIR / "decision_ledger.md"
AI_ERROR_LOG_MD = BUILD_CONTROL_DIR / "ai_error_log.md"
HOLDOUT_SEAL_JSON = BUILD_CONTROL_DIR / "holdout_seal.json"

# --- reference (never packaged) ---------------------------------------------------
REFERENCE_DIR = ROOT / "reference"
REFERENCE_PRIVATE_DIR = REFERENCE_DIR / "private"


def ensure_dir(path: Path) -> Path:
    """Create ``path`` (and parents) if missing and return it."""
    path.mkdir(parents=True, exist_ok=True)
    return path
