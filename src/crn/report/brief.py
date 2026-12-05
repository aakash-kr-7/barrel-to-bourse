"""Print test for the one-page committee brief [D-113].

The brief must fit one A4 page at 11pt without shrinking type or margins. The test
prints ``brief/brief.html`` with the print stylesheet (``@page`` size and margins, no
scaling) to a temporary PDF in headless Chromium and counts the pages. The PDF itself
is produced for release in a later step; this only proves the page fits.
"""

from __future__ import annotations

import tempfile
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
