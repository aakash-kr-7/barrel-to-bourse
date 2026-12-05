"""Verify signed-off dashboard text and browser/engine parity."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from playwright.sync_api import BrowserType, Page

from crn import paths
from crn.facts import format_value
from crn.verify.numcheck import reading_display, rounded_beta

HTML = paths.DASHBOARD_DIR / "dist" / "index.html"
OUT = paths.BUILD_DIR / "qa" / "dashboard"
FIXTURE = paths.DASHBOARD_DIR / "fixtures" / "out"
EXPECTED = paths.DASHBOARD_DIR / "tests" / "qa" / "expected_fact_ids.json"
TIMEOUT_MS = 30_000


def normalize(text: str) -> str:
    """Collapse presentation whitespace only."""
    return " ".join(text.split())


def read_json(path: Path) -> Any:
    """Read a UTF-8 JSON document."""
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: object) -> None:
    """Store a QA report."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )


@contextmanager
def isolated_html(html: Path) -> Iterator[str]:
    """Give the dashboard only its own file and no neighboring assets."""
    with TemporaryDirectory(prefix="crn-dashboard-") as temp:
        copied = Path(temp) / "index.html"
        shutil.copyfile(html, copied)
        yield copied.as_uri()


@contextmanager
def offline_page(
    browser_type: BrowserType,
    url: str,
    *,
    channel: str | None = None,
    viewport: tuple[int, int] = (1440, 900),
) -> Iterator[tuple[Page, list[str], list[str]]]:
    """Load an isolated dashboard and record requests and browser errors."""
    with browser_type.launch(channel=channel) as browser:
        page = browser.new_page(
            viewport={"width": viewport[0], "height": viewport[1]}, offline=True
        )
        requests: list[str] = []
        errors: list[str] = []
        page.on(
            "request",
            lambda request: (
                requests.append(request.url)
                if not request.url.startswith(("file:", "data:"))
                else None
            ),
        )
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "console",
            lambda message: errors.append(message.text) if message.type == "error" else None,
        )
        page.goto(url, wait_until="load")
        page.wait_for_function("window.__crn?.ready === true", timeout=TIMEOUT_MS)
        yield page, requests, errors


def fact_mismatches(
    page: Page, facts: dict[str, Any]
) -> tuple[list[dict[str, str]], set[str], int]:
    """Check all materialized Fact.display and interval spans against Python."""
    elements: list[dict[str, str]] = page.locator("[data-fact-id]").evaluate_all(
        """nodes => nodes.map(n => ({id: n.dataset.factId, part: n.dataset.factPart ?? '',
             text: n.textContent ?? ''}))"""
    )
    mismatches: list[dict[str, str]] = []
    seen: set[str] = set()
    for element in elements:
        key, part, actual = element["id"], element["part"], normalize(element["text"])
        seen.add(key)
        fact = facts.get(key)
        if fact is None:
            expected = "Registered fact ID"
            matched = False
        elif part == "ci" and fact["ci_low"] is not None and fact["ci_high"] is not None:
            lo = format_value(fact["kind"], fact["ci_low"])
            hi = format_value(fact["kind"], fact["ci_high"])
            expected = f"{lo} to {hi}"
            matched = actual in (expected, f"95% CI {expected}")
        elif part == "round1" and fact["kind"] == "beta":
            expected = rounded_beta(fact["value"])
            matched = actual == expected
        elif part in ("ci_low", "ci_high", "n"):  # one part of a fact [D-114]
            raw = fact["n"] if part == "n" else fact[part]
            if raw is None:
                expected, matched = f"a registered {part}", False
            else:
                expected = f"{int(raw):,}" if part == "n" else format_value(fact["kind"], raw)
                matched = actual == expected
        else:
            expected = normalize(reading_display(fact["display"]))
            matched = part == "" and actual == expected
        if not matched:
            mismatches.append({"id": key, "expected": expected, "actual": actual})
    return mismatches, seen, len(elements)


