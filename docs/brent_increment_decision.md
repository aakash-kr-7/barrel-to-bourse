# Does a Brent jump add downside information once the rupee is known?

Contract [`brent-increment-v1`](analysis_contracts/brent_increment_v1.yaml) (SHA-256 `5d072757…98d68277`, committed `85d9a4c` before any new outcome table). Evidence record `build/results/brent_increment/evidence.json` (SHA-256 `ca0bf71f…2ed861ef3`, private package only). Status: **exploratory**. USD/INR is INR per 1 USD; a positive return means the rupee weakens.

## Answer

**No demonstrated increment, and the test is too thin to rule one out.** On the 16 days (14 episodes) when Brent rose by at least its development 95th percentile (3.85%) and the rupee weakened by at least its 95th percentile (0.51%), the Nifty 500 lost 2% or more over the next five sessions 3 times (18.8%). On the 104 rupee-only stress days (72 episodes) it did so 19 times (18.3%). The difference is **+0.5 pp (95% interval −18.5 to +22.1)**. For the Nifty 50 it is +10.6 pp (−10.5 to +33.3). The contract required at least 15 episodes in each cell and an interval no wider than ±10 pp. The primary failed both (14 episodes; ±20.3 pp), so it stays exploratory and the fallback below is the answer the committee should use.

**Switching index would not change the response.** The paired Nifty 500 minus Nifty 50 difference on the same dates is −10.1 pp (−25.3 to −0.9). It rests on one loss day more for the Nifty 50 among 16 dual-stress days, belongs to a primary that failed its coverage rule and is not supported by the full-sample sensitivities, where the two indices differ by −0.002 % per % on Brent (−0.007 to +0.002) and −0.017 on USD/INR (−0.050 to +0.017).

**Decision: keep the allocation and the existing rupee-led monitoring. Do not add a Brent-jump trigger, switch between Nifty 50 and Nifty 500, or promote a hedge or rebalance.**

## Why this story won (recorded before any presentation change)

1. **The rupee carries the signal; the INR oil blend hides it.** Brent in rupees is 99.2% oil variance and 0.8% FX variance; it correlates 0.996 with dollar Brent. In the two-factor model the USD/INR term is −1.14 % per % (−1.44 to −0.84) for the Nifty 500 and −1.12 (−1.43 to −0.82) for the Nifty 50. The Brent term is +0.017 (−0.026 to +0.061) and +0.019 (−0.028 to +0.067). R² is 0.109 for the two-factor model, 0.106 for USD/INR alone, 0.003 for dollar Brent alone and 0.0007 for rupee Brent alone. Blending the rupee into the oil price therefore discards nearly all of the explained co-movement.
2. **No demonstrated increment, as distinct from precise evidence of little increment.** The Brent term's interval includes zero. Scaled by a threshold-sized jump (3.85%), it bounds the same-date Nifty 500 move to −0.10% to +0.23%, small next to the −2% loss line. The contract set no minimum useful beta, so this is reported as a bound, not as a "precise little increment" verdict. The pre-specified risk comparisons are imprecise: none excludes the 10 pp useful difference except the context comparison of oil-only jump days with quiet days (77 episodes; Nifty 500 −0.8 pp, −9.6 to +7.9, volatility-matched).
3. **The frozen tests agree.** The holdout shock test on rupee-priced Brent gave −3.1 pp (−18.0 to +13.8; NO-ACTION). The stress-switched hedge was 0.72 pp worse than the matched static hedge (+0.37 to +0.94). The crude-and-FX downside model showed no skill over the volatility-only baseline (−0.035%, −0.27 to +0.19). The first is no demonstrated increment; the second is precise evidence against switching the hedge; the third is no demonstrated gain over volatility alone.
4. **Timing removes the trading use even if an effect existed.** Brent cannot be shown to be public before the next NSE open (clocks below). Using the earliest provable release, the entry moves a median 4 sessions later (90th percentile 6, maximum 11), and the dual-minus-rupee-only difference becomes −5.8 pp (−23.2 to +15.7) for the Nifty 500.
5. **No hedge can be promoted.** That needs fresh data, a gain over the volatility-only baseline and a net benefit against the matched static hedge. None exists after 27 November 2026, and 2024–26 is already seen.

