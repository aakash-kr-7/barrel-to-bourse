"""Browser check for the offline dashboard routes and the public companion.

Checks desktop (1440) and phone (390) widths: landing, Detailed analysis, the guided
replay, keyboard-only selection and focus return, horizontal overflow, direct links,
replay reset and, for the offline file, that it runs with networking disabled.
Serve public-companion/ locally first (for example `python -m http.server 5181`).

Usage: python dashboard/scripts/views.py <dist_html> <public_url> <out_dir>
Writes report.json and screenshots into out_dir. Exit 1 on any failure.
"""

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

DIST = Path(sys.argv[1]).resolve()
PUBLIC = sys.argv[2].rstrip("/") + "/"
OUT = Path(sys.argv[3])
OUT.mkdir(parents=True, exist_ok=True)
WIDTHS = [(1440, 900), (390, 844)]
SHOWN = (
    "[...document.querySelectorAll('main > [data-view]')]"
    ".filter(n => !n.hidden).map(n => n.dataset.view)"
)
report: dict = {"offline": {}, "public": {}, "failures": []}


def fail(msg: str) -> None:
    report["failures"].append(msg)


def overflow(page) -> int:
    return page.evaluate(
        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )


def active(page) -> str:
    return page.evaluate(
        "(() => { const n = document.activeElement;"
        " return n ? (n.id || n.className || n.tagName) : ''; })()"
    )


def tab_to(page, predicate: str, limit: int = 120) -> bool:
    for _ in range(limit):
        page.keyboard.press("Tab")
        if page.evaluate(
            f"(() => {{ const n = document.activeElement; return Boolean(n && ({predicate})); }})()"
        ):
            return True
    return False


def offline_context(browser, size):
    context = browser.new_context(viewport={"width": size[0], "height": size[1]})
    blocked: list[str] = []

    def guard(route):
        url = route.request.url
        if url.startswith(("file:", "data:", "blob:")):
            route.continue_()
        else:
            blocked.append(url)
            route.abort()

    context.route("**/*", guard)
    context.set_offline(True)
    return context, blocked


