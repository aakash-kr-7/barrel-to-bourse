"""Compile the committee presentation from its approved specification [D-123]."""

from __future__ import annotations

import base64
import html
import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.util import Inches, Pt
from pypdf import PdfReader

from crn import paths
from crn.facts import FactStore
from crn.report.render import doc_context
from crn.templating import make_env
from crn.verify import numcheck

WIDTH, HEIGHT = 40 / 3, 7.5
FONT = "Segoe UI"
SIGN = (
    "Descriptive associations. USD/INR is INR per 1 USD; a positive return means the rupee weakens."
)


@dataclass
class Slide:
    key: str
    title: str
    body: list[str]
    notes: str = ""
    figures: list[str] = field(default_factory=list)
    seconds: int = 0


@dataclass
class Box:
    x: float
    y: float
    w: float
    h: float
    text: str = ""
    size: int = 18
    ink: str = "ink"
    bold: bool = False
    image: Path | None = None


def plain(text: str) -> str:
    return " ".join(text.replace("**", "").replace(chr(96), "").split())


def blocks(source: str) -> dict[str, tuple[str, str]]:
    sections = re.split(r"^#{2,3} ((?:[AB]?\d+)\.?)[.]? ([^\n]+)\n", source, flags=re.M)
    return {
        key.rstrip("."): (title.strip(), text.split("\n## ", 1)[0].strip())
        for key, title, text in zip(sections[1::3], sections[2::3], sections[3::3], strict=True)
    }


def read_slides(store: FactStore, *, check: bool) -> list[Slide]:
    """Read the ordered slide fields, notes and Q&A backup rows."""
    env = make_env(store, check_mode=check, template_dirs=[paths.SLIDES_DIR, paths.DOCS_DIR])
    spec = env.get_template("SLIDE_SPEC.md").render()
    notes = blocks(env.get_template("speaker_notes.md").render())
    questions = blocks(env.get_template("qa_bank.md").render())
    result = []
    for key, (_, section) in blocks(spec).items():
        fields = re.split(
            r"^- \*\*(Title|Body|Figure|Speaker notes|Seconds):\*\*", section, flags=re.M
        )
        data = dict(zip(fields[1::2], fields[2::2], strict=True))
        body = [
            plain(item) for item in re.split(r"^  - ", data["Body"], flags=re.M) if item.strip()
        ]
        figure_field = data["Figure"].split("\n\n", 1)[0].split("; optional", 1)[0]
        figure_field = figure_field.split("; backup", 1)[0]
        figures = (
            []
            if figure_field.lstrip().startswith("none")
            else re.findall(r"\x60(build/[^\x60]+\.png)\x60", figure_field)
        )
        speaker = notes[key][1] if key in notes else ""
        if key == "6":
            body = ["Live demo", "index.html"]
            speaker += "\n\nFallback files:\n" + "\n".join(
                re.findall(r"\x60(build/[^\x60]+\.png)\x60", figure_field)
            )
        result.append(
            Slide(
                key,
                plain(data["Title"]),
                body,
                speaker,
                figures,
                int(data["Seconds"].strip()) if "Seconds" in data else 0,
            )
        )
    for key, title, qids, figure in re.findall(
        r"^\| (B\d+) \| ([^|]+) \| ([\d, ]+) \| ([^|]+) \|$", spec, flags=re.M
    ):
        answers, traps = [], []
        for qid in qids.split(","):
            qtext = questions[qid.strip()][1]
            answer, trap = qtext.split("**Trap.**", 1)
            answers.append(plain(answer.partition("**Answer.**")[2]))
            traps.append(plain(trap.split("\n\n", 1)[0]))
        result.append(
            Slide(
                key,
                title.strip(),
                answers,
                "\n\n".join(traps),
                [] if figure.strip() == "none" else [plain(figure)],
            )
        )
    if [s.key for s in result] != [
        *map(str, range(1, 11)),
        "A1",
        "A2",
        *(f"B{i}" for i in range(1, 10)),
    ] or not 570 <= sum(s.seconds for s in result) <= 630:
        raise ValueError("Slide count, order or time disagrees with the slide specification")
    return result


def image_box(path: Path, x: float, y: float, width: float, height: float) -> Box:
    with Image.open(path) as image:
        px, py = image.size
    scale = min(width / px, height / py)
    w, h = px * scale, py * scale
    return Box(x + (width - w) / 2, y + (height - h) / 2, w, h, image=path)


