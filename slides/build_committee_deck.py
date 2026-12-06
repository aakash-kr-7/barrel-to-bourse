"""Compile the Brent increment committee deck from COMMITTEE_SPEC.md and its notes.

Reuses the committee deck primitives in ``build_deck.py`` (boxes, interval marks, PPTX
writer, HTML overflow check, PowerPoint export) and the same number check: every slide
string is rendered twice from the facts, once plain and once with fact sentinels, and the
exported PDF must carry exactly the numbers of the checked text. Main slides keep text at
sixteen points or more; only the footer is smaller.
"""

from __future__ import annotations

import json
import re
import runpy
import tempfile
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

from crn import paths
from crn.facts import FactStore
from crn.report.committee_facts import with_committee_facts
from crn.templating import make_env, wrap
from crn.verify import numcheck

BASE = runpy.run_path(str(Path(__file__).with_name("build_deck.py")))
Box, Slide, panel, interval = BASE["Box"], BASE["Slide"], BASE["panel"], BASE["interval"]
plain, blocks = BASE["plain"], BASE["blocks"]
SIGN = BASE["SIGN"]
OUT = paths.SLIDES_DIR / "out" / "committee"
MAIN = [str(i) for i in range(1, 9)]
APPENDIX = ["A1", "A2", "A3", "A4"]
MAIN_SECONDS = 580
MIN_MAIN_PT = 16
CORE = "EIA Brent spot · RBI and FBIL · NSE Indices"
SOURCES = {key: CORE for key in MAIN + APPENDIX}
SOURCES.update(
    {
        "4": CORE + " · ALFRED vintage dates",
        "5": CORE + " · frozen decision tests",
        "6": "PIB · US Senate inaugural record · NSE archive · event verification log",
        "A4": "Analysis contract · AI usage note",
    }
)
RD = "brent.rd.h5.{}.{}"
GATE = "protocol.gate_min_rd.holdout.n500.primary"


def read_slides(store: FactStore, *, check: bool) -> list[Any]:
    """Ordered slides with question, title, body, notes and seconds."""
    env = make_env(store, check_mode=check, template_dirs=[paths.SLIDES_DIR, paths.DOCS_DIR])
    spec = env.get_template("COMMITTEE_SPEC.md").render()
    notes = blocks(env.get_template("committee_notes.md").render())
    result = []
    elapsed = 0
    for key, (_, section) in blocks(spec).items():
        fields = re.split(r"^- \*\*(Question|Title|Body|Seconds):\*\*", section, flags=re.M)
        data = dict(zip(fields[1::2], fields[2::2], strict=True))
        body = [plain(i) for i in re.split(r"^  - ", data["Body"], flags=re.M) if i.strip()]
        seconds = int(data["Seconds"].strip()) if "Seconds" in data else 0
        speaker = ""
        if key in notes:
            cue = re.search(r"\((\d+:\d{2})–(\d+:\d{2})\)$", notes[key][0])
            want = tuple(f"{v // 60}:{v % 60:02}" for v in (elapsed, elapsed + seconds))
            if not cue or cue.groups() != want:
                raise ValueError(f"Slide {key}: presenter clock must read {want}")
            speaker = f"Advance at {want[1]} · {want[0]}–{want[1]}\n\n{notes[key][1]}"
        elapsed += seconds
        slide = Slide(key, plain(data["Title"]), body, speaker, [], seconds)
        slide.question = plain(data["Question"])  # type: ignore[attr-defined]
        result.append(slide)
    if [s.key for s in result] != MAIN + APPENDIX or elapsed != MAIN_SECONDS:
        raise ValueError("Slide order or time disagrees with COMMITTEE_SPEC.md")
    return result


