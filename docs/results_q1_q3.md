# Co-movement, stability and timing

These are descriptive results for the aligned sample through {{ f("data.analytical_cutoff.daily.core") }}. The co-movement and rolling analyses use total-return indices. USD/INR is INR per {{ f("context.fx_quote.daily.usdinr.unit") }} USD; a positive return means the rupee weakens.

<a id="return-frequency"></a>

## Q1 Co-movement by frequency

USD/INR had a negative correlation with Nifty 500 at daily, weekly and monthly frequency. Brent in dollars had a small positive daily correlation, a weekly interval spanning zero and a larger monthly point estimate. Pricing Brent in rupees reduced its correlation with Nifty 500 at each of these frequencies.

| Frequency | Brent USD and Nifty 500 | Brent INR and Nifty 500 | USD/INR and Nifty 500 |
|---|---:|---:|---:|
| Daily | {{ f("q1.corr.daily.brent_usd__n500_tri.pearson") }} | {{ f("q1.corr.daily.brent_inr__n500_tri.pearson") }} | {{ f("q1.corr.daily.usdinr__n500_tri.pearson") }} |
| Weekly | {{ f("q1.corr.weekly.brent_usd__n500_tri.pearson") }} | {{ f("q1.corr.weekly.brent_inr__n500_tri.pearson") }} | {{ f("q1.corr.weekly.usdinr__n500_tri.pearson") }} |
| Monthly | {{ f("q1.corr.monthly.brent_usd__n500_tri.pearson") }} | {{ f("q1.corr.monthly.brent_inr__n500_tri.pearson") }} | {{ f("q1.corr.monthly.usdinr__n500_tri.pearson") }} |

The annual Brent-USD and Nifty 500 correlation changed from {{ f("q1.corr.annual_fy.brent_usd__n500_tri.pearson") }} on fiscal years to {{ f("q1.corr.annual_cy.brent_usd__n500_tri.pearson") }} on calendar years. Annual statistics are descriptive only: n = 10 years; |r| must exceed 0.63 to be significant at 5%. The calendar-year estimate has n = 9 years, where |r| must exceed 0.67, and its interval spans zero.

<a id="rolling-stability"></a>

## Q2 Rolling stability

The latest 60-session Brent-USD and Nifty 500 correlation was {{ f("kpi.corr60.latest.brent_usd__n500_tri") }}, against a historical rolling mean of {{ f("kpi.corr60.histmean.brent_usd__n500_tri") }}. Only {{ f("kpi.corr60.pctile.brent_usd__n500_tri") }} of eligible windows were at or below the latest reading. The rolling series ranged from {{ f("q2.rolling60_min.daily.brent_usd__n500_tri.full") }} to {{ f("q2.rolling60_max.daily.brent_usd__n500_tri.full") }}. The windows overlap. The anomaly detector flagged periods in the oil–equity pairs and flagged none in the calibrated FX–equity pairs.

<a id="market-timing"></a>

## Q3 Lead and lag

Brent in dollars had a daily positive-lag association with Nifty 500 beyond lag +1 that crossed the family-wise band. The USD/INR positive lags beyond lag +1 stayed within their band. The positive lags of the intraday price-index curve stayed within their band. The comparison is descriptive and the bands account for scanning across lags within a pair.

The next-aligned-date Nifty 500 price-index slope on Brent-USD was {{ f("q3.tz_split.daily.brent_usd__n500_tri.overnight") }} overnight and {{ f("q3.tz_split.daily.brent_usd__n500_tri.intraday") }} intraday. Both HAC intervals include zero. The reverse regression of the next aligned FBIL return on the Nifty 500 close-to-close return also has an interval that includes zero. The opening-gap and intraday decomposition therefore leaves the timing of the association unresolved.
