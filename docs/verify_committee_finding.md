# Verify the finding

Extract the whole ZIP. Open `START_HERE.html` from the extracted folder and use **Open dashboard**. Select **Detailed analysis → Headline evidence and method** for the definitions and both indices. Use **Run simulation**, make a choice and reveal the outcome. This replay uses an existing monitoring alert. The Brent headline compares groups of days across the study. Both run from disk.

## Quick check from the extracted folder

```powershell
python -I reproduce_headline.py
```

Python's standard library checks the compiled-file and frozen fact hashes, verifies the approved Brent evidence hash, recomputes the two loss-risk differences from recorded counts, and matches the interval and episode count to the primary chart rows. It also recomputes the supporting daily rupee correlations and sensitivity from the aligned daily CSV. The quick check reads the recorded interval. Use the locked run below to regenerate it.

## Reproduce the headline exhibit from the compiled inputs

Use Python 3.12 and the supplied `uv.lock`. The locked dependency install needs a populated uv cache in offline mode. With an empty cache, install using `uv sync --frozen` before disconnecting. No publisher files, keys or network access are needed for the calculation. Run these commands from the extracted folder in PowerShell.

```powershell
uv sync --frozen --offline
uv run --frozen --offline python -I docs/analysis_contracts/recompute_brent_increment_v1.py
uv run --frozen --offline python -m crn.analysis.brent_increment build/reproduced_brent
Get-FileHash build/results/brent_increment/evidence.json, build/reproduced_brent/evidence.json
```

Both hashes should be `ca0bf71fcc6a12703ebfc4f2b5fcb702a1c2ac821b0518f25e445ff2ed861ef3`. A byte match verifies both estimates, 95% intervals, episode counts and every chart row. For the Nifty 500, look for +0.5 percentage points (−18.5 to +22.1) across 14 episodes with both moves. The Nifty 50 estimate is +10.6 points (−10.5 to +33.3). The independent script checks thresholds, counts and point estimates with a separate calculation.

The compiled aligned and native NSE panels are in `data/final/`. The [publisher manifest](../data/raw/manifest.csv) records native last dates. The [ALFRED release-date list](analysis_contracts/alfred_dcoilbrenteu_vintages.csv) contains publication dates only and is used for the later-entry sensitivity. The [chart specification](analysis_contracts/brent_increment_chart.vl.json) reads `chart_rows` in the [approved evidence record](../build/results/brent_increment/evidence.json). See [evidence and timing](brent_increment_decision.md) for interpretation and [assignment coverage](assignment_coverage.md) for the rest of the dashboard.

The bundle includes `SHA256SUMS.txt` for all payload files and `data/final/manifest.sha256` for the compiled dataset. The [publisher rebuild](HUMAN_DOWNLOADS.md#rebuild-from-publisher-sources) starts with separately obtained source snapshots.