## Strongest counterargument

Dual-stress days cluster in crises: the November 2016 currency week, March–May 2020, March 2022 and March 2026. With 14 episodes the intervals still allow a +22 pp Nifty 500 or +33 pp Nifty 50 increment, and dropping the two pre-defined crisis windows moves the point estimates to +13.1 and +17.5 pp (10 episodes; −11.4 to +39.3 and −7.4 to +43.7). Kilian (2009) shows that supply and demand oil shocks affect markets differently, so pooling them can hide an effect, and the RBI's OPEC study finds announcement effects concentrated in oil-and-gas stocks and bond yields rather than the broad index. Absence of evidence here is not evidence of absence.

**Rebuttal.** The direction, thresholds and rule were fixed before the run and are not re-cut to chase the crisis-excluded estimate. The volatility-matched comparison falls to −5.6 pp, and the only executable timing falls to −5.8 pp. The shock-type split already exists as a frozen descriptive result and cannot become a trigger without fresh data. The responsible reading is "not demonstrated, and not decision-grade", which leaves the existing rupee-led monitoring as the action.

## Which clocks can be proven

| Series | Observation clock | Publication clock | Proven? |
|---|---|---|---|
| Nifty 50 / 500 PRI open and close (outcome) | NSE session open 09:15 and close 15:30 IST on native session dates, special sessions included | Session files by date | Yes: native panel with `src_*` rows to the NSE files |
| USD/INR (RBI to 2018-07-09, FBIL from 2018-07-10) | Fixing window 11:30–12:30 IST | About 13:30 IST, about 13:00 from 6 January 2025 | Yes for date t before the NSE close [R-007, R-029] |
| Brent (EIA RBRTE) | Daily London closing assessment; exact minute unverified [R-026] | Weekly batches. EIA page fetched 6 December 2026: release 2 December, next 9 December. The 4 December retrieval ended at 1 December. ALFRED DCOILBRENTEU: 571 vintages since December 2015 (487 Wednesday, 78 Thursday; gaps 2–14 days) | **No** per observation. Only a lower bound (first vintage after t) is provable; per-vintage coverage was not retrieved |
| Common cutoff | 2026-11-27, set by USD/INR | Native latest: Brent 2026-12-01, both Nifty TRI 2026-12-03; the native NSE panel ends at the cutoff; last eligible signal day 2026-11-19 | Yes, checked separately from native dates |

The daily next-open result is therefore a retrospective timing scenario, and the weekly-release result is descriptive.

## Sources checked

- RBI Bulletin, June 2023 article on OPEC supply announcements and the Indian economy (Pratap, Gupta, Anthony, Rath and Sonna; the authors' views, not the RBI's): [RBI](https://www.rbi.org.in/Scripts/BS_ViewBulletin.aspx?Id=21864).
- L. Kilian, "Not All Oil Price Shocks Are Alike", *American Economic Review* 99(3), 1053–69, 2009: [IDEAS/RePEc](https://ideas.repec.org/a/aea/aecrev/v99y2009i3p1053-69.html). Kilian and Park (2009) remains cited through earlier research only [R-016].
- EIA Europe Brent spot, release dates: [RBRTEd](https://www.eia.gov/dnav/pet/hist/RBRTEd.htm).
- ALFRED vintage dates for DCOILBRENTEU: [ALFRED](https://alfred.stlouisfed.org/series/downloaddata?seid=DCOILBRENTEU). Used for publication dates only; no FRED payload is stored or distributed.

## Checks

The development thresholds were recomputed and match the frozen values to 1e-9. Two runs with seed 20261204 wrote byte-identical records. `recompute_brent_increment_v1.py`, which shares no code with `crn`, reproduced the thresholds, every cell count and loss count, and both risk differences. One dual-stress day (15 November 2016) was traced to raw rows: EIA workbook row 6598 (44.15), RBI archive row 34 (67.7173) and NSE TRI rows 35 (Nifty 50 10,935.99; Nifty 500 9,997.98). Every file matched its manifest hash.
