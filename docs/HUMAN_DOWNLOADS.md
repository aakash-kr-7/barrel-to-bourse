# Downloading the Indian source files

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

`uv run crn data fetch-public` retrieves the EIA workbook, the Board's H.10 archive and one local Cboe history copy. To reconstruct VIX separately, use **VIX Index data for 1990 to present** on Cboe's historical-data page and compare the bytes with the manifest for the same vintage. A new date or hash is a new vintage. Keep VIX and its daily changes in local-only locations. [Cboe history](https://www.cboe.com/tradable-products/vix/vix-historical-data) · [Cboe terms](https://www.cboe.com/terms/)
