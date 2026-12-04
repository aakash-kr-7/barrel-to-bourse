# Licensing and data terms

Placeholder; the source-verification work completes this page with the exact terms,
quoted briefly and linked, for every publisher.

## Position

- **Code** in this repository: all rights reserved by the author until a licence is
  chosen.
- **Public-domain data**: EIA Brent spot (via FRED DCOILBRENTEU) and the FRED series
  used as controls and validation. Citation of the source is given in the data
  dictionary. Third-party series on FRED (for example the CBOE VIX) carry their own
  copyright notices, which will be recorded here.
- **Licensed data**: NSE Indices (Nifty 50 and Nifty 500 price and total-return
  indices, factsheets), the RBI reference-rate archive and FBIL reference rates.
  - Downloaded by hand for non-commercial research and evaluation. No automated
    collection of NSE Indices data is performed; the terms of use prohibit it.
  - **Not stored in this public repository.** The raw files are listed with their
    SHA-256 hashes in `data/raw/manifest.csv` and their download provenance in
    `data/raw/download_log.csv`, so every value remains traceable.
  - Shared only inside the private evaluator package, for evaluation use, subject to
    the publishers' terms.
- **Rebuild route**: anyone with access to the publishers' sites can download the
  same files by hand, place them in `data/raw/`, and run the rebuild command.
