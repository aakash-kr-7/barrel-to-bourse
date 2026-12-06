"""Single source of the dashboard data contract's JSON Schemas [D-080].

Run ``uv run python dashboard/schema/build_schemas.py`` to rewrite
``dashboard/schema/*.schema.json``. The JSON files are committed; the test
``tests/unit/test_dashboard_contract.py`` fails if they drift from this file.

Every file in build/dashboard_data/ (real) or dashboard/fixtures/out/ (fixture)
has exactly one schema here. CONTRACT.md documents the source table of every
field. Conventions:

* Dates are ISO ``YYYY-MM-DD`` strings.
* Series arrays are column-oriented: one shared ``dates`` array plus one array
  per column, all the same length. Missing values are ``null`` (JSON has no NaN).
* Every displayed number carries ``fact_id`` (a facts.json ID) or ``null`` when
  the number is chart data only (see CONTRACT.md §2, "two classes of number").
* Every file starts with ``_meta`` (schema name, source tables, placeholder flag).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
BASE = "https://crn.local/schema/"
DRAFT = "https://json-schema.org/draft/2020-12/schema"

J = dict[str, Any]


def ref(name: str) -> J:
    return {"$ref": f"common.schema.json#/$defs/{name}"}


def obj(props: J, required: list[str] | None = None, extra: bool = False) -> J:
    return {
        "type": "object",
        "properties": props,
        "required": list(props) if required is None else required,
        "additionalProperties": extra,
    }


def arr(items: J, min_items: int = 0) -> J:
    out: J = {"type": "array", "items": items}
    if min_items:
        out["minItems"] = min_items
    return out


def enum(*vals: Any) -> J:
    return {"enum": list(vals)}


NUM = {"type": "number"}
NNUM = {"type": ["number", "null"]}
INT = {"type": "integer", "minimum": 0}
NINT = {"type": ["integer", "null"], "minimum": 0}
STR = {"type": "string", "minLength": 1}
NSTR = {"type": ["string", "null"]}
BOOL = {"type": "boolean"}

SERIES = ("brent_usd", "brent_inr", "usdinr", "n50", "n500")
FACTORS = ("brent_usd", "brent_inr", "usdinr")
INDICES = ("n50", "n500")

# ---------------------------------------------------------------------------------
# common definitions
# ---------------------------------------------------------------------------------

COMMON: J = {
    "$schema": DRAFT,
    "$id": BASE + "common.schema.json",
    "title": "Shared definitions",
    "$defs": {
        "date": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
        "ndate": {"type": ["string", "null"], "pattern": r"^\d{4}-\d{2}-\d{2}$"},
        "fact_id": {
            "type": "string",
            "pattern": r"^(?:[a-z][a-z0-9_]*(\.[a-z0-9][a-z0-9_]*){3,4}|ai\.events\.[a-z0-9][a-z0-9_]*)$",
        },
        "nfact_id": {
            "anyOf": [{"$ref": "#/$defs/fact_id"}, {"type": "null"}],
        },
        "series_id": enum(*SERIES),
        "factor_id": enum(*FACTORS),
        "index_id": enum(*INDICES),
        "pair_id": {
            "type": "string",
            "pattern": r"^(brent_usd|brent_inr|usdinr|n50|n500)__(brent_usd|brent_inr|usdinr|n50|n500)$",
        },
        "freq": enum("daily", "weekly", "monthly", "annual_fy", "annual_cy"),
        "nnum_array": arr(NNUM),
        "num_array": arr(NUM),
        "date_array": arr({"$ref": "#/$defs/date"}),
        "estimate": obj(
            {
                "value": NNUM,
                "ci_lo": NNUM,
                "ci_hi": NNUM,
                "n": NINT,
                "fact_id": {"$ref": "#/$defs/nfact_id"},
            }
        ),
        "meta_block": obj(
            {
                "schema": STR,
                "source_tables": arr(STR),
                "placeholder": BOOL,
                "fixture": BOOL,
                "notes": NSTR,
            }
        ),
        "band_series": obj(
            {
                "value": {"$ref": "#/$defs/nnum_array"},
                "lo": {"$ref": "#/$defs/nnum_array"},
                "hi": {"$ref": "#/$defs/nnum_array"},
            }
        ),
    },
}


def meta() -> J:
    return ref("meta_block")


def est() -> J:
    return ref("estimate")


def schema(name: str, title: str, body: J) -> J:
    out: J = {"$schema": DRAFT, "$id": BASE + f"{name}.schema.json", "title": title}
    out.update(body)
    return out


# ---------------------------------------------------------------------------------
# top-level files
# ---------------------------------------------------------------------------------

FACT = obj(
    {
        "id": ref("fact_id"),
        "value": {"type": ["number", "string"]},
        "unit": STR,
        "display": STR,
        "kind": enum(
            "correlation",
            "beta",
            "pvalue",
            "probability",
            "pp_difference",
            "ratio",
            "level",
            "pct_change",
            "count",
            "date",
            "r2",
            "aic",
            "statistic",
        ),
        "method": STR,
        "source_table": STR,
        "pass_id": {"type": "string", "pattern": r"^P\d{2}$"},
        "ci_low": NNUM,
        "ci_high": NNUM,
        "n": NINT,
        "sample": NSTR,
        "notes": NSTR,
    }
)

FACTS = schema(
    "facts",
    "facts.json: verbatim copy of build/facts/facts.json",
    obj(
        {
            "facts": {
                "type": "object",
                "propertyNames": ref("fact_id"),
                "additionalProperties": FACT,
            }
        }
    ),
)

FACTS_LOCK = schema(
    "facts_lock",
    "facts.lock.json: verbatim copy of build/facts/facts.lock.json (absent while unfrozen)",
    obj(
        {
            "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            "n_facts": INT,
            "created_at": STR,
            "config_hash": STR,
            "git_commit": NSTR,
        }
    ),
)

META = schema(
    "meta",
    "meta.json: provenance, freeze state and dates for the footer and data notes",
    obj(
        {
            "_meta": meta(),
            "title": STR,
            "data_source": enum("real", "fixture"),
            "watermark": NSTR,
            "frozen": BOOL,
            "facts_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            "facts_lock": {"anyOf": [{"$ref": "facts_lock.schema.json"}, {"type": "null"}]},
            "n_facts": INT,
            "build_time_ist": STR,
            "git_commit": NSTR,
            "git_dirty": BOOL,
            "analysis_start": ref("date"),
            "analytical_cutoff": ref("date"),
            "cutoff_fact_id": ref("nfact_id"),
            "dev_end": ref("date"),
            "holdout_start": ref("date"),
            "native_latest": arr(
                obj(
                    {
                        "series": STR,
                        "label": STR,
                        "date": ref("date"),
                        "fact_id": ref("nfact_id"),
                    }
                ),
                1,
            ),
            "sources": arr(
                obj(
                    {
                        "series": STR,
                        "label": STR,
                        "publisher": STR,
                        "source_id": STR,
                        "url": STR,
                        "timestamp_note": STR,
                        "unit": STR,
                        "licence_note": STR,
                        "r_ids": arr(STR),
                    }
                ),
                1,
            ),
            "licence_notes": arr(STR),
            "placeholders": arr(STR),
            "fx_sign_phrase": {"const": "USD/INR is INR per 1 USD; a positive return means the rupee weakens."},
            "annual_caveat": STR,
        }
    ),
)

RETURN_COLS = (
    "r_brent_usd",
    "r_brent_inr",
    "r_usdinr",
    "r_n50",
    "r_n500",
)
NULLABLE_RETURN_COLS = (
    "r_n50_overnight",
    "r_n50_intraday",
    "r_n500_overnight",
    "r_n500_intraday",
)
REGIME_COLS = ("regime_oil_trend", "regime_fx_trend", "regime_vol", "regime_shock_type")

RETURNS = schema(
    "returns_daily",
    "returns_daily.json: aligned in-sample daily log returns x 100 (TRI) + components + regime flags",
    obj(
        {
            "_meta": meta(),
            "unit": {"const": "log return x 100"},
            "dates": ref("date_array"),
            "columns": obj(
                {
                    **{c: ref("num_array") for c in RETURN_COLS},
                    **{c: ref("nnum_array") for c in NULLABLE_RETURN_COLS},
                    **{c: arr({"type": ["integer", "null"], "minimum": -1, "maximum": 1}) for c in REGIME_COLS},
                }
            ),
        }
    ),
)

LEVEL_COLS = ("brent_usd", "brent_inr", "usdinr", "n50_tri", "n500_tri", "n50_pri", "n500_pri")

LEVELS = schema(
    "levels_daily",
    "levels_daily.json: aligned levels from the seed date (2016-03-31) to the cutoff",
    obj(
        {
            "_meta": meta(),
            "units": obj({c: STR for c in LEVEL_COLS}),
            "dates": ref("date_array"),
            "columns": obj({c: ref("num_array") for c in LEVEL_COLS}),
        }
    ),
)

EVENTS = schema(
    "events",
    "events.json: accepted (and modified-then-accepted) events only, 12-18 for display",
    obj(
        {
            "_meta": meta(),
            "selection_rule": STR,
            "events": arr(
                obj(
                    {
                        "event_id": STR,
                        "date": ref("date"),
                        "label": {"type": "string", "minLength": 1, "maxLength": 60},
                        "category": STR,
                        "source_url": STR,
                        "source_grade": enum("A", "B", "C"),
                        "window_id": NSTR,
                        "status": enum("accepted", "modified"),
                    }
                )
            ),
        }
    ),
)

PARITY = schema(
    "parity_cases",
    "parity_cases.json: Python-computed expected values for the TS engine (|delta| <= 1e-9)",
    obj(
        {
            "_meta": meta(),
            "tolerance": NUM,
            "cases": arr(
                obj(
                    {
                        "case_id": STR,
                        "x": {"type": "string", "pattern": "^r_"},
                        "y": {"type": "string", "pattern": "^r_"},
                        "freq": enum("daily", "weekly", "monthly"),
                        "start": ref("date"),
                        "end": ref("date"),
                        "n": INT,
                        "pearson": NNUM,
                        "spearman": NNUM,
                        "fisher_lo": NNUM,
                        "fisher_hi": NNUM,
                        "ols_beta": NNUM,
                        "ols_beta2": {
                            "anyOf": [
                                obj({"x2": STR, "b1": NUM, "b2": NUM}),
                                {"type": "null"},
                            ]
                        },
                        "rho_k": obj({"-1": NNUM, "0": NNUM, "1": NNUM}),
                        "rolling60_last": NNUM,
                        "expect_insufficient": arr(enum("pearson", "spearman", "ols_beta", "rolling60", "leadlag")),
                    }
                ),
                1,
            ),
        }
    ),
)

# ---------------------------------------------------------------------------------
# results/*.json
# ---------------------------------------------------------------------------------

CORR_CELL = obj(
    {
        "x": ref("series_id"),
        "y": ref("series_id"),
        "r": NUM,
        "ci_lo": NUM,
        "ci_hi": NUM,
        "ci_method": enum("fisher", "bootstrap"),
        "boot_lo": NNUM,
        "boot_hi": NNUM,
        "spearman": NNUM,
        "n": INT,
        "sig": BOOL,
        "fact_id": ref("nfact_id"),
    }
)

Q1 = schema(
    "q1_corr",
    "results/q1_corr.json: 5x5 Pearson matrices per frequency (10 off-diagonal pairs each)",
    obj(
        {
            "_meta": meta(),
            "series": {"const": list(SERIES)},
            "frequencies": obj(
                {
                    f: obj(
                        {
                            "n_periods": INT,
                            "low_power": BOOL,
                            "r_crit": NNUM,
                            "caveat": NSTR,
                            "cells": arr(CORR_CELL),
                        }
                    )
                    for f in ("daily", "weekly", "monthly", "annual_fy", "annual_cy")
                }
            ),
        }
    ),
)

ROLL_SERIES = obj(
    {
        "pair": ref("pair_id"),
        "window": enum(60, 180),
        "rho": ref("nnum_array"),
        "lo": ref("nnum_array"),
        "hi": ref("nnum_array"),
    }
)

Q2_ROLLING = schema(
    "q2_rolling",
    "results/q2_rolling.json: rolling 60/180-session Pearson with Fisher bands",
    obj(
        {
            "_meta": meta(),
            "dates": ref("date_array"),
            "series": arr(ROLL_SERIES, 1),
        }
    ),
)

Q2_KPI = schema(
    "q2_kpi",
    "results/q2_kpi.json: latest 60-session correlation vs its own history, per pair",
    obj(
        {
            "_meta": meta(),
            "pairs": arr(
                obj(
                    {
                        "pair": ref("pair_id"),
                        "window": {"const": 60},
                        "latest_date": ref("date"),
                        "latest": est(),
                        "hist_mean": est(),
                        "hist_median": est(),
                        "hist_p10": est(),
                        "hist_p90": est(),
                        "hist_min": est(),
                        "hist_max": est(),
                        "pctile": est(),
                        "share_positive": est(),
                        "n_sign_regimes_ge60": est(),
                    }
                ),
                1,
            ),
        }
    ),
)

Q2_ANOM = schema(
    "q2_anomalies",
    "results/q2_anomalies.json: windows flagged by the pre-registered detector",
    obj(
        {
            "_meta": meta(),
            "threshold": NNUM,
            "false_alarm_rate": NNUM,
            "anomalies": arr(
                obj(
                    {
                        "anomaly_id": STR,
                        "pair": ref("pair_id"),
                        "window": INT,
                        "start": ref("date"),
                        "end": ref("date"),
                        "peak_date": ref("date"),
                        "peak_value": NUM,
                        "reference_mean": NUM,
                        "z_score": NUM,
                    }
                )
            ),
        }
    ),
)

Q3_LEADLAG = schema(
    "q3_leadlag",
    "results/q3_leadlag.json: rho(k) = corr(x_t, y_{t+k}) with pointwise and max-statistic bands",
    obj(
        {
            "_meta": meta(),
            "curves": arr(
                obj(
                    {
                        "x": ref("factor_id"),
                        "y": ref("index_id"),
                        "freq": enum("daily", "weekly"),
                        "y_return": enum("close_to_close", "open_to_close"),
                        "k": arr({"type": "integer"}),
                        "rho": ref("nnum_array"),
                        "pw_lo": ref("nnum_array"),
                        "pw_hi": ref("nnum_array"),
                        "n": arr(INT),
                        "maxstat_band": NUM,
                        "fact_ids": {
                            "type": "object",
                            "propertyNames": {"pattern": "^-?\\d+$"},
                            "additionalProperties": ref("fact_id"),
                        },
                    }
                ),
                1,
            ),
        }
    ),
)

COEF_ROW = obj(
    {
        "beta": NUM,
        "se": NUM,
        "ci_lo": NUM,
        "ci_hi": NUM,
        "n": INT,
        "r2": NNUM,
        "fact_id": ref("nfact_id"),
    }
)

Q3_TZ = schema(
    "q3_tz_split",
    "results/q3_tz_split.json: next-day overnight vs intraday regressions (HAC) and the FX lag -1 test",
    obj(
        {
            "_meta": meta(),
            "rows": arr(
                obj(
                    {
                        "test": enum("tz_split", "fx_lag_minus1"),
                        "y": ref("index_id"),
                        "component": enum("overnight", "intraday", "close_to_close"),
                        "x": ref("factor_id"),
                        "timing": STR,
                        **COEF_ROW["properties"],
                    }
                ),
                1,
            ),
        }
    ),
)

SPEC = enum("brent_usd_only", "brent_inr_only", "usdinr_only", "two_factor")

Q5_MODELS = schema(
    "q5_models",
    "results/q5_models.json: four nested specifications, Wald test of beta_oil = beta_fx, OOS R2",
    obj(
        {
            "_meta": meta(),
            "models": arr(
                obj(
                    {
                        "y": ref("index_id"),
                        "freq": enum("daily", "weekly", "monthly"),
                        "spec": SPEC,
                        "coefs": arr(
                            obj(
                                {
                                    "term": ref("factor_id"),
                                    "beta": NUM,
                                    "se": NUM,
                                    "ci_lo": NUM,
                                    "ci_hi": NUM,
                                    "fact_id": ref("nfact_id"),
                                }
                            ),
                            1,
                        ),
                        "r2": est(),
                        "adj_r2": est(),
                        "aic": est(),
                        "bic": est(),
                        "oos_r2": est(),
                        "n": INT,
                    }
                ),
                1,
            ),
            "tests": arr(
                obj(
                    {
                        "y": ref("index_id"),
                        "freq": enum("daily", "weekly", "monthly"),
                        "test": enum("wald_equal_betas", "f_nested", "lr_nested"),
                        "stat": est(),
                        "p": est(),
                        "df": NINT,
                    }
                )
            ),
        }
    ),
)

Q5_VAR = schema(
    "q5_variance",
    "results/q5_variance.json: Brent-INR variance anatomy (replaces the banned variance-multiple claim)",
    obj(
        {
            "_meta": meta(),
            "freq": enum("daily", "weekly", "monthly"),
            "var_brent_usd": est(),
            "var_usdinr": est(),
            "cov_oil_fx": est(),
            "var_brent_inr": est(),
            "var_ratio": est(),
            "share_fx": est(),
            "share_oil": est(),
            "corr_inr_usd": est(),
        }
    ),
)

Q5_ROLL = schema(
    "q5_rolling_betas",
    "results/q5_rolling_betas.json: rolling 252-session two-factor betas with HAC bands",
    obj(
        {
            "_meta": meta(),
            "window": {"const": 252},
            "dates": ref("date_array"),
            "series": arr(
                obj(
                    {
                        "y": ref("index_id"),
                        "factor": enum("brent_usd", "usdinr"),
                        "beta": ref("nnum_array"),
                        "lo": ref("nnum_array"),
                        "hi": ref("nnum_array"),
                    }
                ),
                1,
            ),
        }
    ),
)

Q4 = schema(
    "q4_spread",
    "results/q4_spread.json: N50 vs N500 two-factor betas, paired spread, joint-date bootstrap difference",
    obj(
        {
            "_meta": meta(),
            "betas": arr(
                obj(
                    {
                        "y": enum("n50", "n500", "spread"),
                        "freq": enum("daily", "weekly", "monthly"),
                        "factor": enum("brent_usd", "usdinr"),
                        **COEF_ROW["properties"],
                    }
                ),
                1,
            ),
            "diff_boot": arr(
                obj(
                    {
                        "freq": enum("daily", "weekly", "monthly"),
                        "factor": enum("brent_usd", "usdinr"),
                        "diff": est(),
                    }
                )
            ),
            "spread_corr": arr(
                obj(
                    {
                        "freq": ref("freq"),
                        "factor": ref("factor_id"),
                        "r": est(),
                    }
                )
            ),
            "rolling": obj(
                {
                    "window": {"const": 180},
                    "dates": ref("date_array"),
                    "series": arr(
                        obj(
                            {
                                "factor": enum("brent_usd", "usdinr"),
                                "beta": ref("nnum_array"),
                                "lo": ref("nnum_array"),
                                "hi": ref("nnum_array"),
                            }
                        )
                    ),
                }
            ),
            "sector_weights": obj(
                {
                    "as_of": ref("date"),
                    "source": STR,
                    "rows": arr(
                        obj(
                            {
                                "sector": STR,
                                "n50": est(),
                                "n500": est(),
                            }
                        )
                    ),
                }
            ),
        }
    ),
)

REGIME_SPLIT = enum("oil_trend", "fx_trend", "vol", "shock_type")

REGIMES = schema(
    "regimes",
    "results/regimes.json: regime-conditional rho (raw and Forbes-Rigobon) and beta, difference tests, H3, H6",
    obj(
        {
            "_meta": meta(),
            "splits": arr(
                obj(
                    {
                        "split": REGIME_SPLIT,
                        "label": STR,
                        "states": arr(
                            obj({"code": {"type": "integer", "minimum": -1, "maximum": 1}, "label": STR}),
                            2,
                        ),
                        "rows": arr(
                            obj(
                                {
                                    "state": {"type": "integer", "minimum": -1, "maximum": 1},
                                    "pair": ref("pair_id"),
                                    "n": INT,
                                    "rho": est(),
                                    "rho_fr": est(),
                                    "beta": est(),
                                }
                            )
                        ),
                        "diff_tests": arr(
                            obj(
                                {
                                    "pair": ref("pair_id"),
                                    "stat": enum("rho", "beta"),
                                    "diff": est(),
                                    "p": est(),
                                }
                            )
                        ),
                    }
                ),
                1,
            ),
            "h3": obj(
                {
                    "pair": ref("pair_id"),
                    "rho_demand": est(),
                    "rho_supply": est(),
                    "diff": est(),
                }
            ),
            "h6": obj(
                {
                    "y": ref("index_id"),
                    "window_2022": obj({"start": ref("date"), "end": ref("date")}),
                    "window_2026": obj({"start": ref("date"), "end": ref("date")}),
                    "beta_2022": est(),
                    "beta_2026": est(),
                    "abs_diff": est(),
                }
            ),
        }
    ),
)

CONTROLS = schema(
    "controls",
    "results/controls.json: partial correlations and multi-factor betas controlling for VIX change and broad dollar",
    obj(
        {
            "_meta": meta(),
            "rows": arr(
                obj(
                    {
                        "pair": ref("pair_id"),
                        "controls": arr(STR),
                        "raw": est(),
                        "partial": est(),
                        "beta_raw": est(),
                        "beta_controlled": est(),
                        "survival_ratio": est(),
                    }
                )
            ),
        }
    ),
)

ROBUST = schema(
    "robustness",
    "results/robustness.json: pre-declared robustness battery",
    obj(
        {
            "_meta": meta(),
            "rows": arr(
                obj(
                    {
                        "stat_id": STR,
                        "label": STR,
                        "variant": STR,
                        "base": NUM,
                        "value": NNUM,
                        "delta": NNUM,
                        "same_sign": {"type": ["boolean", "null"]},
                        "within_ci": {"type": ["boolean", "null"]},
                    }
                )
            ),
            "summary": arr(
                obj(
                    {
                        "stat_id": STR,
                        "label": STR,
                        "n_variants": est(),
                        "n_same_sign": est(),
                    }
                )
            ),
        }
    ),
)

HYPO = schema(
    "hypotheses",
    "results/hypotheses.json: H1-H6 scorecard applied mechanically from methodology.md §j",
    obj(
        {
            "_meta": meta(),
            "rows": arr(
                obj(
                    {
                        "id": {"type": "string", "pattern": "^H[1-6]$"},
                        "claim": STR,
                        "status": enum("supported", "not_supported", "inconclusive", "pending_P07"),
                        "label": enum("confirmatory", "descriptive"),
                        "fact_ids": arr(ref("fact_id")),
                    }
                )
            ),
        }
    ),
)

STATUS = enum("complete", "pending")

D_SHOCK = schema(
    "decision_shock",
    "results/decision_shock.json: holdout shock study, evidence gate and event table",
    obj(
        {
            "_meta": meta(),
            "status": STATUS,
            "holdout": obj({"start": ref("date"), "end": ref("date")}),
            "summary": arr(
                obj(
                    {
                        "trigger": enum("primary", "brent_usd", "usdinr", "joint"),
                        "index": enum("n50", "n500", "n500_minus_n50"),
                        "headline_eligible": BOOL,
                        "n_trigger_days": est(),
                        "n_episodes": est(),
                        "p_loss_trigger": est(),
                        "p_loss_baseline": est(),
                        "rd_pp": est(),
                        "rr": est(),
                    }
                )
            ),
            "gate": arr(
                obj(
                    {
                        "condition_id": STR,
                        "label": STR,
                        "threshold_text": STR,
                        "value": est(),
                        "detail_values": arr(obj({"label": STR, "value": est()})),
                        "passed": {"type": ["boolean", "null"]},
                    },
                    required=["condition_id", "label", "threshold_text", "value", "passed"],
                )
            ),
            "gate_status": obj(
                {
                    "value": enum("ACT", "REVIEW", "MONITOR", "NO-ACTION", "PENDING"),
                    "fact_id": ref("nfact_id"),
                }
            ),
            "events": arr(
                obj(
                    {
                        "trigger_date": ref("date"),
                        "episode_id": STR,
                        "magnitude": NUM,
                        "outcome_n50": NNUM,
                        "outcome_n500": NNUM,
                        "loss_n50": {"type": ["boolean", "null"]},
                        "loss_n500": {"type": ["boolean", "null"]},
                    }
                )
            ),
            "per_year": arr(obj({"year": INT, "n_episodes": INT, "rd_pp": NNUM})),
            "robustness": arr(obj({"quantile": NUM, "rd_pp": est()})),
        }
    ),
)

STRATS = enum("U", "S", "B", "C")

D_HEDGE = schema(
    "decision_hedge",
    "results/decision_hedge.json: walk-forward hedge test on the holdout, equal-notional C vs S vs U",
    obj(
        {
            "_meta": meta(),
            "status": STATUS,
            "portfolio": STR,
            "metrics": arr(
                obj(
                    {
                        "strategy": STRATS,
                        "ann_vol": est(),
                        "cvar5": est(),
                        "max_dd": est(),
                        "cost_drag": est(),
                        "turnover": est(),
                        "avg_notional": est(),
                    }
                )
            ),
            "diffs": arr(
                obj(
                    {
                        "comparison": enum("C-S", "C-U"),
                        "metric": enum("ann_vol", "cvar5", "max_dd"),
                        "diff": est(),
                    }
                )
            ),
            "confirmatory": obj(
                {
                    "answer": enum("yes", "no", "inconclusive", "pending"),
                    "fact_id": ref("nfact_id"),
                }
            ),
            "paths": obj(
                {
                    "dates": ref("date_array"),
                    "U": ref("nnum_array"),
                    "S": ref("nnum_array"),
                    "B": ref("nnum_array"),
                    "C": ref("nnum_array"),
                }
            ),
            "hedge_ratio": obj(
                {
                    "months": ref("date_array"),
                    "S": ref("nnum_array"),
                    "B": ref("nnum_array"),
                    "C": ref("nnum_array"),
                    "stress_on": arr({"type": ["boolean", "null"]}),
                }
            ),
            "cost_sensitivity": arr(
                obj({"scenario": enum("low", "base", "high"), "cvar5_diff_c_s": est()})
            ),
        }
    ),
)

D_MODEL = schema(
    "decision_model",
    "results/decision_model.json: downside model holdout scores, calibration and probability path",
    obj(
        {
            "_meta": meta(),
            "status": STATUS,
            "index": ref("index_id"),
            "metrics": arr(
                obj(
                    {
                        "model": enum("logit", "vol_only", "climatology"),
                        "brier": est(),
                        "log_loss": est(),
                        "auc": est(),
                    }
                )
            ),
            "bss": arr(obj({"vs": enum("vol_only", "climatology"), "value": est()})),
            "verdict": obj(
                {
                    "value": enum("skill", "no_incremental_skill", "pending"),
                    "fact_id": ref("nfact_id"),
                }
            ),
            "calibration": arr(obj({"bin": INT, "p_mean": NUM, "obs_rate": NUM, "n": INT})),
            "path": obj(
                {
                    "dates": ref("date_array"),
                    "p": ref("nnum_array"),
                    "outcome": arr({"type": ["integer", "null"], "minimum": 0, "maximum": 1}),
                }
            ),
            "coefficients": arr(
                obj({"feature": STR, "coef": NUM, "ci_lo": NNUM, "ci_hi": NNUM})
            ),
        }
    ),
)

D_REPLAY = schema(
    "decision_replay",
    "results/decision_replay.json: the frozen-rule replay episode as a timeline",
    obj(
        {
            "_meta": meta(),
            "status": STATUS,
            "episode": obj(
                {
                    "trigger_date": ref("ndate"),
                    "episode_id": NSTR,
                    "magnitude": est(),
                    "selection_rule": STR,
                }
            ),
            "timeline": arr(
                obj(
                    {
                        "step": INT,
                        "clock": enum("brent_close", "fbil_fix", "nse_open", "session"),
                        "label": STR,
                        "ts_ist": STR,
                        "known": STR,
                        "value": est(),
                    }
                )
            ),
            "path": obj(
                {
                    "sessions": arr(INT),
                    "realised_n50": ref("nnum_array"),
                    "realised_n500": ref("nnum_array"),
                    "baseline_p05": ref("nnum_array"),
                    "baseline_p25": ref("nnum_array"),
                    "baseline_p50": ref("nnum_array"),
                    "baseline_p75": ref("nnum_array"),
                    "baseline_p95": ref("nnum_array"),
                }
            ),
        }
    ),
)

D_COSTS = schema(
    "decision_costs",
    "results/decision_costs.json: instrument cost and regulatory gate table",
    obj(
        {
            "_meta": meta(),
            "rows": arr(
                obj(
                    {
                        "instrument": STR,
                        "cost_round_trip_bps": est(),
                        "constraint": STR,
                        "domestic": STR,
                        "fpi": STR,
                        "source": STR,
                    }
                )
            ),
        }
    ),
)

AUDIT = schema(
    "data_audit",
    "results/data_audit.json: calendar audit, outliers, gaps, identity check, dictionary for the audit drawer",
    obj(
        {
            "_meta": meta(),
            "calendar": arr(
                obj(
                    {
                        "year": STR,
                        "union_rows": INT,
                        "aligned_rows": INT,
                        "excluded_rows": INT,
                    }
                ),
                1,
            ),
            "exclusion_reasons": arr(obj({"code": STR, "count": est()})),
            "outliers": obj(
                {
                    "n_rows": est(),
                    "n_excluded": est(),
                    "by_status": arr(obj({"status": STR, "count": INT})),
                }
            ),
            "source_gaps": obj({"n_explained": est(), "n_candidate": INT}),
            "identity_max_abs": est(),
            "dictionary": arr(
                obj(
                    {
                        "file": STR,
                        "column": STR,
                        "unit": NSTR,
                        "source": NSTR,
                        "derivation": NSTR,
                        "timestamp": NSTR,
                    }
                )
            ),
        }
    ),
)

BLOCK = {
    "oneOf": [
        obj({"type": {"const": "h"}, "level": enum(2, 3), "text": STR}),
        obj({"type": {"const": "p"}, "text": STR}),
        obj({"type": {"const": "ul"}, "items": arr(STR, 1)}),
        obj({"type": {"const": "ol"}, "items": arr(STR, 1)}),
        obj(
            {
                "type": {"const": "table"},
                "header": arr(STR, 1),
                "rows": arr(arr({"type": "string"}), 0),
            }
        ),
    ]
}

NARRATIVE = schema(
    "narrative",
    "narrative.json: headline, commentary, playbook, limitations and notes as fact-sentinel text blocks",
    obj(
        {
            "_meta": meta(),
            "headline": obj(
                {
                    "branch": NSTR,
                    "sentence": STR,
                    "key_fact_id": ref("nfact_id"),
                    "ci_fact_ids": arr(ref("fact_id")),
                    "action": enum("ACT", "REVIEW", "MONITOR", "NO-ACTION", "PENDING"),
                    "action_sentence": STR,
                    "confidence_line": STR,
                }
            ),
            "commentary": arr(BLOCK),
            "playbook": obj(
                {
                    "header": arr(STR, 3),
                    "rows": arr(arr({"type": "string"}, 3)),
                }
            ),
            "limitations": arr(BLOCK),
            "methodology_summary": arr(BLOCK),
            "ai_usage": arr(BLOCK),
            "event_log": obj(
                {
                    "header": arr(STR, 1),
                    "rows": arr(arr({"type": "string"})),
                }
            ),
        }
    ),
)

COMMITTEE_R = {"type": "number", "minimum": -1, "maximum": 1}
COMMITTEE_INTERVAL = obj({key: COMMITTEE_R for key in ("r", "lo", "hi")})
COMMITTEE_DATE_COUNTS = {"first": ref("date"), "last": ref("date"), "n": INT}
COMMITTEE_SAMPLE = obj(
    {
        **COMMITTEE_DATE_COUNTS,
        "segments": arr(obj({**COMMITTEE_DATE_COUNTS, "mean_block": INT}), 1),
        "pairs": {
            "type": "object",
            "required": ["oil_n500", "oil_n50"],
            "additionalProperties": COMMITTEE_INTERVAL,
        },
    }
)
COMMITTEE_SAMPLE_REF = {"$ref": "#/$defs/sample"}
COMMITTEE = schema(
    "committee",
    "committee.json: v2 matched-date exhibit and exploratory volatility check",
    {
        **obj(
            {
                "cutoff": ref("date"),
                "usable_return_dates": arr(ref("date"), 1),
                **{
                    key: STR
                    for key in (
                        "headline", "period_note", "timing_note", "action",
                        "volatility_note", "volatility_method",
                    )
                },
                "daily": obj({
                    key: {
                        "allOf": [
                            COMMITTEE_SAMPLE_REF,
                            {"properties": {"pairs": {"required": ["oil_fx", "fx_n500", "fx_n50"]}}},
                        ]
                    }
                    for key in ("full", "recent", "2024_25", "2026")
                }),
                "volatility": obj({
                    key: COMMITTEE_SAMPLE_REF for key in ("full", "recent", "ex_2020")
                }),
            },
            extra=True,
        ),
        "$defs": {"sample": COMMITTEE_SAMPLE},
    },
)

ALL: dict[str, J] = {
    "common": COMMON,
    "facts": FACTS,
    "facts_lock": FACTS_LOCK,
    "meta": META,
    "returns_daily": RETURNS,
    "levels_daily": LEVELS,
    "events": EVENTS,
    "parity_cases": PARITY,
    "narrative": NARRATIVE,
    "committee": COMMITTEE,
    "q1_corr": Q1,
    "q2_rolling": Q2_ROLLING,
    "q2_kpi": Q2_KPI,
    "q2_anomalies": Q2_ANOM,
    "q3_leadlag": Q3_LEADLAG,
    "q3_tz_split": Q3_TZ,
    "q4_spread": Q4,
    "q5_models": Q5_MODELS,
    "q5_variance": Q5_VAR,
    "q5_rolling_betas": Q5_ROLL,
    "regimes": REGIMES,
    "controls": CONTROLS,
    "robustness": ROBUST,
    "hypotheses": HYPO,
    "decision_shock": D_SHOCK,
    "decision_hedge": D_HEDGE,
    "decision_model": D_MODEL,
    "decision_replay": D_REPLAY,
    "decision_costs": D_COSTS,
    "data_audit": AUDIT,
}

# file name in the data directory -> schema name
FILES: dict[str, str] = {
    "facts.json": "facts",
    "facts.lock.json": "facts_lock",
    "meta.json": "meta",
    "returns_daily.json": "returns_daily",
    "levels_daily.json": "levels_daily",
    "events.json": "events",
    "parity_cases.json": "parity_cases",
    "narrative.json": "narrative",
    "committee.json": "committee",
    **{f"results/{n}.json": n for n in ALL if n.startswith(("q", "regimes", "controls", "robustness", "hypotheses", "decision_", "data_audit"))},
}
OPTIONAL_FILES = frozenset({"facts.lock.json", "committee.json"})  # legacy bundles and fixtures


def render(s: J) -> str:
    return json.dumps(s, indent=2, ensure_ascii=False) + "\n"


def main() -> None:
    for name, s in ALL.items():
        (HERE / f"{name}.schema.json").write_text(render(s), encoding="utf-8", newline="\n")
    (HERE / "files.json").write_text(
        render({"files": FILES, "optional": sorted(OPTIONAL_FILES)}), encoding="utf-8", newline="\n"
    )
    print(f"wrote {len(ALL)} schemas and files.json to {HERE}")


if __name__ == "__main__":
    main()