def layout(slide: Slide, index: int, sha: str, as_of: str) -> list[Box]:
    boxes = [Box(0.55, 0.42, 12.22, 1.06, slide.title, 28, bold=True)]
    bodies = slide.body[:]
    if slide.figures:
        body_width, figure_x, figure_width = 5.22, 6.02, 6.75
        if slide.key == "4" and len(slide.figures) == 2:
            slots = [(figure_x, 1.50, 3.9, 4.98), (10.04, 1.50, 2.73, 4.98)]
        else:
            h = 4.92 / len(slide.figures)
            slots = [
                (figure_x, 1.50 + i * h, figure_width, h - 0.20) for i in range(len(slide.figures))
            ]
        for source, (x, y, width, height) in zip(slide.figures, slots, strict=True):
            boxes.append(image_box(paths.ROOT / source, x, y, width, height - 0.17))
            boxes.append(Box(x, y + height - 0.14, width, 0.22, "Source · " + source, 9, "ink-3"))
    else:
        body_width = 11.95
    if slide.key == "9":
        domestic, foreign = bodies.pop().split(" Foreign investor: ", 1)
        boxes.extend(
            [
                Box(0.55, 4.55, 5.75, 1.83, domestic, 18, "accent"),
                Box(6.89, 4.55, 5.75, 1.83, "Foreign investor: " + foreign, 18, "accent"),
            ]
        )
    boxes.append(
        Box(
            0.55,
            1.65 if slide.key != "6" else 2.85,
            body_width,
            {"6": 3.5, "9": 2.75}.get(slide.key, 4.93),
            "\n\n".join(bodies),
            24 if slide.key == "6" else 18,
        )
    )
    boxes.extend(
        [
            Box(0.55, 6.92, 8.25, 0.36, SIGN, 10, "ink-3"),
            Box(
                8.88,
                6.92,
                3.91,
                0.45,
                f"Facts SHA-256 {sha}\nData as of {as_of} · Slide {index:02}",
                10,
                "ink-3",
            ),
        ]
    )
    return boxes


def write_pptx(
    layouts: list[list[Box]], slides: list[Slide], palette: dict[str, str], pptx: Path
) -> None:
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(WIDTH), Inches(HEIGHT)
    blank = deck.slide_layouts[6]
    blank.background.fill.solid()
    blank.background.fill.fore_color.rgb = RGBColor.from_string(palette["surface"])
    for spec, boxes in zip(slides, layouts, strict=True):
        slide = deck.slides.add_slide(blank)
        for box in boxes:
            x, y, w, h = map(Inches, (box.x, box.y, box.w, box.h))
            if box.x < 0 or box.y < 0 or box.x + box.w > WIDTH or box.y + box.h > HEIGHT:
                raise ValueError(f"Slide {spec.key}: shape outside slide bounds")
            if box.image:
                slide.shapes.add_picture(str(box.image), x, y, w, h)
                continue
            frame = slide.shapes.add_textbox(x, y, w, h).text_frame
            frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
            frame.word_wrap = True
            frame.auto_size = MSO_AUTO_SIZE.NONE
            for line_index, line in enumerate(box.text.split("\n")):
                paragraph = frame.paragraphs[0] if line_index == 0 else frame.add_paragraph()
                run = paragraph.add_run()
                run.text = line
                run.font.name = FONT
                run.font.size = Pt(box.size)
                run.font.bold = box.bold
                run.font.color.rgb = RGBColor.from_string(palette[box.ink])
        notes = slide.notes_slide.notes_text_frame
        if notes is None:
            raise ValueError(f"Slide {spec.key}: missing notes placeholder")
        notes.text = spec.notes or spec.title
    deck.save(pptx)


def render_html(layouts: list[list[Box]], palette: dict[str, str]) -> str:
    """Render the same positions for overflow checks and browser fallback."""
    pages = []
    for boxes in layouts:
        inner = []
        for box in boxes:
            placement = f"left:{box.x}in;top:{box.y}in;width:{box.w}in;height:{box.h}in"
            if box.image:
                image = base64.b64encode(box.image.read_bytes()).decode("ascii")
                inner.append(f'<img style="{placement}" src="data:image/png;base64,{image}">')
            else:
                weight = 700 if box.bold else 400
                ink = palette[box.ink]
                style = f"{placement};font-size:{box.size}pt;font-weight:{weight};color:#{ink}"
                inner.append(f'<div class="text" style="{style}">{html.escape(box.text)}</div>')
        pages.append("<section>" + "".join(inner) + "</section>")
    return f"""<!doctype html><meta charset="utf-8"><style>
        @page {{ size: {WIDTH}in {HEIGHT}in; margin: 0; }}
        body {{ margin: 0; font-family: "{FONT}", Arial, sans-serif; }}
        section {{ width: {WIDTH}in; height: {HEIGHT}in; position: relative;
            break-after: page; background: #{palette["surface"]}; }}
        section:last-child {{ break-after: auto; }}
        section > * {{ position: absolute; }}
        .text {{ white-space: pre-wrap; line-height: 1.13; }}
        </style>{"".join(pages)}"""