def check_offline(browser) -> None:
    url = DIST.as_uri()
    for size in WIDTHS:
        w = size[0]
        res: dict = {}
        context, blocked = offline_context(browser, size)
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
        page.on(
            "console",
            lambda m, errors=errors: errors.append(m.text) if m.type == "error" else None,
        )
        page.goto(url)
        page.wait_for_function("window.__crn && window.__crn.ready")
        page.evaluate("document.fonts.ready")

        def views(page=page):
            return page.evaluate(SHOWN)

        res["landing_view"] = views()
        res["landing_overflow"] = overflow(page)
        res["entry_points_visible"] = page.locator(".entry-points a").evaluate_all(
            "ns => ns.map(n => n.getClientRects().length > 0)"
        )
        page.screenshot(path=OUT / f"offline_{w}_landing.png")
        # Keyboard: Tab to the Detailed analysis entry point and press Enter.
        res["kbd_reach_analysis_entry"] = tab_to(
            page, "n.matches('.entry-point[href*=\"analysis\"]')"
        )
        page.keyboard.press("Enter")
        res["analysis_view"] = views()
        res["analysis_focus"] = active(page)
        res["analysis_overflow"] = overflow(page)
        page.screenshot(path=OUT / f"offline_{w}_analysis.png")
        # Keyboard filter change: focus the checked frequency radio, ArrowRight.
        page.locator('#frequency [aria-checked="true"]').focus()
        page.keyboard.press("ArrowRight")
        res["filter_mode_after_arrow"] = page.evaluate("window.__crn.mode()")
        res["heatmap_scope_label"] = page.locator("#heatmap-chart .scope-label").text_content()
        res["filtered_hash"] = page.evaluate("location.hash")
        page.locator("#reset").focus()
        page.keyboard.press("Enter")
        res["mode_after_reset"] = page.evaluate("window.__crn.mode()")
        # Source dialog: Enter opens, Escape closes, focus returns to the trigger.
        button = page.locator("#heatmap .claim-evidence .check-source")
        button.focus()
        page.keyboard.press("Enter")
        res["dialog_open"] = page.evaluate("Boolean(document.querySelector('dialog[open]'))")
        page.keyboard.press("Escape")
        res["dialog_closed"] = page.evaluate("!document.querySelector('dialog[open]')")
        res["dialog_focus_returned"] = button.evaluate("n => n === document.activeElement")
        # Rail navigation (desktop links, mobile picker).
        if w > 950:
            page.locator('.rail__link[data-target="leadlag"]').click()
        else:
            page.locator(".rail__picker select").select_option("leadlag")
        res["rail_hash"] = page.evaluate("location.hash")
        res["rail_section_visible"] = page.locator("section#leadlag").is_visible()
        res["rail_count"] = page.locator("nav.rail").count()
        res["output_kickers"] = page.locator(".output-kicker .output-scope").all_text_contents()
        page.locator('.route-nav a[data-view="analysis"]').click()
        page.evaluate("window.__crn.prepare(true)")
        res["analysis_full_overflow"] = overflow(page)
        page.screenshot(path=OUT / f"offline_{w}_analysis_full.png", full_page=True)
        # Replay, keyboard only.
        page.locator('.route-nav a[data-view="replay"]').focus()
        page.keyboard.press("Enter")
        res["replay_view"] = views()
        res["replay_focus"] = active(page)
        res["replay_outcome_hidden_before"] = page.locator("#replay-outcome").is_hidden()
        res["replay_outcome_text_before"] = page.locator("#replay-outcome").text_content()
        page.screenshot(path=OUT / f"offline_{w}_replay_step.png", full_page=True)
        res["kbd_reach_radio"] = tab_to(page, "n.name === 'replay-choice'")
        page.keyboard.press("Space")
        res["radio_checked"] = page.evaluate(
            "document.querySelector('input[name=replay-choice]:checked')?.value ?? null"
        )
        res["kbd_reach_reveal"] = tab_to(page, "n.id === 'replay-reveal'", 10)
        page.keyboard.press("Enter")
        res["replay_outcome_visible"] = page.locator("#replay-outcome").is_visible()
        res["replay_focus_after_reveal"] = active(page)
        res["replay_outcome_text"] = page.locator("#replay-outcome").inner_text()[:900]
        page.evaluate("window.__crn.prepare(true)")
        res["replay_overflow"] = overflow(page)
        page.screenshot(path=OUT / f"offline_{w}_replay_revealed.png", full_page=True)
        res["kbd_reach_reset"] = tab_to(page, "n.id === 'replay-reset'", 60)
        page.keyboard.press("Enter")
        res["replay_focus_after_reset"] = active(page)
        res["replay_reset_clean"] = page.evaluate(
            """!document.querySelector('input[name=replay-choice]:checked')
               && document.querySelector('#replay-outcome').hidden
               && document.querySelector('#replay-reveal').disabled"""
        )
        # Direct links in fresh pages.
        direct = {}
        for target, expect in (
            ("#replay", "replay"),
            ("#heatmap", "analysis"),
            ("#dictionary", "analysis"),
            ("#decision-shock", "analysis"),
            ("#dashboard", "overview"),
            (res["filtered_hash"], "analysis"),
        ):
            fresh = context.new_page()
            fresh.goto(url + target)
            fresh.wait_for_function("window.__crn && window.__crn.ready")
            shown = fresh.evaluate(SHOWN)
            direct[target] = {
                "view": shown,
                "ok": shown == [expect],
                "mode": fresh.evaluate("window.__crn.mode()"),
                "focus": active(fresh),
            }
            fresh.close()
        res["direct_links"] = direct
        res["blocked_requests"] = blocked
        res["errors"] = errors
        report["offline"][w] = res
        context.close()
        checks = {
            "landing shows overview only": res["landing_view"] == ["overview"],
            "entry points visible": all(res["entry_points_visible"])
            and len(res["entry_points_visible"]) == 2,
            "keyboard entry to analysis": res["kbd_reach_analysis_entry"]
            and res["analysis_view"] == ["analysis"],
            "analysis focus on title": res["analysis_focus"] == "analysis-title",
            "keyboard filter enters explore": res["filter_mode_after_arrow"] == "explore",
            "reset returns signed-off": res["mode_after_reset"] == "signed-off",
            "dialog focus return": res["dialog_open"]
            and res["dialog_closed"]
            and res["dialog_focus_returned"],
            "rail reaches section": res["rail_hash"] == "#leadlag" and res["rail_section_visible"],
            "one rail": res["rail_count"] == 1,
            "replay focus on title": res["replay_focus"] == "replay-title",
            "outcome hidden before decision": res["replay_outcome_hidden_before"]
            and not res["replay_outcome_text_before"],
            "keyboard reveal": res["kbd_reach_radio"]
            and res["radio_checked"]
            and res["kbd_reach_reveal"]
            and res["replay_outcome_visible"],
            "focus on outcome": res["replay_focus_after_reveal"] == "replay-outcome-title",
            "keyboard reset": res["kbd_reach_reset"]
            and res["replay_reset_clean"]
            and res["replay_focus_after_reset"] == "replay-title",
            "no overflow": max(
                res["landing_overflow"],
                res["analysis_overflow"],
                res["analysis_full_overflow"],
                res["replay_overflow"],
            )
            <= 0,
            "direct links": all(v["ok"] for v in direct.values()),
            "no network": not blocked,
            "no errors": not errors,
        }
        res["checks"] = checks
        for name, ok in checks.items():
            if not ok:
                fail(f"offline {w}: {name}")