def default_fact_ids(folder: Path) -> dict[str, set[str]]:
    """Derive signed-off coverage from default display selections and exported IDs."""
    expected: dict[str, set[str]] = {}

    def take(section: str, *ids: str | None) -> None:
        expected.setdefault(section, set()).update(fid for fid in ids if fid)

    def estimates(section: str, record: dict[str, Any], *fields: str) -> None:
        take(section, *(record[field]["fact_id"] for field in fields))

    def result(name: str) -> Any:
        return read_json(folder / "results" / f"{name}.json")

    headline = read_json(folder / "narrative.json")["headline"]
    if headline["action"] != "PENDING":
        take("headline", headline["key_fact_id"])
    factors = {"brent_usd", "usdinr"}
    indices = {"n50", "n500"}
    for row in result("q2_kpi")["pairs"]:
        x, y = row["pair"].split("__")
        if x in factors and y in indices:
            estimates("metrics", row, "latest", "hist_mean", "pctile")
        if row["pair"] == "brent_usd__n500":
            estimates("rolling", row, "latest")
    for cell in result("q1_corr")["frequencies"]["daily"]["cells"]:
        if cell["x"] != "brent_inr" and cell["y"] != "brent_inr":
            take("heatmap", cell["fact_id"])
    for curve in result("q3_leadlag")["curves"]:
        if (curve["x"], curve["y"], curve["freq"], curve["y_return"]) == (
            "brent_usd",
            "n500",
            "daily",
            "close_to_close",
        ):
            take("leadlag", *curve["fact_ids"].values())
    for row in result("q3_tz_split")["rows"]:
        if row["test"] == "tz_split" and row["y"] == "n500":
            take("leadlag", row["fact_id"])
    models = result("q5_models")
    for model in models["models"]:
        if model["freq"] == "daily":
            coefficients = [coefficient["fact_id"] for coefficient in model["coefs"]]
            take("rupees", *coefficients)
            if model["spec"] == "two_factor":
                take("metrics", *coefficients)
            estimates("rupees", model, "r2", "adj_r2", "aic", "bic", "oos_r2")
    for test in models["tests"]:
        if test["freq"] == "daily" and test["test"] == "wald_equal_betas":
            estimates("rupees", test, "stat", "p")
    estimates("rupees", result("q5_variance"), "share_oil", "share_fx", "corr_inr_usd")
    spread = result("q4_spread")
    for row in spread["betas"]:
        if row["freq"] == "daily" and row["y"] in indices:
            take("spread", row["fact_id"])
    for row in spread["diff_boot"]:
        if row["freq"] == "daily":
            estimates("spread", row, "diff")
    for row in spread["spread_corr"]:
        if row["freq"] != "annual_cy":
            estimates("spread", row, "r")
    for row in spread["sector_weights"]["rows"]:
        estimates("spread", row, "n50", "n500")
    regimes = result("regimes")
    for split in regimes["splits"]:
        for row in split["rows"]:
            if row["pair"].endswith("__n500"):
                estimates("regimes", row, "rho", "beta")
                if row["rho_fr"]["value"] is not None:
                    estimates("regimes", row, "rho_fr")
        for row in split["diff_tests"]:
            if row["pair"].endswith("__n500"):
                estimates("regimes", row, "diff", "p")
    estimates("regimes", regimes["h3"], "rho_demand", "rho_supply", "diff")
    estimates("regimes", regimes["h6"], "beta_2022", "beta_2026", "abs_diff")
    shock = result("decision_shock")
    if shock["status"] == "complete":
        for row in shock["summary"]:
            if row["trigger"] == "primary" and row["index"] in indices:
                estimates("decisions", row, "p_loss_trigger", "p_loss_baseline")
                if row["index"] == "n500":
                    estimates("decisions", row, "n_episodes")
        for row in shock["gate"]:
            estimates("decisions", row, "value")
            for detail in row.get("detail_values", []):
                estimates("decisions", detail, "value")
    hedge = result("decision_hedge")
    if hedge["status"] == "complete":
        for row in hedge["metrics"]:
            estimates(
                "decisions",
                row,
                "ann_vol",
                "cvar5",
                "max_dd",
                "cost_drag",
                "turnover",
                "avg_notional",
            )
        for row in hedge["diffs"]:
            estimates("decisions", row, "diff")
    model = result("decision_model")
    if model["status"] == "complete":
        for row in model["bss"]:
            estimates("decisions", row, "value")
    replay = result("decision_replay")
    if replay["status"] == "complete":
        for row in replay["timeline"]:
            estimates("decisions", row, "value")
    return expected


def provenance_mismatches(page: Page, meta: dict[str, Any]) -> list[str]:
    """Compare the provenance shown in Sources and methods to the source metadata."""
    values = page.locator("[data-provenance]").evaluate_all(
        "nodes => nodes.map(n => [n.dataset.provenance, n.textContent])"
    )
    issues = [
        key for key, value in values if key not in meta or value != (meta[key] or "Unavailable")
    ]
    if {k for k, _ in values} != {"facts_sha256", "build_time_ist", "git_commit"}:
        issues.append("Provenance is incomplete")
    if meta["data_source"] == "real" and not all(
        re.fullmatch(
            r"Facts checksum [0-9a-f]{64} · Build time \(IST\) .+ · Commit [0-9a-f]{40}",
            normalize(text),
        )
        for text in page.locator(".provenance").all_text_contents()
    ):
        issues.append("Provenance format is incorrect")
    return issues


