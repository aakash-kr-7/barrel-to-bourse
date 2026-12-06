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
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.util import Inches, Pt
from pypdf import PdfReader

from crn import paths
from crn.facts import FactStore
from crn.report.committee_facts import with_committee_facts
from crn.report.render import doc_context
from crn.templating import make_env, wrap
from crn.verify import numcheck

WIDTH, HEIGHT = 40 / 3, 7.5
FONT = "Segoe UI"
SIGN = (
    "Descriptive associations. USD/INR is INR per 1 USD; a positive return means the rupee weakens."
)
BETA = "q5.beta.daily.n500_tri."
CRUDE_CORR = "brent_usd__n500_tri"
CORE_SOURCES = "EIA · RBI and FBIL · NSE Indices"
SOURCES = {
    "4": CORE_SOURCES + " · Cboe",
    "6": "Dashboard · signed-off facts and study documentation",
    "8": "Primary event publishers · event verification log · AI usage note",
    "9": CORE_SOURCES + " · SEBI",
    "A1": CORE_SOURCES + " · Federal Reserve Board · Cboe",
    "A2": "Frozen methodology · registered facts",
    "B1": CORE_SOURCES + " · Cboe",
    "B6": "SEBI",
    "B7": "RBI",
    "B8": "Primary event publishers · AI usage note",
}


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
    fill: str | None = None
    oval: bool = False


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
        if speaker:
            cue = re.search(r"\((\d+:\d{2})–(\d+:\d{2})\)$", notes[key][0])
            start = sum(slide.seconds for slide in result)
            end = start + int(data["Seconds"].strip())
            want = tuple(f"{value // 60}:{value % 60:02}" for value in (start, end))
            if not cue or cue.groups() != want:
                raise ValueError(f"Slide {key}: presenter clock must read {want}")
            speaker = f"Advance at {want[1]} · {want[0]}–{want[1]}\n\n{speaker}"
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
    ] or sum(s.seconds for s in result) != 570:
        raise ValueError("Slide count, order or time disagrees with the slide specification")
    return result


def image_box(path: Path, x: float, y: float, width: float, height: float) -> Box:
    with Image.open(path) as image:
        px, py = image.size
    scale = min(width / px, height / py)
    w, h = px * scale, py * scale
    return Box(x + (width - w) / 2, y + (height - h) / 2, w, h, image=path)


def panel(x: float, y: float, w: float, h: float, color: str = "page") -> Box:
    return Box(x, y, w, h, fill=color)


def interval(
    store: FactStore,
    key: str,
    x: float,
    y: float,
    w: float,
    limits: tuple[float, float],
    color: str,
    *,
    reference: float = 0,
) -> list[Box]:
    fact = store.fact(key)
    assert fact.ci_low is not None and fact.ci_high is not None
    start, end = limits

    def at(value: float) -> float:
        if not start <= value <= end:
            raise ValueError(f"{key}: {value} outside chart range {limits}")
        return x + w * (value - start) / (end - start)

    left, point, right = map(at, (fact.ci_low, float(fact.value), fact.ci_high))
    marker = at(reference)
    return [
        panel(x, y - 0.01, w, 0.02, "rule"),
        panel(marker - 0.009, y - 0.22, 0.018, 0.44, "ink-3"),
        panel(left, y - 0.018, right - left, 0.036, color),
        panel(left - 0.009, y - 0.07, 0.018, 0.14, color),
        panel(right - 0.009, y - 0.07, 0.018, 0.14, color),
        Box(point - 0.072, y - 0.072, 0.144, 0.144, fill=color, oval=True),
    ]


