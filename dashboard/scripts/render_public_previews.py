"""Render the site's on-page previews from its public brief and deck PDFs."""

from __future__ import annotations

from contextlib import closing

import pypdfium2

from crn import paths


def main() -> None:
    site = paths.ROOT / "public-companion"
    out = paths.ensure_dir(site / "previews")
    for filename, count in (("brief", 1), ("deck", 11)):
        with pypdfium2.PdfDocument(site / f"{filename}.pdf") as pdf:
            if len(pdf) != count:
                raise ValueError(f"Expected {count} public pages for {filename}")
            for number, page in enumerate(pdf, 1):
                with closing(page):
                    stem = f"slide-{number:02}" if filename == "deck" else "brief"
                    with closing(page.render(scale=1280 / page.get_width())) as bitmap:
                        bitmap.to_pil().save(out / f"{stem}.webp", lossless=True)
    print(f"Wrote public brief and presentation previews to {out}")


if __name__ == "__main__":
    main()
