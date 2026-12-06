"""Exercise presets and short selections and rebuild a seeded sample in Python."""

from __future__ import annotations

import itertools
from datetime import date, timedelta
from pathlib import Path
from random import Random
from typing import Any

import numpy as np
import pandas as pd
import yaml
from playwright.sync_api import sync_playwright
from qa_common import arguments, input_folder, report
from scipy.stats import rankdata

from crn import paths
from crn.align.resample import resample
from crn.verify.parity import fact_mismatches, isolated_html, offline_page, read_json

FREQS = ("daily", "weekly", "monthly", "annual_fy")
CRUDE = ("usd", "inr", "both")
INDICES = ("n50", "n500", "both")
LEVEL = {
    "brent_usd": "brent_usd",
    "brent_inr": "brent_inr",
    "usdinr": "usdinr",
    "n50": "n50_tri",
    "n500": "n500_tri",
}
EXPLORE = "Exploring selected period — not the signed-off result"
TOLERANCE = 1e-9
FISHER_Z = 1.959963984540054


def states(
    meta: dict[str, Any], sessions: list[str], rng: Random
) -> tuple[list[dict[str, str]], list[int], set[int]]:
    """Build all preset combinations and the seeded random selections."""
    start, end = meta["analysis_start"], meta["analytical_cutoff"]
    windows = (
        (start, end),
        (start, "2020-02-14"),
        ("2020-02-15", "2020-06-30"),
        ("2022-01-01", "2022-12-31"),
        ("2026-01-01", end),
        (meta["holdout_start"], end),
    )
    grid = [
        dict(start=first, end=last, freq=freq, crude=crude, index=index)
        for (first, last), freq, crude, index in itertools.product(windows, FREQS, CRUDE, INDICES)
    ]
    base = date.fromisoformat(start)
    span = (date.fromisoformat(end) - base).days
    forced: dict[int, int] = {}
    for i in range(200):
        freq = rng.choice(FREQS)
        if i < 40:
            length = (5, 20, 59, 1)[i // 10]
            first_index = rng.randrange(len(sessions) - length + 1)
            first, last = sessions[first_index], sessions[first_index + length - 1]
            if i % 10 < 2:
                freq = "daily"
            if freq == "daily":
                forced[len(grid)] = length
        else:
            lower, upper = sorted([rng.randint(0, span), rng.randint(0, span)])
            first, last = (
                (base + timedelta(days=lower)).isoformat(),
                (base + timedelta(days=upper)).isoformat(),
            )
        grid.append(
            dict(
                start=first, end=last, freq=freq, crude=rng.choice(CRUDE), index=rng.choice(INDICES)
            )
        )
    boundary = set(forced)
    samples = rng.sample(sorted(boundary), 6)
    low = [i for i, item in enumerate(grid) if item["freq"] in {"weekly", "monthly"}]
    samples += rng.sample(low, 8)
    daily = [
        i
        for i, item in enumerate(grid)
        if item["freq"] == "daily"
        and i not in samples
        and (item["start"], item["end"]) != (start, end)
    ]
    samples += rng.sample(daily, 6)
    return grid, samples, boundary


def corr(a: np.ndarray, b: np.ndarray) -> float | None:
    """Two-pass Pearson on aligned, finite data."""
    x, y = a - np.mean(a), b - np.mean(b)
    denominator = float(np.sqrt(np.dot(x, x) * np.dot(y, y)))
    return float(np.clip(np.dot(x, y) / denominator, -1, 1)) if denominator else None


def slope(y: np.ndarray, x: np.ndarray) -> float | None:
    """Two-pass one-factor OLS slope."""
    yc, xc = y - np.mean(y), x - np.mean(x)
    variance = float(np.dot(xc, xc))
    return float(np.dot(yc, xc) / variance) if variance else None


def compare_state(sample: dict[str, Any], frame: pd.DataFrame) -> list[str]:
    """Check every exported pair, Fisher interval, beta, lag and last rolling value."""
    failures: list[str] = []
    filters = sample["filters"]
    selected = frame.loc[
        (frame["date"] >= pd.Timestamp(filters["start"]))
        & (frame["date"] <= pd.Timestamp(filters["end"]))
    ]
    n = len(selected)
    lag_max = 8 if filters["freq"] == "weekly" else 20

    def check(label: str, actual: float | None, expected: float | None) -> None:
        if (actual is None) != (expected is None) or (
            actual is not None and expected is not None and abs(actual - expected) > TOLERANCE
        ):
            failures.append(f"{label}: {actual} != {expected}")

    def guarded(label: str, actual: dict[str, Any], expected: float | None, key: str) -> None:
        if (actual["kind"] == "insufficient") != (expected is None):
            failures.append(f"{label}: unexpected guard")
        check(label, actual.get(key), expected)

    if not sample["pairs"]:
        return ["No recompute pairs"]
    for row in sample["pairs"]:
        pair = row["pair"]
        x, y = pair.split("__")
        a, b = selected[x].to_numpy(float), selected[y].to_numpy(float)
        rho = corr(a, b) if n >= 20 else None
        spear = corr(rankdata(a), rankdata(b)) if n >= 20 else None
        guarded(pair + " Pearson", row["pearson"], rho, "r")
        guarded(pair + " Spearman", row["spearman"], spear, "r")
        for label, value, result in (
            ("Pearson", rho, row["pearson"]),
            ("Spearman", spear, row["spearman"]),
        ):
            if value is not None:
                bounded = np.clip(value, -1 + 1e-12, 1 - 1e-12)
                z = np.arctanh(bounded)
                radius = FISHER_Z / np.sqrt(n - 3)
                bounds = result.get("ci") or {}
                check(f"{pair} {label} Fisher low", bounds.get("lo"), float(np.tanh(z - radius)))
                check(f"{pair} {label} Fisher high", bounds.get("hi"), float(np.tanh(z + radius)))
                if result.get("n") != n:
                    failures.append(f"{pair} {label}: expected {n} observations")
        guarded(pair + " OLS", row["beta"], slope(b, a) if n >= 30 else None, "beta")
        beta2 = row["beta2"]
        if n >= 30:
            columns = selected[["brent_usd", "usdinr"]].to_numpy(float)
            estimates, _, rank, _ = np.linalg.lstsq(
                columns - columns.mean(axis=0), b - b.mean(), rcond=None
            )
            for i in range(2):
                guarded(
                    pair + f" OLS two-factor {i + 1}",
                    beta2,
                    float(estimates[i]) if rank == 2 else None,
                    f"b{i + 1}",
                )
        elif beta2["kind"] != "insufficient":
            failures.append(pair + " OLS two-factor: guard expected")
        lead = row["lead"]
        if (lead["kind"] == "insufficient") != (n - lag_max < 20):
            failures.append(pair + " lead-lag: unexpected guard")
        if lead["kind"] == "ok":
            if [point["k"] for point in lead["lags"]] != list(range(-lag_max, lag_max + 1)):
                failures.append(pair + " lead-lag: incomplete curve")
            for point in lead["lags"]:
                k = point["k"]
                aa, bb = (a[-k:], b[:k]) if k < 0 else (a[:-k], b[k:]) if k else (a, b)
                check(f"{pair} lag {k}", point["rho"], corr(aa, bb))
                if point["n"] != len(aa):
                    failures.append(f"{pair} lag {k}: wrong observation count")
        rolling = row["rolling"]
        if (rolling["kind"] == "insufficient") != (n < 60):
            failures.append(pair + " rolling: unexpected guard")
        if rolling["kind"] == "ok":
            last = rolling["last"]
            check(
                pair + " last rolling correlation",
                rolling["rho"][last] if last >= 0 else None,
                corr(a[-60:], b[-60:]),
            )
    return failures


def check(html: Path, out: Path, fixture: bool) -> int:
    """Check the browser grid, reset and the independent Python sample."""
    folder = input_folder(fixture)
    meta = read_json(folder / "meta.json")
    daily = read_json(folder / "returns_daily.json")
    levels = read_json(folder / "levels_daily.json")
    facts = read_json(folder / "facts.json")["facts"]
    study = yaml.safe_load(paths.STUDY_YAML.read_text(encoding="utf-8"))
    grid, samples, boundary = states(meta, daily["dates"], Random(study["seed"]))
    level_frame = pd.DataFrame({"date": pd.to_datetime(levels["dates"]), **levels["columns"]})
    raw = {
        "daily": pd.DataFrame(
            {
                "date": pd.to_datetime(daily["dates"]),
                **{key: daily["columns"][f"r_{key}"] for key in LEVEL},
            }
        )
    }
    for freq in ("weekly", "monthly"):
        table = resample(
            level_frame,
            freq,
            date.fromisoformat(meta["analysis_start"]),
            date.fromisoformat(meta["analytical_cutoff"]),
            tuple(LEVEL.values()),
        ).table
        raw[freq] = table.loc[
            table["in_sample"], ["period_end_date", *(f"r_{value}" for value in LEVEL.values())]
        ].rename(columns={"period_end_date": "date", **{f"r_{v}": k for k, v in LEVEL.items()}})
    issues: list[dict[str, Any]] = []
    verified = []
    with (
        isolated_html(html) as url,
        sync_playwright() as pw,
        # Explore exhibits live on the Detailed analysis route; open it so the visible
        # insufficient-data messages can be checked.
        offline_page(pw.chromium, url + "#analysis") as (page, requests, errors),
    ):
        page.evaluate("window.__crn.prepare()")
        headline = page.evaluate("window.__crn.headlineText()")
        commentary = page.locator("#commentary").text_content()
        for i, filters in enumerate(grid):
            state = page.evaluate(
                """async ({filters, checkSample}) => {
              const qa = window.__crn;
              await qa.setFilters(filters);
              const main = document.querySelector('main');
              return {
                mode: qa.mode(), headline: qa.headlineText(),
                commentary: main.querySelector('#commentary').textContent,
                // The dictionary intentionally names NaN as a missing-value encoding.
                bad_text: [...main.querySelectorAll('.section-slot:not([data-slot="dictionary"])')]
                  .map(n => n.innerText).join(' ')
                  .match(/(?:\\b(?:NaN|undefined|Infinity|null)\\b|\\[object)/g) ?? [],
                errors: main.querySelectorAll('.error-box').length,
                label: document.querySelector('.explore-bar:not([hidden]) > span')
                  ?.textContent ?? '',
                reset: !document.querySelector('#reset').disabled,
                insufficient: [...main.querySelectorAll('[data-insufficient]')]
                  .filter(n => n.getClientRects().length).map(n => n.textContent),
                sample: checkSample ? qa.exploreSample() : null,
              };
            }""",
                {"filters": filters, "checkSample": i in samples or i in boundary},
            )
            expected_mode = (
                "signed-off"
                if (filters["start"], filters["end"], filters["freq"])
                == (meta["analysis_start"], meta["analytical_cutoff"], "daily")
                else "explore"
            )
            failures = []
            if state["mode"] != expected_mode or (
                expected_mode == "explore" and (state["label"] != EXPLORE or not state["reset"])
            ):
                failures.append("Incorrect mode, explore label or reset state")
            if state["bad_text"] or state["errors"]:
                failures.append(
                    f"Invalid render: {state['bad_text']}, {state['errors']} error boxes"
                )
            if headline != state["headline"] or commentary != state["commentary"]:
                failures.append("Headline or commentary changed")
            if filters["freq"] == "annual_fy" and not any(
                "Annual figures exist only" in msg for msg in state["insufficient"]
            ):
                failures.append("Missing FY guard")
            sample = state["sample"]
            if sample:
                messages = state["insufficient"]
                for pair in sample["pairs"]:
                    for stat in ("pearson", "rolling", "beta2"):
                        result = pair[stat]
                        if result["kind"] == "insufficient" and result["message"] not in messages:
                            failures.append(f"Missing {pair['pair']} {stat} guard message")
            if i in samples:
                differences = compare_state(sample, raw[filters["freq"]])
                verified.append(
                    {
                        "state": i,
                        "filters": filters,
                        "ok": not differences,
                        "differences": differences,
                    }
                )
            if failures:
                issues.append({"state": i, "filters": filters, "failures": sorted(set(failures))})
        page.get_by_role("button", name="Reset to study dates").click()
        mismatches, _, _ = fact_mismatches(page, facts)
        reset_ok = (
            # Reset clears the filter state; the hash keeps only the current route.
            page.evaluate(
                "window.__crn.mode() === 'signed-off' && ['', '#analysis'].includes(location.hash)"
            )
            and not mismatches
        )
        page.locator('.route-nav a[data-view="analysis"]').click()
        page.locator('.rail__link[data-target="heatmap"]').click()
        page.locator('#frequency [data-value="annual_fy"]').click()
        fy_ok = (
            page.locator("#heatmap p.source")
            .get_by_text(meta["annual_caveat"], exact=False)
            .is_visible()
        )
        browser_issues = [*requests, *errors]
    matches = sum(row["ok"] for row in verified)
    return report(
        out,
        "torture",
        {
            "ok": not (issues or browser_issues) and reset_ok and fy_ok and matches == len(samples),
            "states": len(grid),
            "state_failures": issues,
            "browser_issues": browser_issues,
            "reset_ok": reset_ok,
            "signed_off_fy_caveat": fy_ok,
            "recomputes": verified,
            "tolerance": TOLERANCE,
        },
        f"{len(grid) - len(issues)}/{len(grid)} states clean; "
        f"{matches}/{len(samples)} Python recomputes",
    )


if __name__ == "__main__":
    args = arguments(__doc__ or "Dashboard torture test").parse_args()
    raise SystemExit(check(args.html, args.out, args.fixture))
