# Rebuild from publisher sources

The [manifest](../data/raw/manifest.csv) names the expected files, vintages and SHA-256 hashes. Stage the authorised original files in `data/raw/` using those paths. The Board's H.10 snapshots are included with attribution. Follow the publisher routes below for the omitted inputs. A later vintage can change observations and will have different hashes.

From a working copy of the extracted package, use Python 3.12 and run:

```powershell
uv sync --frozen
uv run --frozen crn data manifest
uv run --frozen crn data
uv run --frozen crn align
uv run --frozen python -m crn.analysis.brent_increment build/reproduced_brent
```

The data stage parses and validates the snapshots. The alignment stage rebuilds the common-date and native-session datasets, returns, calendar audit and dictionary. The last command rebuilds the exploratory exhibit using those compiled files and the shipped frozen facts. Compare the results using the [verification guide](verify_committee_finding.md). Keep `CRN_UNSEAL` unset for this workflow. The earlier sealed trading results are supplied as recorded evidence and need their separate frozen checkout and owner-approved protocol to reproduce.

Use the publisher's download control in a normal browser under your applicable access terms. Preserve the original bytes and extension. Renaming the downloaded file is fine. View the browser result or open a read-only copy to inspect it. Record the requested dates even when the first or last calendar day has no observation. Use a new retrieval timestamp on a second download.

## Nifty 50 and Nifty 500

1. Open **Reports → Historical Data Reports**. In the first selector choose **Historical Index Data**. Select the equity, broad-based category, then **NIFTY 50**. Enter 01-Jan-2015 through 31-Dec-2015, submit, check the displayed dates and choose **csv format**. Use successive calendar years through the latest completed session. A year is a working chunk. If the form rejects it or truncates the result, split into half-years, then months. The public form does not state a verified universal export limit. [Historical Data Reports](https://www.niftyindices.com/reports/historical-data)
2. Repeat for **NIFTY 500**. The price table should show Date, Open, High, Low, Close. In the report selector choose **Total returns Index Values** and repeat for both indices. Look for **Total Returns Index**. A net-return column is a different measure. The TRI file has no OHLC.
3. Store under `data/raw/nifty/` using `nifty50_pri_FROM_TO_FETCHED.csv`, `nifty50_tri_FROM_TO_FETCHED.csv`, `nifty500_pri_FROM_TO_FETCHED.csv` or `nifty500_tri_FROM_TO_FETCHED.csv`. Use YYYYMMDD for FROM and TO and a UTC retrieval stamp such as YYYYMMDDThhmmssZ for FETCHED. Existing annual names remain valid. Check the index identity, panel, first and last trading date and count of dated rows in each piece.
4. Download the monthly Nifty 50 and Nifty 500 factsheet PDFs from the respective index pages. Verify the printed as-of date. Keep that date and retrieval time in the filename under `data/raw/nifty/factsheets/`. A rolling URL can serve a later month. [Nifty 50 factsheet](https://www.niftyindices.com/Factsheet/ind_nifty50.pdf) · [Nifty 500 factsheet](https://www.niftyindices.com/Factsheet/ind_nifty_500.pdf)

## RBI archive

Choose **USD** in **Search Reference Rate**, enter both dates as DD/MM/YYYY, submit, and click the Excel icon next to **Download to**. Start with calendar-year chunks from January 2015 through the latest available date, including the years after handover. Use shorter ranges if the site rejects or truncates a query. Preserve the native extension, even if the file is an HTML table served with an Excel suffix. Store in `data/raw/fx/rbi/rbi_refrate_FROM_TO_FETCHED.ext`. Compare displayed first/last dates with the downloaded rows. A successful page load or an empty form alone cannot establish a gap. Record searches returning zero rows with their exact date bounds in the notes. [RBI Reference Rate Archive](https://www.rbi.org.in/scripts/ReferenceRateArchive.aspx)

## FBIL archive

From the FBIL homepage, select **Reference Rate**, then its historical-data view. Choose USD/INR (the rupee price of one US dollar), the date range and the download option offered by your account. Start with the earliest available period around the July 2018 handover. Obtain the full overlap with RBI and continue through the latest publication. Keep any genuine export in `data/raw/fx/fbil/fbil_usdinr_FROM_TO_FETCHED.ext`. Verify currency pair, fixing date, displayed rate precision, first/last dates and row count. If only a login, licence form, or current-day panel is offered, record that outcome. The supplied calendar-year exports succeeded. Their OOXML sheet is named Reference Rates despite the .xls extension. Filter on the currency label after stripping whitespace. Both INR / 1 USD and INR/1 USD occur. A universal maximum has not been verified. [FBIL](https://www.fbil.org.in/)

## Download log and checks

For each successful file add a CSV row to `data/raw/download_log.csv` in its existing column order. Put the path relative to `data/raw` in `file_name`, the actual download/form URL in `url`, an ISO timestamp with +05:30 in `downloaded_at_ist`, and browser name/version in `browser`. In `notes`, record index/pair, selected panel, requested range, first and last observed dates, dated row count and any warning or truncation. Quote fields containing commas. Preserve failed-query evidence separately from successful file records. A manifest row must later identify each original by path and SHA-256. Never substitute a screenshot, login page or hand-typed table for the raw data.

## Public publishers and local VIX

Download the Europe Brent spot workbook from [EIA Brent history](https://www.eia.gov/dnav/pet/hist/RBRTEd.htm). The [Federal Reserve Board H.10](https://www.federalreserve.gov/releases/h10/) provides the Board's own SDMX history. Use **VIX Index data for 1990 to present** on the [Cboe history page](https://www.cboe.com/tradable-products/vix/vix-historical-data) to stage a local VIX copy under [Cboe's terms](https://www.cboe.com/terms/). `uv run crn data fetch-public` can fetch current versions of these files for local research. For a vintage-specific rebuild, match the manifest before running the data stage. FRED mirrors are [identification references](../LICENSING.md) in this package. The [ALFRED vintage route](https://alfred.stlouisfed.org/series/downloaddata?seid=DCOILBRENTEU) supplies release dates for the weekly timing check. Keep VIX and restricted originals in local storage under their source terms.
