"""Capture dashboard screenshots and a printable signed-off PDF."""

from __future__ import annotations

import hashlib
from pathlib import Path

from playwright.sync_api import sync_playwright
from pypdf import PdfReader
from qa_common import arguments, explore_filters, input_folder, report

from crn.verify.parity import isolated_html, offline_page, read_json, write_json

VIEWPORTS = ((1440, 900), (1280, 800), (390, 844))
SECTIONS = (
    "headline",
    "metrics",
    "heatmap",
    "rolling",
    "leadlag",
    "rupees",
    "spread",
    "regimes",
    "decisions",
    "commentary",
    "compile",
    "ai",
    "audit",
    "dictionary",
)


def check(html: Path, out: Path, figures: Path, fixture: bool) -> int:
    """Capture every expected view and verify the files and print page count."""
    figures.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []
    issues: list[str] = []
    pdf = figures / "signed_off.pdf"
    folder = input_folder(fixture)
    fx_phrase = read_json(folder / "meta.json")["fx_sign_phrase"]
    expected_events = len(read_json(folder / "events.json")["events"])
    with isolated_html(html) as url, sync_playwright() as pw:
        for width, height in VIEWPORTS:
            with offline_page(pw.chromium, url + "#headline", viewport=(width, height)) as (
                page,
                requests,
                errors,
            ):
                page.locator('.route-nav a[data-view="overview"]').click()
                page.evaluate("document.fonts.ready")
                for name, full_page in (("overview", False), ("overview_full", True)):
                    overview = figures / f"{width}_{name}.png"
                    page.screenshot(path=overview, full_page=full_page)
                    files.append(overview)
                if page.evaluate("document.documentElement.scrollWidth") > width:
                    issues.append(f"Overview overflow at {width}px")
                page.locator('.route-nav a[data-view="replay"]').click()
                page.locator('input[name="replay-choice"][value="keep"]').check()
                page.locator("#replay-reveal").click()
                page.evaluate("window.__crn.prepare(true)")
                replay = figures / f"{width}_replay_full.png"
                page.screenshot(path=replay, full_page=True)
                files.append(replay)
                if page.evaluate("document.documentElement.scrollWidth") > width:
                    issues.append(f"Replay overflow at {width}px")
                page.locator("#replay-reset").click()
                page.locator('.route-nav a[data-view="analysis"]').click()
                page.evaluate("window.__crn.prepare(true)")
                page.evaluate("document.fonts.ready")
                if page.locator("[data-event-pin]").count() != expected_events:
                    issues.append(f"Event pin count differs from the source at {width}px")
                if page.evaluate("document.documentElement.scrollWidth") > width:
                    issues.append(f"Horizontal page overflow at {width}px")
                full = figures / f"{width}_full.png"
                page.screenshot(path=full, full_page=True)
                files.append(full)
                for section in SECTIONS:
                    if section == "dictionary":
                        owner = "audit"
                        if width > 950:
                            page.locator(f'.rail__link[data-target="{owner}"]').click()
                        else:
                            page.locator(".rail__picker select").select_option(owner)
                        page.locator(f'#{owner} a[href="#{section}"]:visible').first.click()
                    elif width > 950:
                        page.locator(f'.rail__link[data-target="{section}"]').click()
                    else:
                        page.locator(".rail__picker select").select_option(section)
                    if not page.locator(f"section#{section}").is_visible():
                        issues.append(f"Missing {section} at {width}px")
                    if page.evaluate("document.documentElement.scrollWidth") > width:
                        issues.append(f"Horizontal overflow in {section} at {width}px")
                    page.evaluate("window.__crn.prepare(true)")
                    screenshot = figures / f"{width}_{section}.png"
                    section_node = page.locator(f"section#{section}")
                    section_node.evaluate(
                        """(node, phrase) => {
                          const note = document.createElement('p');
                          note.className = 'source standalone-fx';
                          note.textContent = phrase;
                          node.append(note);
                        }""",
                        fx_phrase,
                    )
                    section_node.screenshot(
                        path=screenshot, style=".topbar { visibility: hidden !important; }"
                    )
                    section_node.locator(".standalone-fx").evaluate("node => node.remove()")
                    files.append(screenshot)
                if width == 1440:
                    page.evaluate(
                        "filters => window.__crn.setFilters(filters)", explore_filters(folder)
                    )
                    page.locator("#preset").focus()
                    focused_filters = set()
                    expected = {"preset", "start", "end", "frequency", "crude", "index", "reset"}
                    page.keyboard.press("Shift+Tab")
                    for _ in range(60):
                        page.keyboard.press("Tab")
                        target = page.evaluate("""() => {
                          const node = document.activeElement;
                          return node.closest('[role="radiogroup"]')?.id ?? node.id;
                        }""")
                        if target not in expected or target in focused_filters:
                            continue
                        focused_filters.add(target)
                        focus = figures / f"1440_keyboard_{target}.png"
                        page.screenshot(path=focus)
                        files.append(focus)
                        if focused_filters == expected:
                            break
                    if focused_filters != expected:
                        issues.append("Could not capture all filter focus states")
                    page.locator("#reset").click()
                    page.locator('.rail__link[data-target="headline"]').click()
                    # Lay the charts out at the printable width of A4 landscape (297 mm less
                    # two 12 mm margins, about 1032 CSS px); charts drawn at the 1440 px
                    # screen width were clipped on the right in print (P12 QA).
                    page.set_viewport_size({"width": 1032, "height": height})
                    page.emulate_media(media="print")
                    page.evaluate("window.__crn.prepare(true)")
                    page.wait_for_timeout(300)
                    page.pdf(
                        path=pdf,
                        format="A4",
                        landscape=True,
                        print_background=True,
                        prefer_css_page_size=True,
                    )
                    files.append(pdf)
                    page.emulate_media(media="screen")
                    page.set_viewport_size({"width": width, "height": height})
                page.evaluate(
                    "filters => window.__crn.setFilters(filters)",
                    explore_filters(folder),
                )
                if width > 950:
                    page.locator('.rail__link[data-target="heatmap"]').click()
                else:
                    page.locator(".rail__picker select").select_option("heatmap")
                page.evaluate("window.__crn.prepare(true)")
                if page.evaluate("document.documentElement.scrollWidth") > width:
                    issues.append(f"Explore overflow at {width}px")
                explore = figures / f"{width}_explore_full.png"
                page.screenshot(path=explore, full_page=True)
                files.append(explore)
                issues.extend([*requests, *errors, *page.locator(".error-box").all_text_contents()])
    printed = PdfReader(pdf).pages
    pages = len(printed)
    for index, page_pdf in enumerate(printed, 1):
        if " ".join(page_pdf.extract_text().split()).count(fx_phrase) != 1:
            issues.append(f"Print page {index} must contain exactly one full FX legend")
    index = [
        {
            "name": file.name,
            "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
            "size": file.stat().st_size,
        }
        for file in files
        if file.is_file() and file.stat().st_size
    ]
    write_json(figures / "index.json", {"files": index, "pdf_pages": pages})
    ok = len(index) == len(files) and pages >= 4 and not issues
    return report(
        out,
        "screens",
        {"ok": ok, "files": index, "pages": pages, "issues": issues},
        f"{len(index)} files; {pages} PDF pages",
    )


if __name__ == "__main__":
    args = arguments(__doc__ or "Dashboard screenshots", figures=True).parse_args()
    raise SystemExit(check(args.html, args.out, args.figures, args.fixture))
