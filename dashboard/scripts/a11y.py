"""Audit the dashboard with axe-core and real keyboard navigation."""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright
from qa_common import arguments, explore_filters, input_folder, report

from crn import paths
from crn.verify.parity import isolated_html, offline_page

AXE = paths.DASHBOARD_DIR / "node_modules" / "axe-core" / "axe.min.js"
FILTERS = ("preset", "start", "end", "frequency", "crude", "index", "reset")


def check(html: Path, out: Path, fixture: bool) -> int:
    """Enforce critical axe, keyboard and accessible chart criteria."""
    findings: dict[str, list[dict[str, object]]] = {}
    issues: list[str] = []
    with (
        isolated_html(html) as url,
        sync_playwright() as pw,
        offline_page(pw.chromium, url) as (page, requests, errors),
    ):
        page.evaluate("window.__crn.prepare(true)")
        page.add_script_tag(path=AXE)

        def scan(name: str) -> None:
            findings[name] = page.evaluate("""async () => (await axe.run()).violations
                .map(({id, impact, description, nodes}) => ({
                  id, impact, description, targets: nodes.map(n => n.target)
                }))""")

        def navigate(chapter: str) -> None:
            page.locator(f'.rail__link[data-target="{chapter}"]').click()

        scan("dashboard_overview")
        question = page.get_by_role("searchbox", name="Your question")
        question.fill("What mistakes did AI make?")
        question.press("Enter")
        if (
            not page.locator(".question-box__answer")
            .get_by_text("What did AI get wrong?")
            .is_visible()
        ):
            issues.append("The offline question box did not answer a keyboard submission")
        if question.evaluate("n => parseFloat(getComputedStyle(n).outlineWidth)") < 2:
            issues.append("The question field has no visible focus outline")
        scan("dashboard_question_answered")
        page.get_by_role("button", name="Dark mode").click()
        scan("dark_dashboard_overview")
        page.get_by_role("button", name="Dark mode").click()
        page.get_by_role("button", name="Detailed analysis", exact=True).click()
        chapters = page.locator(".rail__link").evaluate_all(
            "links => links.map(n => n.dataset.target)"
        )
        for chapter in chapters:
            navigate(chapter)
            scan(f"signed_off_{chapter}")

        navigate("headline")
        page.locator("#headline a[href='#decision-shock']:visible").first.click()
        if (
            not page.locator("#decision-shock").is_visible()
            or page.locator("#headline").is_visible()
        ):
            issues.append("A finding link did not open its decision test")
        page.go_back()
        if not page.locator("#headline").is_visible():
            issues.append("Browser Back did not restore the finding")
        navigate("audit")
        page.locator("#audit a[href='#dictionary']:visible").first.click()
        search = page.locator("#dictionary-query")
        search.fill("zzzz_no_matching_column")
        if not page.get_by_text("No matching columns.", exact=True).is_visible():
            issues.append("Dictionary search did not show an empty state")
        search.clear()
        if not page.get_by_role("region", name="Dictionary results").is_visible():
            issues.append("Clearing the dictionary search did not restore its rows")
        page.get_by_role("button", name="Dark mode").click()
        scan("dark_dictionary")
        navigate("headline")
        scan("dark_headline")
        navigate("heatmap")
        page.evaluate("window.__crn.prepare(true)")
        scan("dark_heatmap")
        page.get_by_role("button", name="Dark mode").click()

        page.evaluate("f => window.__crn.setFilters(f)", explore_filters(input_folder(fixture)))
        navigate("heatmap")
        if "&v=heatmap" not in page.url or page.evaluate("window.__crn.mode()") != "explore":
            issues.append("Opening a chapter lost the selected filters")
        page.evaluate("window.__crn.prepare(true)")
        page.locator("#preset").focus()
        scan("explore")
        page.keyboard.press("Shift+Tab")
        reached = []
        for _ in range(45):
            page.keyboard.press("Tab")
            focused = page.evaluate("""() => {
              const n = document.activeElement;
              const style = getComputedStyle(n);
              return {id: n.closest('[role="radiogroup"]')?.id ?? n.id,
                      width: parseFloat(style.outlineWidth),
                      style: style.outlineStyle, text: n.textContent?.trim().slice(0, 70) ?? ''};
            }""")
            if focused["id"] in FILTERS and focused["id"] not in [item["id"] for item in reached]:
                reached.append(focused)
            if len(reached) == len(FILTERS):
                break
        if [item["id"] for item in reached] != list(FILTERS):
            issues.append("Filter keyboard traversal order differs from the specification")
        if any(item["width"] < 2 or item["style"] == "none" for item in reached):
            issues.append("A filter has no visible 2px focus outline")
        radio = page.locator("#crude [aria-checked='true']")
        before = radio.get_attribute("data-value")
        radio.focus()
        page.keyboard.press("ArrowRight")
        if page.locator("#crude [aria-checked='true']").get_attribute("data-value") == before:
            issues.append("The crude radiogroup did not respond to ArrowRight")
        page.locator("#reset").click()
        navigate("headline")
        method = page.locator("#headline .detail-fold").last
        method.locator("summary").focus()
        page.keyboard.press("Enter")
        if method.get_attribute("open") is None:
            issues.append("Enter did not open Method and source")
        page.keyboard.press("Space")
        if method.get_attribute("open") is not None:
            issues.append("Space did not close Method and source")
        page.locator(".detail-fold, .chart details").evaluate_all(
            "nodes => nodes.forEach(n => n.open = true)"
        )
        page.wait_for_function("""[...document.querySelectorAll('.chart details')]
          .every(n => n.querySelector('table') || n.querySelector('.error-box'))""")
        for chapter in chapters:
            navigate(chapter)
            scan(f"tables_expanded_{chapter}")
        navigate("heatmap")
        checks = page.evaluate("""() => {
          const charts = [...document.querySelectorAll('.chart:has(.plot)')];
          const options = window.__crn.chartOptions();
          const targets = options.map(o => {
            const series = o.series ?? [];
            const heatmap = series.find(s => s.type === 'heatmap');
            if (heatmap) return heatmap.data.length;
            const dots = series.find(s => s.type === 'scatter' && s.symbolSize === 8);
            if (dots) return dots.data.length;
            return o.yAxis?.data?.length ?? o.xAxis?.data?.length ?? 0;
          });
          return {
            no_label: charts.filter(c => !c.querySelector('[role="img"]')
                         ?.getAttribute('aria-label')).map(c => c.id),
            no_caption: charts.filter(c => !c.querySelector('details table caption'))
                         .map(c => c.id),
            wrong_rows: charts.filter((c, i) => targets[i] &&
              c.querySelectorAll('details tbody tr').length !== targets[i]).map(c => c.id),
            non_significant: document.querySelector('#heatmap')?.innerText.includes('(n.s.)'),
            gate: [...document.querySelectorAll('.gate-pass,.gate-fail')]
                   .every(n => /(?:Pass|Fail)/.test(n.textContent)),
            dashed: options.some(o => o.series?.some(s =>
              (s.name ?? '').includes('Nifty 500') && s.lineStyle?.type === 'dashed')),
          };
        }""")
        for key in ("no_label", "no_caption", "wrong_rows"):
            if checks[key]:
                issues.append(f"{key}: {', '.join(checks[key])}")
        for key in ("non_significant", "gate", "dashed"):
            if not checks[key]:
                issues.append(f"Colour-independent encoding missing: {key}")
        issues.extend([*requests, *errors, *page.locator(".error-box").all_text_contents()])
    severe = sum(
        violation["impact"] in {"critical", "serious"}
        for scan_results in findings.values()
        for violation in scan_results
    )
    return report(
        out,
        "a11y",
        {
            "ok": not (severe or issues),
            "severe": severe,
            "violations": findings,
            "keyboard": reached,
            "issues": issues,
            "chart_checks": checks,
        },
        f"{severe} serious or critical violations; {len(issues)} other gate failures",
    )


if __name__ == "__main__":
    args = arguments(__doc__ or "Dashboard accessibility check").parse_args()
    raise SystemExit(check(args.html, args.out, args.fixture))
