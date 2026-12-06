"""Number-check the Brent increment exhibit alongside the frozen fact registry.

The frozen registry (``build/facts/facts.json``, locked by ``facts.lock.json``) is not
changed. This layer reads the hashed evidence record of contract brent-increment-v1 and
its descriptive replay, and adds in-memory facts so the committee brief, deck and notes
render every new number through ``f``/``ci``/``nobs`` and pass ``crn verify numcheck``.
Each fact's ``source_table`` points at the JSON path it came from. A record whose
SHA-256 differs from the pinned value is refused, so a re-run with different numbers
cannot reach a printed page unnoticed.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from crn import paths
from crn.facts import Fact, FactStore, build_fact

EVIDENCE_REL = "build/results/brent_increment/evidence.json"
REPLAY_REL = "build/results/brent_increment/replay.json"
EVIDENCE_SHA256 = "ca0bf71fcc6a12703ebfc4f2b5fcb702a1c2ac821b0518f25e445ff2ed861ef3"
REPLAY_SHA256 = "0881f45394d314f44187a9f9f6b8dce8ec285ef6e86367f64951abe27e637225"
PASS_ID = "P13"
METHOD = "Contract brent-increment-v1: episode-cluster bootstrap, 5,000 draws, seed 20261204"
INDEX = {"n500": "n500", "n50": "n50"}
# (fact suffix, record path) for every risk comparison the brief or deck may show.
COMPARISONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("dual_vs_fx_only", ("primary_dual_vs_fx_only",)),
    ("dual_vs_fx_only_vol", ("context", "dual_vs_fx_only_vol_matched")),
    ("dual_vs_fx_only_ex_crises", ("sensitivity", "excl_both_crises")),
    ("dual_vs_fx_only_dev", ("sensitivity", "development_rows")),
    ("dual_vs_fx_only_seen", ("sensitivity", "seen_period_2024_26")),
    ("dual_vs_fx_only_weekly", ("timing", "weekly_release_sensitivity", "dual_vs_fx_only")),
    ("oil_only_vs_neither_vol", ("context", "oil_only_vs_neither_vol_matched")),
    ("oil_only_vs_neither", ("context", "oil_only_vs_neither")),
    ("fx_only_vs_neither", ("context", "fx_only_vs_neither")),
    ("dual_vs_neither", ("context", "dual_vs_neither")),
)


class EvidenceHashError(ValueError):
    """The evidence record on disk is not the pinned, reviewed one."""


def _load(path: Path, sha: str) -> dict[str, Any]:
    raw = path.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if got != sha:
        raise EvidenceHashError(f"{path.name}: SHA-256 {got} is not the pinned {sha}")
    data: dict[str, Any] = json.loads(raw.decode("utf-8"))
    return data


def _dig(record: Mapping[str, Any], keys: tuple[str, ...]) -> Mapping[str, Any]:
    node: Any = record
    for key in keys:
        node = node[key]
    return node


def evidence_facts(
    evidence: Mapping[str, Any], replay: Mapping[str, Any] | None
) -> dict[str, Fact]:
    """Pure: build the committee facts from the two records (no I/O)."""
    out: dict[str, Fact] = {}
    src = EVIDENCE_REL + "#"

    def add(fid: str, value: Any, kind: str, unit: str, table: str, **kw: Any) -> None:
        out[fid] = build_fact(
            fid,
            value,
            kind=kind,
            unit=unit,
            method=kw.pop("method", METHOD),
            source_table=table,
            pass_id=PASS_ID,
            sample=kw.pop("sample", "eligible days 2016-04-04 to 2026-11-19"),
            **kw,
        )

    for suffix, keys in COMPARISONS:
        rec = _dig(evidence, keys)
        path = ".".join(keys)
        for idx in ("n500", "n50"):
            r = rec[idx]
            add(
                f"brent.rd.h5.{idx}.{suffix}",
                r["rd_pp"],
                "pp_difference",
                "pp",
                f"{src}{path}.{idx}.rd_pp",
                ci_low=r["ci_low"],
                ci_high=r["ci_high"],
                n=int(rec["a_episodes"]),
                notes="n = episodes in the first cell; loss = 5-session PRI return <= -2%",
            )
            if suffix == "dual_vs_fx_only":
                add(
                    f"brent.rd_hi.h5.{idx}.{suffix}",
                    r["ci_high"],
                    "pp_difference",
                    "pp",
                    f"{src}{path}.{idx}.ci_high",
                    notes="Upper 95% bound of the primary risk difference, shown on its own",
                )
        p = rec["paired_n500_minus_n50"]
        add(
            f"brent.rd_diff.h5.n500_minus_n50.{suffix}",
            p["point"],
            "pp_difference",
            "pp",
            f"{src}{path}.paired_n500_minus_n50",
            ci_low=p["ci_low"],
            ci_high=p["ci_high"],
            n=int(rec["a_episodes"]),
        )
        for side in ("a", "b"):
            add(
                f"brent.days.h5.{suffix}.{side}",
                rec[f"{side}_days"],
                "count",
                "days",
                f"{src}{path}.{side}_days",
            )
            add(
                f"brent.episodes.h5.{suffix}.{side}",
                rec[f"{side}_episodes"],
                "count",
                "episodes",
                f"{src}{path}.{side}_episodes",
            )

    for cell, c in evidence["coverage"]["cells"].items():
        path = f"coverage.cells.{cell}"
        add(f"brent.days.h5.cell.{cell}", c["days"], "count", "days", f"{src}{path}.days")
        add(
            f"brent.units.h5.cell.{cell}",
            c["resampling_units"],
            "count",
            c["unit"],
            f"{src}{path}.resampling_units",
        )
        for idx in ("n500", "n50"):
            add(
                f"brent.loss_rate.h5.{idx}.{cell}",
                c[f"loss_rate_{idx}"],
                "probability",
                "share of days",
                f"{src}{path}.loss_rate_{idx}",
                n=int(c["days"]),
            )
            add(
                f"brent.losses.h5.{idx}.{cell}",
                c[f"losses_{idx}"],
                "count",
                "days",
                f"{src}{path}.losses_{idx}",
            )
    add(
        "brent.days.h5.eligible.all",
        evidence["coverage"]["eligible_days"],
        "count",
        "days",
        f"{src}coverage.eligible_days",
    )

    w = evidence["timing"]["weekly_release_sensitivity"]
    for key, name in (
        ("delay_sessions_median", "median"),
        ("delay_sessions_p90", "p90"),
        ("delay_sessions_max", "max"),
    ):
        add(
            f"brent.release_delay.daily.sessions.{name}",
            int(round(float(w[key]))),
            "count",
            "NSE sessions",
            f"{src}timing.weekly_release_sensitivity.{key}",
            method="First NSE session after the first ALFRED vintage dated after t",
        )

    d = evidence["decision"]
    add(
        "brent.ci_half_width.h5.n500.dual_vs_fx_only",
        d["ci_half_width_pp"],
        "statistic",
        "pp",
        f"{src}decision.ci_half_width_pp",
    )
    beta = evidence["fallback"]["facts"]["q5.beta.daily.n500_tri.brent_usd_two_factor"]
    jump = float(evidence["thresholds"]["frozen"]["r_brent_usd"])
    lo, hi = evidence["fallback"]["reading"]["brent_term_n500"]["implied_move_pct_at_p95_jump"]
    add(
        "brent.implied_move.daily.n500_tri.p95_jump",
        float(beta["value"]) * jump,
        "pct_change",
        "% same-date Nifty 500 TRI move",
        f"{src}fallback.reading.brent_term_n500",
        ci_low=lo,
        ci_high=hi,
        n=int(beta["n"]),
        method="Two-factor Brent term x development P95 Brent jump (Newey-West interval)",
    )

    if replay is None:
        return out
    rsrc = REPLAY_REL + "#replay."
    r = replay["replay"]
    rmethod = "Descriptive replay of the latest dual-stress day (selected by date)"
    for fid, value, kind, unit, path in (
        ("brent.replay.daily.signal.date", r["date"], "date", "date", "date"),
        (
            "brent.replay.daily.alfred.vintage",
            r["first_alfred_vintage_after_t"],
            "date",
            "date",
            "first_alfred_vintage_after_t",
        ),
        (
            "brent.replay.daily.brent_usd.return",
            r["r_brent_usd"],
            "statistic",
            "% log return x100",
            "r_brent_usd",
        ),
        (
            "brent.replay.daily.usdinr.return",
            r["r_usdinr"],
            "statistic",
            "% log return x100",
            "r_usdinr",
        ),
    ):
        add(fid, value, kind, unit, rsrc + path, method=rmethod, sample="one day")
    for clock in ("next_open", "weekly_release"):
        c = r[clock]
        add(
            f"brent.replay.daily.{clock}.entry",
            c["entry_date"],
            "date",
            "date",
            f"{rsrc}{clock}.entry_date",
            method=rmethod,
            sample="one day",
        )
        add(
            f"brent.replay.daily.{clock}.delay",
            c["delay_sessions"],
            "count",
            "NSE sessions",
            f"{rsrc}{clock}.delay_sessions",
            method=rmethod,
            sample="one day",
        )
        for idx in ("n500", "n50"):
            add(
                f"brent.replay.h5.{idx}.{clock}",
                c[f"outcome_{idx}"],
                "pct_change",
                "% PRI open to close over 5 sessions",
                f"{rsrc}{clock}.outcome_{idx}",
                method=rmethod,
                sample="one day",
            )
    m = replay["monitoring"]
    msrc = REPLAY_REL + "#monitoring."
    add(
        "brent.replay.daily.brent_inr.return",
        m["brent_inr_return"],
        "statistic",
        "% log return x100",
        msrc + "brent_inr_return",
        method=rmethod,
        sample="one day",
    )
    add(
        "brent.replay.daily.usdinr.sum20",
        m["usdinr_20_session_sum"],
        "statistic",
        "% log return x100",
        msrc + "usdinr_20_session_sum",
        method=rmethod,
        sample="one day",
    )
    return out


def contract_facts(contract: Mapping[str, Any]) -> dict[str, Fact]:
    """Pure: the contract's fixed decision rules as displayable facts."""
    rules = contract["decision_rules"]
    table = "docs/analysis_contracts/brent_increment_v1.yaml#decision_rules."
    out = {}
    for fid, key in (
        ("brent.contract.h5.n500.min_episodes", "minimum_episodes_per_cell"),
        ("brent.contract.h5.n500.precision_pp", "precision_max_ci_half_width_pp"),
        ("brent.contract.h5.n500.useful_pp", "minimum_useful_difference_pp"),
    ):
        out[fid] = build_fact(
            fid,
            int(float(rules[key])),
            kind="count",
            unit="episodes" if "episodes" in key else "pp",
            method="Fixed in the hashed analysis contract before any outcome table",
            source_table=table + key,
            pass_id=PASS_ID,
        )
    return out


def with_brent_facts(store: FactStore, root: Path = paths.ROOT) -> FactStore:
    """Add the Brent increment facts when the pinned evidence record is present."""
    evidence_path = root / EVIDENCE_REL
    if not evidence_path.is_file():
        return store
    evidence = _load(evidence_path, EVIDENCE_SHA256)
    replay_path = root / REPLAY_REL
    replay = _load(replay_path, REPLAY_SHA256) if replay_path.is_file() else None
    from crn.analysis.brent_increment import load_contract

    contract, _ = load_contract(root)
    facts = {key: store.fact(key) for key in store.ids()}
    new = {**evidence_facts(evidence, replay), **contract_facts(contract)}
    for fid, fact in new.items():
        if fid in facts:
            raise ValueError(f"{fid}: would shadow a frozen registry fact")
        facts[fid] = fact
    return FactStore(facts)