def layout(
    slide: Slide, index: int, sha: str, as_of: str, store: FactStore, *, check: bool = False
) -> list[Box]:
    env = make_env(store, check_mode=check)
    ci, count = (env.globals[name] for name in ("ci", "nobs"))
    boxes = [Box(0.55, 0.48, 12.22, 0.89, slide.title, 32, bold=True)]
    bodies = slide.body
    key = slide.key

    def value(fact: str) -> str:
        display = numcheck.reading_display(store.display(fact))
        return wrap(fact, display) if check else display

    def add_result_rows(
        rows: list[tuple[str, str, str]],
        limits: tuple[float, float],
        *,
        first: float = 2.20,
        step: float = 0.92,
        samples: bool = False,
    ) -> None:
        for i, (label, fact, color) in enumerate(rows):
            y = first + i * step
            boxes.extend(
                [
                    Box(0.83, y + 0.11, 3.22, 0.43, label, 19, bold=True),
                    *interval(store, fact, 4.14, y + 0.37, 4.0, limits, color),
                    Box(8.52, y + 0.02, 1.25, 0.47, value(fact), 24, bold=True),
                    Box(
                        9.79,
                        y + 0.11,
                        2.65,
                        0.56,
                        ci(fact, "likely range") + (f"\nn = {count(fact)}" if samples else ""),
                        13,
                        "ink-2",
                    ),
                ]
            )

    if key == "1":
        boxes.extend(
            [
                Box(0.65, 1.52, 12.0, 0.57, bodies[0], 23),
                Box(0.65, 2.35, 6.4, 0.46, bodies[1], 20, bold=True),
                panel(7.35, 2.35, 5.30, 3.68, "accent-wash"),
                Box(7.65, 2.62, 4.70, 0.43, "Committee decision", 20, "accent", True),
                Box(7.65, 3.18, 4.70, 2.50, bodies[2], 25, bold=True),
            ]
        )
        for x, variant, period in (
            (0.65, "current", "2026 through 27 November"),
            (4.00, "earlier", "2024–2025"),
        ):
            fact = f"committee.corr.daily.fx_n500.{variant}"
            boxes.extend(
                [
                    Box(x, 2.88, 3.25, 1.05, value(fact), 51, "accent", True),
                    Box(x, 3.95, 3.25, 0.59, period, 17, bold=True),
                    Box(x, 4.52, 3.25, 0.46, f"{count(fact)} sessions", 18, "ink-2"),
                ]
            )
        boxes.append(Box(0.65, 5.40, 6.30, 0.90, bodies[3], 19))
    elif key in {"2", "6"}:
        gap = 0.22
        width = (12.22 - 2 * gap) / 3
        height = 1.64 if key == "2" else 4.20
        for i, row in enumerate(bodies[:3]):
            label, detail = row.split("|", 1)
            x = 0.55 + i * (width + gap)
            boxes.extend(
                [
                    panel(x, 1.65, width, height, "accent-wash" if key == "6" else "page"),
                    panel(x, 1.65, width, 0.05, "accent"),
                    Box(
                        x + 0.20,
                        1.91,
                        width - 0.40,
                        0.86 if key == "6" else 0.44,
                        label,
                        22,
                        "accent",
                        True,
                    ),
                    Box(
                        x + 0.20,
                        2.79 if key == "6" else 2.42,
                        width - 0.40,
                        height - 1.05,
                        detail,
                        20 if key == "6" else 17,
                    ),
                ]
            )
        if key == "2":
            for i, row in enumerate(bodies[3:]):
                label, detail = row.split("|", 1)
                y = 3.56 + i * 1.40
                boxes.extend(
                    [
                        Box(0.65, y, 11.88, 0.37, label, 19, bold=True),
                        Box(0.65, y + 0.44, 11.88, 0.75, detail, 17),
                    ]
                )
        else:
            boxes.append(
                Box(
                    0.65,
                    6.10,
                    11.88,
                    0.30,
                    "Open the dashboard offline or present these checkpoints from the slide.",
                    14,
                    "ink-2",
                )
            )
    elif key == "3":
        boxes.extend(
            [
                panel(0.55, 1.54, 12.22, 3.74),
                Box(
                    0.83,
                    1.75,
                    10.8,
                    0.42,
                    "Sensitivity per 1% factor move · Percent change in Nifty 500",
                    19,
                    "accent",
                    True,
                ),
                Box(0.83, 4.31, 11.40, 0.38, bodies[0], 15, "ink-2"),
                Box(0.83, 4.72, 11.40, 0.43, bodies[1], 16),
                Box(0.65, 5.59, 12.02, 0.87, bodies[2], 17),
            ]
        )
        add_result_rows(
            [
                ("Rupee weakness", BETA + "usdinr_two_factor", "accent"),
                ("Brent in dollars", BETA + "brent_usd_two_factor", "s-brent-usd"),
            ],
            (-1.60, 0.15),
            first=2.35,
            step=0.96,
        )
    elif key == "4":
        boxes.extend(
            [
                panel(0.55, 1.45, 12.22, 3.90),
                Box(
                    0.83,
                    1.65,
                    10.80,
                    0.42,
                    "Brent in dollars vs Nifty 500 total-return index · Correlation",
                    19,
                    "accent",
                    True,
                ),
                Box(0.83, 4.82, 11.40, 0.41, bodies[1], 13, "ink-2"),
                Box(0.65, 5.53, 12.02, 0.48, bodies[0], 16, bold=True),
                Box(0.65, 6.03, 12.02, 0.60, bodies[2], 14),
            ]
        )
        add_result_rows(
            [
                (label, f"q1.corr.{freq}.{CRUDE_CORR}.{method}", "accent")
                for label, freq, method in (
                    ("Daily", "daily", "pearson_bootstrap"),
                    ("Monthly", "monthly", "pearson_bootstrap"),
                    ("Fiscal years", "annual_fy", "pearson"),
                )
            ],
            (-0.30, 1.0),
            first=2.21,
            step=0.80,
            samples=True,
        )
    elif key == "5":
        boxes.extend(
            [
                panel(0.55, 1.65, 12.22, 4.16),
                Box(
                    0.83,
                    1.97,
                    11.40,
                    0.42,
                    "Nifty 500 minus Nifty 50 · Sensitivity per 1% factor move",
                    19,
                    "accent",
                    True,
                ),
                Box(0.83, 5.23, 10.90, 0.42, bodies[0], 16, "ink-2"),
                Box(0.65, 6.04, 12.02, 0.44, bodies[1], 20, bold=True),
            ]
        )
        add_result_rows(
            [
                (label, "q4.beta_diff.daily.n500_minus_n50." + name, color)
                for label, name, color in (
                    ("Rupee weakness", "usdinr", "accent"),
                    ("Brent in dollars", "brent_usd", "s-brent-usd"),
                )
            ],
            (-0.06, 0.03),
            first=2.66,
            step=1.32,
        )
    elif key == "7":
        prefix = "decision.holdout."
        specs = (
            (
                "shock_rd.n500.primary",
                (-21, 19),
                float(store.get("protocol.gate_min_rd.holdout.n500.primary")),
                "percentage points",
            ),
            ("hedge_cvar_c_minus_s.n500_tri.base", (-0.15, 1.2), 0.0, "percentage points"),
            ("downside_bss_vs_vol_pct.n500.holdout", (-0.34, 0.26), 0.0, "percent"),
        )
        width = 3.91
        for i, (row, (fid, limits, reference, units)) in enumerate(
            zip(bodies[:3], specs, strict=True)
        ):
            label, detail, threshold = row.split("|", 2)
            fact = prefix + fid
            x = 0.55 + i * 4.15
            boxes.extend(
                [
                    panel(x, 1.58, width, 4.70),
                    panel(x, 1.58, width, 0.055, "accent"),
                    Box(x + 0.21, 1.90, width - 0.42, 0.43, label, 22, "accent", True),
                    Box(x + 0.21, 2.44, width - 0.42, 0.86, detail, 16),
                    Box(x + 0.21, 3.43, width - 0.42, 0.63, value(fact), 33, bold=True),
                    Box(
                        x + 0.21,
                        4.13,
                        width - 0.42,
                        0.61,
                        f"{ci(fact, 'likely range')}\n{units}",
                        13,
                        "ink-2",
                    ),
                    *interval(
                        store,
                        fact,
                        x + 0.25,
                        5.04,
                        width - 0.50,
                        limits,
                        "accent",
                        reference=reference,
                    ),
                    Box(x + 0.21, 5.48, width - 0.42, 0.56, threshold, 15),
                ]
            )
        boxes.append(Box(0.65, 6.40, 12.02, 0.28, bodies[-1], 13, "ink-2"))
    elif key == "8":
        for i, row in enumerate(bodies[:3]):
            label, number, detail = row.split("|", 2)
            w = 6.15 - 0.70 * i
            x = 0.55 + (6.15 - w) / 2
            y = 1.59 + i * 1.45
            boxes.extend(
                [
                    panel(x, y, w, 1.20, "accent" if i == 2 else "accent-wash"),
                    Box(
                        x + 0.23,
                        y + 0.22,
                        1.20,
                        0.81,
                        number,
                        39,
                        "surface" if i == 2 else "accent",
                        True,
                    ),
                    Box(
                        x + 1.51,
                        y + 0.13,
                        w - 1.70,
                        0.33,
                        label,
                        19,
                        "surface" if i == 2 else "accent",
                        True,
                    ),
                    Box(
                        x + 1.51,
                        y + 0.53,
                        w - 1.70,
                        0.62,
                        detail,
                        14,
                        "surface" if i == 2 else "ink",
                    ),
                ]
            )
        for i, row in enumerate(bodies[3:]):
            label, detail = row.split("|", 1)
            y = 1.65 + i * 1.46
            boxes.extend(
                [
                    Box(7.12, y, 5.50, 0.37, label, 20, bold=True),
                    Box(7.12, y + 0.43, 5.50, 0.82, detail, 17),
                ]
            )
        boxes.append(
            Box(
                0.65,
                6.20,
                12.02,
                0.40,
                "Commentary numbers came from registered facts. "
                "Independent replication checked the decision results.",
                15,
                "ink-2",
            )
        )
    else:
        body_width = 11.95
        if slide.figures:
            body_width = 5.15
            figures = slide.figures
            h = 5.07 / len(figures)
            for i, source in enumerate(figures):
                boxes.append(image_box(paths.ROOT / source, 6.02, 1.51 + i * h, 6.75, h - 0.20))
        remaining = bodies[:]
        if key == "9":
            domestic, foreign = remaining.pop().split(" Foreign investor: ", 1)
            boxes.extend(
                [
                    panel(0.55, 3.60, 5.95, 2.45),
                    panel(6.73, 3.60, 6.04, 2.45),
                    Box(0.80, 3.91, 5.45, 1.84, domestic, 19),
                    Box(6.98, 3.91, 5.50, 1.84, "Foreign investor: " + foreign, 19),
                ]
            )
        boxes.append(
            Box(0.65, 1.64, body_width, 1.85 if key == "9" else 4.85, "\n\n".join(remaining), 20)
        )
    if key.startswith(("A", "B")):
        badge = "APPENDIX" if key.startswith("A") else "BACKUP Q&A"
        boxes.extend(
            [
                panel(0.55, 0.14, 1.65, 0.28, "accent-wash" if key.startswith("A") else "accent"),
                Box(
                    0.65,
                    0.17,
                    1.45,
                    0.24,
                    badge,
                    11,
                    "accent" if key.startswith("A") else "surface",
                    True,
                ),
            ]
        )
    identity = f"Data as of {as_of} · Slide {index:02}"
    if key == "A1":
        identity += f"\nFacts SHA-256 {sha}"
    boxes.extend(
        [
            panel(0.55, 6.80, 12.22, 0.013, "hairline"),
            Box(0.55, 6.91, 8.35, 0.45, f"{SIGN}\n{SOURCES.get(key, CORE_SOURCES)}", 10, "ink-3"),
            Box(9.13, 6.91, 3.64, 0.45, identity, 10, "ink-3"),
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
            if box.fill:
                shape_type = MSO_SHAPE.OVAL if box.oval else MSO_SHAPE.RECTANGLE
                shape = slide.shapes.add_shape(shape_type, x, y, w, h)
                shape.fill.solid()
                shape.fill.fore_color.rgb = RGBColor.from_string(palette[box.fill])
                shape.line.fill.background()
                shape._element.xpath("./p:style/a:effectRef")[0].set("idx", "0")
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
        notes.text = (
            (spec.notes or spec.title) + "\n\nSources\n" + SOURCES.get(spec.key, CORE_SOURCES)
        )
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
            elif box.fill:
                radius = "border-radius:50%" if box.oval else ""
                inner.append(
                    f'<div aria-hidden="true" style="{placement};background:#{palette[box.fill]};'
                    f'{radius}"></div>'
                )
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


def cheat_sheet(store: FactStore, sha: str, *, check: bool) -> str:
    """Reprint selected questions and answers from the same bank as the appendix."""
    env = make_env(store, check_mode=check, template_dirs=[paths.DOCS_DIR])
    bank = blocks(env.get_template("qa_bank.md").render())
    columns = []
    for keys in (("11", "13", "14", "15", "25"), ("27", "28", "30", "34", "39")):
        items = []
        for key in keys:
            question, body = bank[key]
            answer = body.partition("**Answer.**")[2].partition("**Trap.**")[0]
            if key == "13":
                question = "What does the next-session correlation mean?"
                lag = "q3.leadlag.daily.brent_usd__n500_tri.lag1"
                detail = f" ({env.globals['ci'](lag)}, {env.globals['nobs'](lag)} pairs)"
                anchor = env.globals["f"](lag)
                answer = answer.replace(anchor, anchor + detail)
            if key == "14":
                question = "Could the result be traded at the next open?"
            if key == "30":
                trigger = env.globals["f"]("protocol.stress_fx20.daily.usdinr.q90")
                answer = answer.replace(trigger, trigger + "%")
            prose = re.sub(r"\b[DR]-\d{3}\b", r"<span>\g<0></span>", html.escape(plain(answer)))
            items.append(f"<h2>{html.escape(question)}</h2><p>{prose}</p>")
        columns.append("<section>" + "".join(items) + "</section>")
    return (
        """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Committee Q&amp;A</title><style>
@page { size: A4; margin: 14mm; }
* { box-sizing: border-box; }
body { color: #16232f; font: 10pt/1.33 "Segoe UI", Arial, sans-serif; margin: 0; }
header { border-top: 4px solid #1b4f72; padding-top: 9pt; border-bottom: 1px solid #c5ced7; }
h1 { font-size: 28pt; margin: 0 0 3pt; line-height: 1.08; }
h2 { font-size: 11pt; color: #1b4f72; margin: 0 0 3pt; line-height: 1.17; break-after: avoid; }
p { margin: 0 0 11pt; }
p span { white-space: nowrap; }
main { display: grid; grid-template-columns: 1fr 1fr; gap: 7mm; padding-top: 11pt; }
main section + section { border-left: 1px solid #dde3e9; padding-left: 5mm; }
footer { color: #4a5866; font-size: 9pt; border-top: 1px solid #c5ced7; padding-top: 6pt; }
</style><header><h1>Committee Q&amp;A</h1>
<p>Crude, rupee and Nifty · Presenter reference</p></header>
<main>"""
        + "".join(columns)
        + f"</main><footer>{html.escape(SIGN)}<br>Facts SHA-256 {sha}</footer></html>"
    )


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
    store = with_committee_facts(FactStore.load())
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
    layouts = [
        layout(slide, i, ctx["facts_sha"], as_of, store) for i, slide in enumerate(slides, 1)
    ]
    evidence = out / "deck.numbers.txt"
    evidence.write_text(
        "\f".join(
            "\n".join(
                box.text
                for box in layout(slide, i, ctx["facts_sha"], wrap(date, as_of), store, check=True)
                if box.text
            )
            for i, slide in enumerate(checked, 1)
        ),
        encoding="utf-8",
        newline="\n",
    )
    pptx, pdf = out / "deck.pptx", out / "deck.pdf"
    qa_pdf, qa_proof = out / "qa_cheat_sheet.pdf", out / "qa_cheat_sheet.numbers.txt"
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
            page.set_content(cheat_sheet(store, ctx["facts_sha"], check=False))
            page.pdf(path=str(qa_pdf), prefer_css_page_size=True, print_background=True)
            page.set_content(cheat_sheet(store, ctx["facts_sha"], check=True))
            qa_proof.write_text(page.locator("body").inner_text(), encoding="utf-8", newline="\n")
    result = numcheck.scan_path(pdf, store=store, evidence=evidence)
    qa_result = numcheck.scan_path(qa_pdf, store=store, evidence=qa_proof)
    pages = len(PdfReader(pdf).pages)
    qa_pages = len(PdfReader(qa_pdf).pages)
    if qa_pages != 1:
        flags.append(f"Q&A sheet overflow: expected one page, found {qa_pages}")
    report = {
        "export": path,
        "export_fallbacks": export_errors,
        "powerpoint_font": FONT,
        "slides": len(slides),
        "main_seconds": sum(slide.seconds for slide in slides),
        "pdf_pages": pages,
        "qa_sheet_pages": qa_pages,
        "thumbnails": len(list(thumbs.glob("slide-*.png"))),
        "overflow": flags,
        "number_violations": [str(v) for v in result.violations + qa_result.violations],
        "number_errors": result.sentinel_errors + qa_result.sentinel_errors,
    }
    (out / "checks.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
