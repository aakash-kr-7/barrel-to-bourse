# Licensing and data terms

**Use.** The evaluator package is supplied for non-commercial evaluation use only: to
assess this project. It is not a data product. Recipients may not redistribute the
publisher data it contains, use it for trading or valuation, or use it to train or
develop software or models; each publisher's own terms, summarised below, continue to
apply.

The acquisition snapshot was reviewed on 4 December 2026. The public repository contains code, source metadata, synthetic test fixtures and the Federal Reserve Board download. The manifest and hand-download log identify the restricted originals. The rights decisions below apply to the private evaluator package as well as public hosting. [D-027]

| Source | Local research and model use | Private evaluator package and public hosting |
|---|---|---|
| EIA Europe Brent spot | Retrieve RBRTEd.xls from EIA. EIA says the historical inputs are purchased from Refinitiv and republished with permission. Its general public-domain statement has an exception for privately supplied material. | Retain the workbook locally pending an applicable redistribution grant. Include its manifest entry and reconstruction route. EIA says protected uses beyond fair use require “the written permission of the copyright owners”. [EIA reuse](https://www.eia.gov/about/copyrights_reuse.php) · [EIA source methodology](https://www.eia.gov/analysis/handbook/pdf/STEO_Crude_Oil_Price.pdf) |
| Board of Governors H.10 | Retrieve the Board's own SDMX archive. Cite the Board for the daily INR rate and nominal broad dollar index. Ordinary Board public information “may be copied and distributed without permission”. | Include the Board file with attribution. Its website policy separately addresses third-party material and logos. [Board notice](https://www.federalreserve.gov/disclaimer.htm) · [H.10](https://www.federalreserve.gov/releases/h10/) |
| FRED mirrors | DCOILBRENTEU, DEXINUS and DTWEXBGS carry public-domain citation tags. VIXCLS carries a copyright/citation tag and attributes the data to Cboe. FRED restricts use in connection with “development or training of any software program or system or machine learning”. | Use the cited pages for identification only. All four FRED payloads, including the Brent cross-check, are omitted. [Terms](https://fred.stlouisfed.org/legal) · [Brent](https://fred.stlouisfed.org/series/DCOILBRENTEU) · [INR](https://fred.stlouisfed.org/series/DEXINUS) · [Broad dollar](https://fred.stlouisfed.org/series/DTWEXBGS) · [VIX](https://fred.stlouisfed.org/series/VIXCLS) |
| Cboe VIX | Website terms permit “one copy of the Materials for your personal non-commercial use” subject to the stated conditions. Keep one local research copy. The downside model excludes VIX and its changes. | Supply the manifest metadata and publisher download instructions. Keep VIX levels, daily changes and any dataset containing them in local-only storage. [Terms](https://www.cboe.com/terms/) · [History](https://www.cboe.com/tradable-products/vix/vix-historical-data) |
| Reserve Bank of India | RBI permits its material to be “reproduced accurately and without modification”, with acknowledgement. Third-party material is excepted. Check the administrator by date. | The supplied archive includes a post-handover observation. Keep the source files local. Provide provenance and the archive route. [RBI website policy](https://rbi.org.in/scripts/Disclaimer.aspx) |
| FBIL | Manual research access is subject to the holder's terms. Portfolio valuation, pricing and similar uses can require an end-user licence. | The FAQ says “redistribution fee will be applicable” for publishing or redistributing the benchmarks. Keep raw data local unless a licence covers the intended recipients and use. [FBIL FAQ](https://www.fbil.org.in/uploads/Data_Fee_Schedule_FAQ_repl_3576a15203.pdf) |
| NSE Indices | Use the manual report controls under applicable access rights. The site restricts “systematic or automated data collection activities” without written consent. Separate licensing applies to index data use. | Keep the historical index files and factsheet PDFs local. Link the reports and retain provenance. Confirm rights for any display of underlying observations before release. [Terms](https://www.niftyindices.com/terms-of-use) · [Disclaimer](https://www.niftyindices.com/disclaimer) |

Mixed tables inherit the restrictions of their inputs. Store any table containing VIX levels or changes under `data/interim/local/` or `data/final/local/`. Distributed analytical outputs must be reviewed for row-level or reconstructible restricted series before release. The code is all rights reserved by its author until a software licence is chosen.

The private evaluator bundle includes the compiled research tables and the offline dashboard under the existing evaluator-use policy. Only the Board H.10 snapshots accompany the raw manifest and download log. The Brent exhibit uses a list of ALFRED publication dates to reproduce its weekly timing sensitivity. The list has one date field and carries no Brent prices or returns. The public companion contains rounded study summaries, sample totals and publisher links. The [publisher guide](docs/HUMAN_DOWNLOADS.md) identifies the withheld originals and official retrieval routes.

## Dashboard fonts and libraries

The dashboard bundles IBM Plex Sans (weights 400, 500, 600) and IBM Plex Mono (weights 400, 500), Latin subset, woff2. Both are © IBM Corp. and licensed under the SIL Open Font License 1.1, which permits bundling and redistribution with software provided the fonts are not sold on their own. They are installed from the npm packages `@fontsource/ibm-plex-sans` and `@fontsource/ibm-plex-mono` 5.3.0, whose `LICENSE` files carry the full OFL text. [R-051]

The charting library Apache ECharts 6.1.0 is licensed under the Apache License 2.0. Build and test tools (Vite, TypeScript, Vitest, ESLint, Prettier, ajv, axe-core) are development-only and are not part of the delivered file, except as compiled into it by the build.

The built dashboard (`dashboard/dist/index.html`) embeds daily returns and levels derived from NSE, FBIL and EIA data. It therefore inherits their restrictions, is kept out of the public repository and ships only in the private evaluator package. The synthetic fixture in `dashboard/fixtures/out/` contains no publisher data. [D-085]

## Python libraries

The pipeline runs on open-source Python libraries installed from PyPI at exact,
locked versions (`pyproject.toml`, `uv.lock`), none of which is redistributed in the
repository: pandas, SciPy, statsmodels, scikit-learn, python-dateutil, pypdf, xlrd and
Jinja2 (BSD); NumPy (BSD-3-Clause with bundled permissive components); pandera, Typer,
Rich, PyYAML, openpyxl, python-pptx, holidays and pdfplumber (MIT); arch (NCSA);
PyArrow, Requests, exchange-calendars and Playwright (Apache 2.0; Playwright's
separately downloaded Chromium build prints the brief PDF and runs the offline dashboard
checks); Matplotlib (its PSF-based licence), as declared in each package's metadata. Development tools (pytest,
Hypothesis, Ruff, mypy, Jupyter, pre-commit) are not part of any output.

## Brief, slides and static figures

The brief PDF (`brief.pdf` in the package) embeds subsets of IBM Plex Sans regular,
semibold and bold, taken from the same OFL-licensed `@fontsource/ibm-plex-sans` package as
the dashboard; the HTML brief names IBM Plex Sans first and falls back to system fonts.
The deck (`deck.pptx`, `deck.pdf`) is set in Segoe UI, a Windows system font; the PPTX
does not embed it, and the PDF carries the font subsets PowerPoint embeds on export. The static figures in `build/figures/static/` are drawn with Matplotlib in the
dashboard palette, using Segoe UI where installed and DejaVu Sans (Bitstream Vera
licence) otherwise. The figures show registered estimates and intervals, not row-level
publisher data.