def chart_label_mismatches(page: Page) -> list[str]:
    """Compare visible direct value labels with the same chart's checked facts (SA-4)."""
    # The direct series labels carry the ink token. Axis ticks have their own token.
    charts = page.locator("#sector-weights, #loss-probability").evaluate_all("""nodes => {
      const ink = getComputedStyle(document.documentElement).getPropertyValue('--ink').trim();
      return nodes.map(chart => ({id: chart.id,
        labels: [...chart.querySelectorAll('.plot svg text')].filter(node =>
          node.getAttribute('fill') === ink && /\\d/.test(node.textContent)
        ).map(node => node.textContent),
        values: [...chart.querySelectorAll('tbody [data-fact-id]:not([data-fact-part])')]
          .map(node => node.textContent)
      }));
    }""")
    return [
        f"{chart['id']}: {label}"
        for chart in charts
        for label in (
            (Counter(chart["labels"]) - Counter(chart["values"])).elements()
            if chart["labels"] or not chart["values"]
            else ["No direct labels were rendered"]
        )
    ]


def verify_parity(html: Path, out: Path, *, fixture: bool = False) -> dict[str, Any]:
    """Compare the built page to its source facts and run all in-page cases."""
    from playwright.sync_api import sync_playwright

    folder = FIXTURE if fixture else paths.DASHBOARD_DATA_DIR
    facts_path = folder / "facts.json"
    meta = read_json(folder / "meta.json")
    expected_sha = hashlib.sha256(facts_path.read_bytes()).hexdigest()
    facts = read_json(facts_path)["facts"]
    rules = read_json(EXPECTED)
    default_ids = default_fact_ids(folder)
    with (
        isolated_html(html) as url,
        sync_playwright() as pw,
        offline_page(pw.chromium, url) as (page, requests, errors),
    ):
        page.get_by_role("button", name="Detailed analysis", exact=True).click()
        page.evaluate("window.__crn.prepare()")
        page.locator("details[data-chart-data]").evaluate_all(
            "nodes => nodes.forEach(n => n.open = true)"
        )
        page.wait_for_function("""[...document.querySelectorAll('.chart details[open]')]
            .every(n => n.querySelector('table') || n.querySelector('.error-box'))""")
        for chapter in ("decisions", "spread"):
            page.locator(f'.rail__link[data-target="{chapter}"]').click()
            page.evaluate("window.__crn.prepare(true)")
        matches, seen, count = fact_mismatches(page, facts)
        provenance = provenance_mismatches(page, meta)
        chart_labels = chart_label_mismatches(page)
        pin_copy = (page.locator("#rolling").text_content() or "").count(
            "Pins mark verified events coincident with the highlighted periods."
        )
        missing: dict[str, list[str]] = {}
        for section, spec in rules.items():
            actual = set(
                page.locator(f"#{section} [data-fact-id]").evaluate_all(
                    "nodes => nodes.map(n => n.dataset.factId)"
                )
            )
            eligible = spec["required_if_present"]
            if section == "decisions" and all(
                read_json(folder / "results" / f"decision_{name}.json")["status"] == "pending"
                for name in ("shock", "hedge", "model", "replay")
            ):
                continue
            if (
                section == "headline"
                and read_json(folder / "narrative.json")["headline"]["action"] == "PENDING"
            ):
                eligible = [meta["cutoff_fact_id"]]
            required = {key for key in eligible if key in facts} | default_ids.get(section, set())
            deficiencies = sorted(required - actual)
            if not actual:
                deficiencies.append("(no facts)")
            if spec.get("prefixes"):
                for prefix in spec["prefixes"]:
                    if any(re.search(prefix, key) for key in facts) and not any(
                        re.search(prefix, key) for key in actual
                    ):
                        deficiencies.append(prefix)
            if deficiencies:
                missing[section] = deficiencies
        cases = page.evaluate("window.__crn.parity()")
        sha = page.evaluate("window.__crn.factsSha256")
        mode = page.evaluate("window.__crn.mode()")
        render_errors = page.locator(".error-box").all_text_contents()
        report = {
            "ok": bool(
                count
                and cases
                and not (
                    matches
                    or missing
                    or provenance
                    or chart_labels
                    or pin_copy != 1
                    or requests
                    or errors
                    or render_errors
                    or mode != "signed-off"
                    or sha != expected_sha
                    or not all(case["ok"] for case in cases)
                )
            ),
            "n_elements": count,
            "n_facts_shown": len(seen),
            "required_fact_ids": {section: sorted(ids) for section, ids in default_ids.items()},
            "mismatches": matches,
            "provenance_mismatches": provenance,
            "chart_label_mismatches": chart_labels,
            "rolling_pin_help_occurrences": pin_copy,
            "missing": missing,
            "parity_cases": cases,
            "mode": mode,
            "facts_sha256": sha,
            "expected_sha256": expected_sha,
            "requests": requests,
            "errors": errors.copy(),
            "render_errors": render_errors,
        }
    write_json(out / "parity.json", report)
    return report
