# V2 Core Invariants

1. **Returns, never levels**, for every correlation, regression, or co-movement statistic. Levels appear only on KPI cards and context charts.
2. **Log returns × 100** (`100 * ln(P_t / P_{t-1})`) are the canonical return transformation. Simple % returns are used only for display KPIs (e.g., YTD change) and labelled as such.
3. **Inner join on common trading dates** across Nifty, USD/INR, and Brent; compute returns after alignment. **Zero forward-fill** in any analytical table (`crn/align/ffill_exhibit.py` is quarantined as a bias exhibit only).
4. **USD/INR = INR per 1 USD.** A positive USD/INR return means **the rupee weakens** (`USD/INR ↑ = rupee weaker`).
5. **Brent is EIA/FRED daily spot only** (no ICE/BZ=F futures splicing).
6. **No causal language** for correlations or events (use "moves with", "associated with", "coincident with"). Annual FY correlations carry the `n = 10; |r| > 0.63` 5% significance caveat.
7. **No automated NSE scraping.** NSE Indices terms forbid automated data collection; `crn` only reads locally downloaded NSE files.
8. **Deterministic & traceable.** Use `config/study.yaml` seed (`20261204`) and pure functions in `crn` for all statistical outputs.