def export_com(pptx: Path, pdf: Path) -> list[str]:
    """Use native Windows export and measure the PowerPoint text frames."""
    from comtypes.client import CreateObject

    application = CreateObject("PowerPoint.Application", dynamic=True)
    deck = application.Presentations.Open(str(pptx), -1, 0, 0)
    try:
        issues = []
        for slide in deck.Slides:
            for shape in slide.Shapes:
                if shape.HasTextFrame and shape.TextFrame.HasText:
                    height = shape.TextFrame2.TextRange.BoundHeight
                    if height > shape.Height + 0.5 or shape.TextFrame2.AutoSize != 0:
                        issues.append(
                            f"Slide {slide.SlideIndex}: {shape.TextFrame.TextRange.Text[:70]}"
                        )
        deck.SaveAs(str(pdf), 32)
        return issues
    finally:
        deck.Close()
        if application.Presentations.Count == 0:
            application.Quit()


def build() -> dict[str, object]:
    """Build and verify the PPTX, PDF and one thumbnail per slide."""
    out = paths.ensure_dir(paths.SLIDES_DIR / "out")
    thumbs = paths.ensure_dir(out / "thumbs")
    store = FactStore.load()
    ctx = doc_context()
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
    layouts = [layout(slide, i, ctx["facts_sha"], as_of) for i, slide in enumerate(slides, 1)]
    evidence = out / "deck.numbers.txt"
    evidence.write_text(
        "\f".join(
            "\n".join(
                box.text
                for box in layout(slide, i, ctx["facts_sha"], f"⟦F:{date}⟧{as_of}⟦/F⟧")
                if not box.image
            )
            for i, slide in enumerate(checked, 1)
        ),
        encoding="utf-8",
        newline="\n",
    )
    pptx, pdf = out / "deck.pptx", out / "deck.pdf"
    write_pptx(layouts, slides, palette, pptx)
    if pdf.exists():
        pdf.unlink()
    path, export_errors, flags = "", [], []
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as playwright:
        file = Path(temp) / "deck.html"
        file.write_text(render_html(layouts, palette), encoding="utf-8")
        with playwright.chromium.launch() as browser:
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.goto(file.as_uri(), wait_until="load")
            flags.extend(
                page.locator(".text").evaluate_all("""nodes => nodes.flatMap(n =>
                n.scrollWidth > n.clientWidth + 1 || n.scrollHeight > n.clientHeight + 1
                  ? ['Slide ' + ([...document.querySelectorAll('section')]
                      .indexOf(n.parentNode) + 1)
                      + ': ' + n.textContent.slice(0, 70)] : [])""")
            )
            try:
                flags.extend(export_com(pptx, pdf))
                path = "PowerPoint COM"
            except Exception as exc:
                export_errors.append(f"PowerPoint COM: {exc}")
            office = shutil.which("soffice")
            if not path and office:
                process = subprocess.run(
                    [
                        office,
                        "--headless",
                        f"-env:UserInstallation={(Path(temp) / 'lo').as_uri()}",
                        "--convert-to",
                        "pdf",
                        "--outdir",
                        str(out),
                        str(pptx),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=120,
                    check=False,
                )
                if process.returncode == 0 and pdf.is_file():
                    path = "LibreOffice headless"
                else:
                    export_errors.append(f"LibreOffice: {process.stderr}")
            if not path:
                page.pdf(path=str(pdf), prefer_css_page_size=True, print_background=True)
                path = "Playwright"
            poppler = shutil.which("pdftoppm")
            if poppler:
                subprocess.run(
                    [poppler, "-scale-to", "480", "-png", str(pdf), str(thumbs / "slide")],
                    check=True,
                    timeout=120,
                )
            else:
                for index, section in enumerate(page.locator("section").all(), 1):
                    section.screenshot(path=thumbs / f"slide-{index:02}.png")
    result = numcheck.scan_path(pdf, store=store, evidence=evidence)
    pages = len(PdfReader(pdf).pages)
    report = {
        "export": path,
        "export_fallbacks": export_errors,
        "powerpoint_font": FONT,
        "slides": len(slides),
        "main_seconds": sum(slide.seconds for slide in slides),
        "pdf_pages": pages,
        "thumbnails": len(list(thumbs.glob("slide-*.png"))),
        "overflow": flags,
        "number_violations": [str(v) for v in result.violations],
        "number_errors": result.sentinel_errors,
    }
    (out / "checks.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