def layout(
    slide: Any, index: int, as_of: str, store: FactStore, *, check: bool = False
) -> list[Any]:
    env = make_env(store, check_mode=check)
    ci = env.globals["ci"]
    key, b = slide.key, slide.body

    def value(fact: str) -> str:
        display = numcheck.reading_display(store.display(fact))
        return wrap(fact, display) if check else display

    boxes = [
        Box(0.55, 0.24, 10.6, 0.36, slide.question.upper(), 16, "accent", True),
        Box(0.55, 0.64, 12.22, 1.05, slide.title, 28, bold=True),
    ]
    add = boxes.extend

    def card(x: float, y: float, w: float, h: float, fill: str = "page") -> None:
        add([panel(x, y, w, h, fill), panel(x, y, w, 0.05, "accent")])

    def gate_mark(fid: str, x: float, y: float, w: float, limits: tuple[float, float]) -> Any:
        lo, hi = limits
        at = x + w * (float(store.get(GATE)) - lo) / (hi - lo)
        return panel(at - 0.008, y - 0.22, 0.016, 0.44, "accent")

    if key == "1":
        rd = RD.format("n500", "dual_vs_fx_only")
        card(0.55, 1.90, 6.05, 2.62, "accent-wash")
        add(
            [
                Box(0.80, 2.10, 5.6, 0.36, "Committee decision", 18, "accent", True),
                Box(0.80, 2.55, 5.6, 1.70, b[0], 22, bold=True),
            ]
        )
        card(6.85, 1.90, 5.92, 2.62)
        add([Box(0.55, 1.34, 12.22, 0.42, b[6], 18, "ink-2")])
        add(
            [
                Box(7.10, 1.98, 5.5, 0.92, value(rd), 50, "accent", True),
                Box(7.10, 2.92, 5.5, 0.84, b[2], 16),
                Box(7.10, 3.84, 5.5, 0.58, b[3], 16, "ink-2"),
            ]
        )
        for i, row in enumerate(b[4:6]):
            label, detail = row.split("|", 1)
            x = 0.55 + i * 6.30
            card(x, 4.74, 5.92, 1.86)
            add(
                [
                    Box(x + 0.25, 4.92, 5.4, 0.36, label, 18, "accent", True),
                    Box(x + 0.25, 5.34, 5.4, 1.10, detail, 21, bold=True),
                ]
            )
    elif key == "2":
        card(0.55, 1.90, 7.65, 4.62)
        add([Box(0.80, 2.08, 7.2, 0.75, b[0], 17, "ink-2")])
        for i, (label, fid, colour) in enumerate(
            (
                ("Rupee weakness", "q5.beta.daily.n500_tri.usdinr_two_factor", "s-usdinr"),
                ("Brent in dollars", "q5.beta.daily.n500_tri.brent_usd_two_factor", "s-brent-usd"),
            )
        ):
            y = 3.05 + i * 1.62
            add(
                [
                    Box(0.80, y, 3.0, 0.40, label, 20, bold=True),
                    Box(0.80, y + 0.45, 3.0, 0.40, value(fid) + "%", 24, bold=True),
                    *interval(store, fid, 3.95, y + 0.45, 3.95, (-1.6, 0.2), colour),
                    Box(3.95, y + 0.72, 3.95, 0.36, ci(fid, "95% CI"), 16, "ink-2"),
                ]
            )
        add([Box(3.95, 6.12, 3.95, 0.30, "zero line marks no association", 16, "ink-3")])
        for i, row in enumerate(b[1:4]):
            number, detail = row.split("|", 1)
            y = 1.90 + i * 1.58
            card(8.45, y, 4.32, 1.42, "accent-wash")
            add(
                [
                    Box(8.68, y + 0.14, 3.9, 0.62, number, 32, "accent", True),
                    Box(8.68, y + 0.78, 3.9, 0.60, detail, 16),
                ]
            )
    elif key == "3":
        add([panel(0.55, 1.88, 5.85, 4.10, "page"), panel(6.62, 1.88, 6.15, 4.10, "page")])
        add([Box(0.75, 1.98, 5.5, 0.62, b[0], 16, "ink-2")])
        for i, (cell, label) in enumerate(
            (
                ("neither", "Neither jumped"),
                ("oil_only", "Brent only"),
                ("fx_only", "Rupee only"),
                ("dual", "Both jumped"),
            )
        ):
            y = 2.62 + i * 0.76
            add(
                [
                    Box(0.75, y, 2.0, 0.34, label, 18, bold=True),
                    Box(
                        0.75,
                        y + 0.36,
                        2.0,
                        0.32,
                        value(f"brent.days.h5.cell.{cell}") + " days",
                        16,
                        "ink-2",
                    ),
                ]
            )
            for j, (idx, colour) in enumerate((("n50", "s-n50"), ("n500", "s-n500"))):
                fid = f"brent.loss_rate.h5.{idx}.{cell}"
                w = 2.4 * float(store.get(fid)) / 0.25
                yy = y + 0.04 + j * 0.34
                add(
                    [
                        panel(2.80, yy, w, 0.26, colour),
                        Box(2.88 + w, yy - 0.04, 0.95, 0.32, value(fid), 16, bold=True),
                    ]
                )
        add(
            [
                panel(0.75, 5.72, 0.20, 0.20, "s-n50"),
                Box(1.02, 5.65, 1.3, 0.30, "Nifty 50", 16),
                panel(2.35, 5.72, 0.20, 0.20, "s-n500"),
                Box(2.62, 5.65, 1.4, 0.30, "Nifty 500", 16),
            ]
        )
        add([Box(6.82, 1.98, 5.8, 0.34, b[1], 16, "ink-2")])
        limits = (-22.0, 36.0)
        for g, (head, suffix) in enumerate(
            ((b[2], "dual_vs_fx_only"), (b[3], "oil_only_vs_neither_vol"))
        ):
            y0 = 2.30 + g * 1.75
            add([Box(6.82, y0, 5.8, 0.34, head, 16, "accent", True)])
            for j, (idx, colour, name) in enumerate(
                (("n50", "s-n50", "Nifty 50"), ("n500", "s-n500", "Nifty 500"))
            ):
                fid = RD.format(idx, suffix)
                y = y0 + 0.36 + j * 0.66
                add(
                    [
                        Box(6.82, y, 5.8, 0.28, f"{name} {value(fid)} ({ci(fid, '')})", 16),
                        *interval(store, fid, 7.05, y + 0.50, 5.45, limits, colour),
                        gate_mark(fid, 7.05, y + 0.50, 5.45, limits),
                    ]
                )
        zero = 7.05 + 5.45 * (0 - limits[0]) / (limits[1] - limits[0])
        gate = 7.05 + 5.45 * (float(store.get(GATE)) - limits[0]) / (limits[1] - limits[0])
        add(
            [
                Box(zero - 1.85, 5.65, 1.80, 0.30, "No added risk", 16, "ink-2"),
                Box(gate + 0.06, 5.65, 2.4, 0.30, "Useful " + value(GATE), 16, "accent", True),
                Box(0.65, 6.10, 12.0, 0.62, b[4], 16),
            ]
        )
    elif key == "4":
        add([panel(0.75, 2.02, 11.82, 0.03, "rule")])
        colours = ("page", "accent-wash", "page", "page")
        for i, row in enumerate(b[:4]):
            label, detail = row.split("|", 1)
            # Give the signed estimate its own line in the narrow timing card.
            detail = detail.replace("Nifty 500 estimate: ", "Nifty 500 estimate:\n")
            x = 0.55 + i * 3.08
            add([Box(x + 0.10, 1.90, 0.26, 0.26, fill="accent", oval=True)])
            card(x, 2.30, 2.92, 3.35, colours[i])
            add(
                [
                    Box(x + 0.18, 2.45, 2.6, 0.70, label, 18, "accent", True),
                    Box(x + 0.18, 3.18, 2.6, 2.40, detail, 16),
                ]
            )
        add([Box(0.65, 5.85, 12.0, 0.70, b[4], 18, "ink-2")])
    elif key == "5":
        specs = (
            ("shock_rd.n500.primary", (-21, 19), "", True),
            ("hedge_cvar_c_minus_s.n500_tri.base", (-0.15, 1.2), " pp", False),
            ("downside_bss_vs_vol_pct.n500.holdout", (-0.34, 0.26), "", False),
        )
        for i, (row, (fid, limits, units, gated)) in enumerate(zip(b[:3], specs, strict=True)):
            label, detail, threshold = row.split("|", 2)
            fact = "decision.holdout." + fid
            x = 0.55 + i * 4.15
            card(x, 1.88, 3.91, 4.25)
            marks = interval(store, fact, x + 0.25, 4.48, 3.41, limits, "accent")
            if gated:
                marks.append(gate_mark(fact, x + 0.25, 4.48, 3.41, limits))
            add(
                [
                    Box(x + 0.21, 2.05, 3.5, 0.40, label, 19, "accent", True),
                    Box(x + 0.21, 2.50, 3.5, 0.62, detail, 16),
                    Box(x + 0.21, 3.12, 3.5, 0.58, value(fact), 30, bold=True),
                    Box(x + 0.21, 3.70, 3.5, 0.33, f"{ci(fact, '95% CI')}{units}", 16, "ink-2"),
                    *marks,
                    Box(x + 0.21, 4.85, 3.5, 0.62, threshold, 16, bold=True),
                    Box(x + 0.21, 5.55, 3.5, 0.33, "Result: gate not met", 16, "bad", True),
                ]
            )
        add([Box(0.65, 6.22, 12.0, 0.50, b[3], 16)])
    elif key == "6":
        head, detail = b[0].split("|", 1)
        card(0.55, 1.88, 12.22, 1.25, "accent-wash")
        add(
            [
                Box(0.80, 2.02, 11.8, 0.48, head, 24, "accent", True),
                Box(0.80, 2.52, 11.8, 0.55, detail, 16),
            ]
        )
        inks = ("good", "bad", "accent")
        for i, row in enumerate(b[1:4]):
            label, text = row.split("|", 1)
            x = 0.55 + i * 4.15
            add([panel(x, 3.35, 3.91, 3.25, "page"), panel(x, 3.35, 3.91, 0.07, inks[i])])
            add(
                [
                    Box(x + 0.21, 3.55, 3.5, 0.38, label, 19, inks[i], True),
                    Box(x + 0.21, 4.02, 3.5, 2.50, text, 16),
                ]
            )
    elif key == "7":
        for i, name in enumerate(("overview", "heatmap")):
            x = 0.55 + i * 6.20
            card(x, 1.82, 6.02, 3.38)
            image = paths.SLIDES_DIR / "assets" / f"dashboard_{name}.png"
            add([BASE["image_box"](image, x + 0.12, 1.99, 5.78, 3.10)])
        for i, row in enumerate(b[:4]):
            label, detail = row.split("|", 1)
            x = 0.55 + i * 3.08
            card(x, 5.36, 2.92, 1.32, "accent-wash")
            add(
                [
                    Box(x + 0.14, 5.45, 2.66, 0.34, f"{i + 1}. {label}", 17, "accent", True),
                    Box(x + 0.14, 5.82, 2.66, 0.82, detail, 16),
                ]
            )
    elif key == "8":
        for i, row in enumerate(b[:2]):
            rule, origin = row.split("|", 1)
            rule = rule.replace(" over ", "\nover ").replace(" on any ", "\non any ")
            x = 0.55 + i * 6.20
            card(x, 1.90, 6.02, 1.85, "accent-wash")
            add(
                [
                    Box(x + 0.25, 2.08, 5.5, 1.10, rule, 22, bold=True),
                    Box(x + 0.25, 3.24, 5.5, 0.36, origin, 16, "ink-2"),
                ]
            )
        add(
            [
                Box(0.65, 4.00, 12.0, 0.75, b[2], 20),
                panel(0.55, 4.92, 12.22, 1.62, "page"),
                Box(0.80, 5.07, 11.8, 0.36, "Brent", 18, "accent", True),
                Box(0.80, 5.47, 11.8, 1.00, b[3], 19),
            ]
        )
    elif key in {"A1", "A2", "A4"}:
        rows = b
        step = 4.60 / len(rows)
        for i, row in enumerate(rows):
            label, detail = row.split("|", 1)
            y = 1.88 + i * step
            add(
                [
                    panel(0.55, y + step - 0.08, 12.22, 0.012, "hairline"),
                    Box(0.65, y + 0.05, 3.0, step - 0.15, label, 18, "accent", True),
                    Box(3.80, y + 0.05, 8.9, step - 0.15, detail, 16),
                ]
            )
    elif key == "A3":
        suffixes = (
            "dual_vs_fx_only",
            "dual_vs_fx_only_vol",
            "dual_vs_fx_only_ex_crises",
            "dual_vs_fx_only_weekly",
            "dual_vs_fx_only_dev",
        )
        limits = (-30.0, 48.0)
        zero = 3.55 + 5.2 * (0 - limits[0]) / (limits[1] - limits[0])
        gate = 3.55 + 5.2 * (float(store.get(GATE)) - limits[0]) / (limits[1] - limits[0])
        add(
            [
                Box(zero - 1.85, 1.45, 1.80, 0.30, "No added risk", 16, "ink-2"),
                Box(gate + 0.06, 1.45, 2.4, 0.30, "Useful " + value(GATE), 16, "accent", True),
            ]
        )
        for i, (row, suffix) in enumerate(zip(b[:5], suffixes, strict=True)):
            label, n = row.split("|", 1)
            y = 1.90 + i * 0.84
            marks = []
            for j, (idx, colour) in enumerate((("n50", "s-n50"), ("n500", "s-n500"))):
                fid = RD.format(idx, suffix)
                marks += interval(store, fid, 3.55, y + 0.22 + j * 0.36, 5.2, limits, colour)
                marks.append(gate_mark(fid, 3.55, y + 0.22 + j * 0.36, 5.2, limits))
            add(
                [
                    Box(0.65, y, 2.8, 0.34, label, 17, bold=True),
                    Box(0.65, y + 0.36, 2.8, 0.32, n, 16, "ink-2"),
                    *marks,
                    Box(
                        9.05, y + 0.02, 3.7, 0.33, "Nifty 50 " + value(RD.format("n50", suffix)), 16
                    ),
                    Box(
                        9.05,
                        y + 0.38,
                        3.7,
                        0.33,
                        "Nifty 500 " + value(RD.format("n500", suffix)),
                        16,
                        bold=True,
                    ),
                ]
            )
        add([Box(0.65, 6.15, 12.0, 0.55, b[5], 16)])
    if key.startswith("A"):
        add(
            [
                panel(11.30, 0.24, 1.47, 0.32, "accent-wash"),
                Box(11.40, 0.28, 1.30, 0.26, "APPENDIX", 12, "accent", True),
            ]
        )
    add(
        [
            panel(0.55, 6.80, 12.22, 0.013, "hairline"),
            Box(0.55, 6.91, 8.35, 0.45, f"{SIGN}\n{SOURCES[key]}", 10, "ink-3"),
            Box(9.13, 6.91, 3.64, 0.45, f"Data as of {as_of} · Slide {index:02}", 10, "ink-3"),
        ]
    )
    return boxes


