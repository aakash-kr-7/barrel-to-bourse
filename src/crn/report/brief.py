"""Print test for the one-page committee brief [D-113].

The brief must fit one A4 page at 11pt without shrinking type or margins. The test
prints ``brief/brief.html`` with the print stylesheet (``@page`` size and margins, no
scaling) to a temporary PDF in headless Chromium and counts the pages. The PDF itself
is produced for release in a later step; this only proves the page fits.
"""

from __future__ import annotations

import tempfile
from base64 import b64encode
from dataclasses import dataclass
from pathlib import Path

from crn import paths


@dataclass(frozen=True)
class PrintResult:
    ok: bool
    message: str
    skipped: bool = False
    pages: int = 0


def brief_path(root: Path | None = None) -> Path:
    return (root or paths.ROOT) / "brief" / "brief.html"


def print_pdf(html: Path, out_pdf: Path) -> None:
    """Print ``html`` to ``out_pdf`` as A4 using the page's own print CSS."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(html.resolve().as_uri(), wait_until="load")
            page.emulate_media(media="print")
            page.pdf(
                path=str(out_pdf),
                prefer_css_page_size=True,
                print_background=True,
                scale=1,
            )
        finally:
            browser.close()


def count_pages(pdf: Path) -> int:
    from pypdf import PdfReader

    return len(PdfReader(str(pdf)).pages)


def build_release(
    source: Path | None = None, check_name: str = "brief.html", stem: str = "brief"
) -> Path:
    """Print the approved text with embedded fonts and capture number evidence [D-123].

    ``source`` defaults to ``brief/brief.html``; ``check_name`` is its check-mode copy in
    ``build/rendered_check/``; outputs are ``brief/out/<stem>.html|.pdf|.numbers.txt``.
    """
    from playwright.sync_api import sync_playwright

    out = paths.ensure_dir(paths.BRIEF_DIR / "out")
    font_dir = paths.DASHBOARD_DIR / "node_modules/@fontsource/ibm-plex-sans/files"
    css = ["@page { size: A4; margin: 15mm; }"]
    for weight, subset in ((w, s) for w in (400, 600, 700) for s in ("latin", "latin-ext")):
        filename = f"ibm-plex-sans-{subset}-{weight}-normal.woff2"
        data = b64encode((font_dir / filename).read_bytes()).decode("ascii")
        # Set the basic Latin face after the extension so its overlapping glyphs take precedence.
        unicode_range = "U+0000-00FF,U+2000-206F,U+2212" if subset == "latin" else "U+0100-024F"
        css.append(
            f'@font-face {{font-family:"IBM Plex Sans";font-weight:{weight};'
            f'src:url(data:font/woff2;base64,{data}) format("woff2");'
            f"unicode-range:{unicode_range};}}"
        )
    style = "<style>" + "\n".join(css) + "</style></head>"
    html = out / f"{stem}.html"
    pdf = out / f"{stem}.pdf"
    html.write_text(
        (source or brief_path()).read_text(encoding="utf-8").replace("</head>", style, 1),
        encoding="utf-8",
        newline="\n",
    )
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        page = browser.new_page()
        page.goto(html.resolve().as_uri())
        page.emulate_media(media="print")
        page.evaluate("document.fonts.ready")
        page.pdf(path=str(pdf), prefer_css_page_size=True, print_background=True)
        check = paths.BUILD_DIR / "rendered_check" / check_name
        page.set_content(check.read_text(encoding="utf-8"))
        (out / f"{stem}.numbers.txt").write_text(
            page.locator("body").inner_text(), encoding="utf-8", newline="\n"
        )
    return pdf


def print_test(root: Path | None = None) -> PrintResult:
    html = brief_path(root)
    if not html.exists():
        return PrintResult(False, f"{html.as_posix()} missing: run `crn docs brief` first")
    try:
        import playwright.sync_api  # noqa: F401
        import pypdf  # noqa: F401
    except ImportError as exc:  # pragma: no cover - dependency present in the lockfile
        return PrintResult(False, f"print test skipped: {exc}", skipped=True)
    with tempfile.TemporaryDirectory() as tmp:
        pdf = Path(tmp) / "brief.pdf"
        try:
            print_pdf(html, pdf)
        except Exception as exc:  # browser binary absent on this machine
            if "Executable doesn't exist" in str(exc):
                return PrintResult(
                    False,
                    "print test skipped: run `uv run playwright install chromium`",
                    skipped=True,
                )
            raise
        n = count_pages(pdf)
    if n == 1:
        return PrintResult(True, "brief prints on one A4 page", pages=n)
    return PrintResult(False, f"brief prints on {n} A4 pages; it must fit one", pages=n)