def check_public(browser) -> None:
    for size in WIDTHS:
        w = size[0]
        res: dict = {}
        context = browser.new_context(viewport={"width": size[0], "height": size[1]})
        external: list[str] = []

        def guard(route, external=external):
            url = route.request.url
            if url.startswith(PUBLIC) or url.startswith("data:"):
                route.continue_()
            else:
                external.append(url)
                route.abort()

        context.route("**/*", guard)
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
        page.goto(PUBLIC)
        page.wait_for_function("!document.querySelector('#sim-form').hidden")
        res["overflow_top"] = overflow(page)
        res["hero_actions"] = page.locator(".hero .action").all_text_contents()
        page.screenshot(path=OUT / f"public_{w}_landing.png")
        res["kbd_reach_sim_entry"] = tab_to(page, "n.matches('.hero a[href=\"#simulate\"]')", 30)
        page.keyboard.press("Enter")
        res["hash_after_entry"] = page.evaluate("location.hash")
        res["kbd_reach_radio"] = tab_to(page, "n.name === 'sim-choice'", 30)
        page.keyboard.press("Space")
        res["radio_checked"] = page.evaluate(
            "document.querySelector('input[name=sim-choice]:checked')?.value ?? null"
        )
        res["outcome_hidden_before"] = page.locator("#sim-outcome").is_hidden()
        res["kbd_reach_reveal"] = tab_to(page, "n.id === 'sim-reveal'", 6)
        page.keyboard.press("Enter")
        res["outcome_visible"] = page.locator("#sim-outcome").is_visible()
        res["focus_after_reveal"] = active(page)
        res["outcome_text"] = page.locator("#sim-outcome").inner_text()[:700]
        page.screenshot(path=OUT / f"public_{w}_simulation.png", full_page=False)
        src = page.locator('#sim-outcome [data-source="decision"]')
        src.focus()
        page.keyboard.press("Enter")
        res["dialog_open"] = page.evaluate("Boolean(document.querySelector('dialog[open]'))")
        page.keyboard.press("Escape")
        # The dialog's close event (and its focus return) is queued; wait for it.
        page.wait_for_function("!document.querySelector('dialog[open]')")
        page.wait_for_timeout(50)
        res["dialog_focus_returned"] = src.evaluate("n => n === document.activeElement")
        page.locator("#sim-reset").focus()
        page.keyboard.press("Enter")
        res["reset_clean"] = page.evaluate(
            "!document.querySelector('input[name=sim-choice]:checked')"
            " && document.querySelector('#sim-outcome').hidden"
            " && document.querySelector('#sim-reveal').disabled"
        )
        res["focus_after_reset"] = page.evaluate("document.activeElement?.name ?? ''")
        res["overflow_full"] = overflow(page)
        for anchor in ("#compare", "#answers", "#simulate", "#decision", "#access"):
            fresh = context.new_page()
            fresh.goto(PUBLIC + anchor)
            res.setdefault("anchors", {})[anchor] = fresh.evaluate(
                f"(() => {{ const r = document.querySelector('{anchor}')"
                ".getBoundingClientRect(); return r.top < innerHeight && r.bottom > 0; })()"
            )
            fresh.close()
        page.goto(PUBLIC + "#access")
        page.screenshot(path=OUT / f"public_{w}_access.png")
        res["external_requests"] = external
        res["errors"] = errors
        report["public"][w] = res
        context.close()
        checks = {
            "two hero entry points": len(res["hero_actions"]) == 2,
            "keyboard sim": res["kbd_reach_sim_entry"]
            and res["hash_after_entry"] == "#simulate"
            and res["kbd_reach_radio"]
            and res["radio_checked"]
            and res["kbd_reach_reveal"],
            "outcome hidden before": res["outcome_hidden_before"],
            "outcome after reveal": res["outcome_visible"]
            and res["focus_after_reveal"] == "sim-outcome",
            "dialog focus return": res["dialog_open"] and res["dialog_focus_returned"],
            "reset": res["reset_clean"] and res["focus_after_reset"] == "sim-choice",
            "no overflow": max(res["overflow_top"], res["overflow_full"]) <= 0,
            "anchors": all(res["anchors"].values()),
            "no external requests": not external,
            "no errors": not errors,
        }
        res["checks"] = checks
        for name, ok in checks.items():
            if not ok:
                fail(f"public {w}: {name}")


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    check_offline(browser)
    check_public(browser)
    browser.close()
(OUT / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps({"failures": report["failures"]}, indent=1))
for side in ("offline", "public"):
    for w, res in report[side].items():
        print(side, w, {k: v for k, v in res["checks"].items()})
sys.exit(1 if report["failures"] else 0)
