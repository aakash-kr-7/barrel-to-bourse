"""Run cold single-file loads with Chromium and Microsoft Edge."""

from __future__ import annotations

from pathlib import Path
from statistics import median
from typing import Any

from playwright.sync_api import Error, sync_playwright
from qa_common import arguments, input_folder, report

from crn.verify.parity import isolated_html, offline_page, read_json


def check(html: Path, out: Path, fixture: bool) -> int:
    """Enforce portability, local fonts and timing budgets."""
    size = html.stat().st_size
    meta = read_json(input_folder(fixture) / "meta.json")
    channels: dict[str, Any] = {}
    with isolated_html(html) as url, sync_playwright() as pw:
        for name, channel in (("Chromium", None), ("Edge", "msedge")):
            runs = []
            try:
                for _ in range(3):
                    with offline_page(pw.chromium, url, channel=channel) as (
                        page,
                        requests,
                        errors,
                    ):
                        page.evaluate("document.fonts.ready")
                        result = page.evaluate("""async () => {
                            const fonts = await Promise.all([
                              document.fonts.load('15px IBM Plex Sans'),
                              document.fonts.load('15px IBM Plex Mono'),
                            ]);
                            const header = document.querySelector('#start');
                            const start = new Date(header.min);
                            start.setUTCDate(start.getUTCDate() + 1);
                            const timer = performance.now();
                            await window.__crn.setFilters({
                              start: start.toISOString().slice(0, 10), freq: 'daily'
                            });
                            const interaction = performance.now() - timer;
                            const explore = window.__crn.measureFullDailyExplore();
                            const navigation = performance.getEntriesByType('navigation')[0];
                            const visible = selector =>
                              Boolean(document.querySelector(selector)?.getClientRects().length);
                            return {
                              render_ms: window.__crn.renderMs,
                              navigation_ms: navigation.domContentLoadedEventEnd,
                              explore_ms: explore,
                              interaction_ms: interaction,
                              font_sans: fonts[0].length > 0 &&
                                document.fonts.check('15px IBM Plex Sans'),
                              font_mono: fonts[1].length > 0 &&
                                document.fonts.check('15px IBM Plex Mono'),
                              fixture: visible('[data-banner="fixture"]'),
                              unfrozen: visible('[data-banner="unfrozen"]'),
                            };
                        }""")
                        result["requests"] = requests.copy()
                        result["errors"] = (
                            errors.copy() + page.locator(".error-box").all_text_contents()
                        )
                        runs.append(result)
            except Error as error:
                message = str(error)
                missing_edge = name == "Edge" and (
                    "not found" in message or "doesn't exist" in message
                )
                channels[name] = {
                    "status": "skipped" if missing_edge else "failed",
                    "reason": message,
                }
                continue
            timing = {
                key: median(run[key] for run in runs)
                for key in ("render_ms", "navigation_ms", "explore_ms", "interaction_ms")
            }
            clean = all(
                not run["requests"]
                and not run["errors"]
                and run["font_sans"]
                and run["font_mono"]
                and run["fixture"] == fixture
                and run["unfrozen"] == (not meta["frozen"])
                for run in runs
            )
            within = (
                timing["render_ms"] < 1500
                and timing["navigation_ms"] < 1500
                and timing["explore_ms"] < 300
                and timing["interaction_ms"] < 300
            )
            channels[name] = {
                "status": "passed" if clean and within else "failed",
                **timing,
                "runs": runs,
            }
    ok = (
        size <= 8_000_000
        and channels["Chromium"]["status"] == "passed"
        and channels["Edge"]["status"] in ({"passed", "skipped"} if fixture else {"passed"})
    )
    statuses = ", ".join(f"{name} {result['status']}" for name, result in channels.items())
    return report(
        out,
        "offline",
        {"ok": ok, "size_bytes": size, "channels": channels},
        f"{size:,} bytes; {statuses}",
    )


if __name__ == "__main__":
    args = arguments(__doc__ or "Offline check").parse_args()
    raise SystemExit(check(args.html, args.out, args.fixture))
