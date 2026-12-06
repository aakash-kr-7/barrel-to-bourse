# Factor sensitivity, regimes and controls

These are descriptive results. USD/INR is INR per {{ f("context.fx_quote.daily.usdinr.unit") }} USD; a positive return means the rupee weakens.

<a id="compare-indices"></a>

## Q4 Broad market and large caps

The paired daily spread isolates the difference between the two total-return indices on the same sessions. The oil-beta difference was {{ f("q4.beta_diff.daily.n500_minus_n50.brent_usd") }} and the FX-beta difference was {{ f("q4.beta_diff.daily.n500_minus_n50.usdinr") }}. Both intervals include zero. The joint-date bootstrap keeps the equity returns paired in each draw. The dated NSE factsheets give composition context for interpreting these differences.

<a id="compare-oil-currencies"></a>

## Q5 Rupee-priced and dollar-priced crude

Daily Brent-USD return variance was {{ f("q5.var.daily.brent_usd__usdinr.ratio") }} times that of USD/INR. FX accounted for {{ f("q5.var.daily.brent_inr.share_fx") }} of INR Brent variance under the covariance allocation. The INR and USD versions of Brent were almost the same series: their daily correlation rounds to {{ f("q5.var.daily.brent_inr__brent_usd.corr") }} at two decimals.

The daily two-factor USD/INR slope for Nifty 500 was {{ f("q5.beta.daily.n500_tri.usdinr_two_factor") }} ({{ ci("q5.beta.daily.n500_tri.usdinr_two_factor") }}), a descriptive association. The four models use the same observations at each frequency. The two-factor model had lower AIC and the Wald test rejected the equal-slope restriction at every frequency. That restriction is implicit in INR-priced Brent. The walk-forward comparisons assess the stability of same-day fits. The two-factor fit also had higher out-of-sample R² than the rupee-priced crude fit at daily and weekly frequency. Monthly performance is unavailable at the pre-specified training minimum.

## Regimes

Nifty 500's Brent-USD correlation was {{ f("h3.corr.daily.brent_usd__n500_tri.demand") }} on demand-dominated days and {{ f("h3.corr.daily.brent_usd__n500_tri.supply") }} on supply or risk-off days. The bootstrap difference was {{ f("h3.corr_diff.daily.brent_usd__n500_tri.demand_minus_supply") }} with an interval above zero. These are rule-based classifications using the oil and VIX signs.

The high-minus-low-volatility difference in the Nifty 500 FX slope was {{ f("regime.diff.vol.usdinr__n500.beta") }} ({{ ci("regime.diff.vol.usdinr__n500.beta") }}). Correlation can shift mechanically with source variance even when the regression slope is stable. Comparing slopes addresses that scaling directly. The Forbes–Rigobon comparison is a sensitivity subject to its assumptions.

The absolute Nifty 500 crude beta was larger in calendar 2026 to the cutoff than in calendar 2022. The earlier-minus-later difference was {{ f("h6.abs_beta_diff.daily.n500_tri.brent_usd_2022_minus_2026") }}, with an interval spanning zero. The point direction contradicts the expected dampening. The two calendar years are descriptive comparisons, not event windows.

## Global controls

For Nifty 500 the signed FX slope retained {{ f("controls.survival.daily.usdinr__n500.vix_t_survival_ratio") }} of its matched-sample magnitude with same-day VIX changes and the broad dollar index included. With prior-session VIX changes the retained ratio was {{ f("controls.survival.daily.usdinr__n500.vix_tm1_survival_ratio") }}. The paired resampling intervals remain positive. The timing of the US closes matters when interpreting both controlled fits.