def legibility(layouts: list[list[Any]], slides: list[Any]) -> list[str]:
    """Main-slide text below MIN_MAIN_PT, other than the footer and source line."""
    issues = []
    for slide, boxes in zip(slides, layouts, strict=True):
        if slide.key.startswith("A"):
            continue
        for box in boxes:
            if box.text and box.y < 6.85 and box.size < MIN_MAIN_PT and box.text != "APPENDIX":
                issues.append(f"Slide {slide.key}: {box.size} pt: {box.text[:50]}")
    return issues


def build() -> dict[str, object]:
    out = paths.ensure_dir(OUT)
    thumbs = paths.ensure_dir(out / "thumbs")
    for old in thumbs.glob("slide-*.png"):
        old.unlink()
    store = with_committee_facts(FactStore.load())
    date = "data.analytical_cutoff.daily.core"
    palette = dict(
        re.findall(
            r"--([a-z0-9-]+): #([a-fA-F0-9]{6});",
            (paths.DASHBOARD_DIR / "src/styles/tokens.css").read_text(encoding="utf-8"),
        )
    )
    slides = read_slides(store, check=False)
    checked = read_slides(store, check=True)
    as_of = store.display(date)
    layouts = [layout(s, i, as_of, store) for i, s in enumerate(slides, 1)]
    evidence = out / "deck.numbers.txt"
    evidence.write_text(
        "\f".join(
            "\n".join(
                box.text for box in layout(s, i, wrap(date, as_of), store, check=True) if box.text
            )
            for i, s in enumerate(checked, 1)
        ),
        encoding="utf-8",
        newline="\n",
    )
    BASE["SOURCES"].clear()
    BASE["SOURCES"].update(SOURCES)  # write_pptx reads the shared mapping for notes
    pptx, pdf = out / "deck.pptx", out / "deck.pdf"
    BASE["write_pptx"](layouts, slides, palette, pptx)
    if pdf.exists():
        pdf.unlink()
    flags: list[str] = []
    export = ""
    errors: list[str] = []
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as playwright:
        html_file = Path(temp) / "deck.html"
        html_file.write_text(BASE["render_html"](layouts, palette), encoding="utf-8")
        with playwright.chromium.launch() as browser:
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.goto(html_file.as_uri(), wait_until="load")
            flags.extend(
                page.locator(".text").evaluate_all("""nodes => nodes.flatMap(n =>
                n.scrollWidth > n.clientWidth + 1 || n.scrollHeight > n.clientHeight + 1
                  ? ['Slide ' + ([...document.querySelectorAll('section')]
                      .indexOf(n.parentNode) + 1)
                      + ': ' + n.textContent.slice(0, 70)] : [])""")
            )
            try:
                flags.extend(BASE["export_com"](pptx, pdf))
                export = "PowerPoint COM"
            except Exception as exc:  # no PowerPoint: browser print of the same layout
                errors.append(f"PowerPoint COM: {exc}")
                page.pdf(path=str(pdf), prefer_css_page_size=True, print_background=True)
                export = "Playwright"
    import pypdfium2

    document = pypdfium2.PdfDocument(str(pdf))
    for i, pg in enumerate(document, 1):
        pg.render(scale=480 / pg.get_width()).to_pil().save(thumbs / f"slide-{i:02}.png")
    document.close()
    result = numcheck.scan_path(pdf, store=store, evidence=evidence)
    report = {
        "export": export,
        "export_fallbacks": errors,
        "slides": len(slides),
        "main_slides": len(MAIN),
        "main_seconds": sum(s.seconds for s in slides),
        "pdf_pages": len(PdfReader(pdf).pages),
        "thumbnails": len(list(thumbs.glob("slide-*.png"))),
        "overflow": flags,
        "legibility_under_16pt": legibility(layouts, slides),
        "number_violations": [str(v) for v in result.violations],
        "number_errors": result.sentinel_errors,
        "facts_seen": result.facts_seen,
    }
    (out / "checks.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
