# Index derivative costs and Indian regulatory dates

## Securities transaction tax

The schedule gives the STT payable on one Indian exchange-traded index derivative leg. Use the transaction or exercise date and the most recent effective row for the instrument and leg. The CSV uses **decimal multipliers**. The table below uses percentages. The first row carries rates already effective at the start of the study. [D-033]

| Effective from | Futures sale, % of turnover | Option sale, % of premium | Buyer on exercise, % | Exercise base |
|---|---:|---:|---:|---|
| 2016-01-01, opening bracket | 0.010 | 0.017 | 0.125 | Settlement price × quantity |
| 2016-06-01 | 0.010 | 0.050 | 0.125 | Settlement price × quantity |
| 2019-09-01 | 0.010 | 0.050 | 0.125 | Intrinsic value × quantity |
| 2023-04-01 | 0.0125 | 0.0625 | 0.125 | Intrinsic value × quantity |
| 2024-10-01 | 0.020 | 0.100 | 0.125 | Intrinsic value × quantity |
| 2026-04-01 | 0.050 | 0.150 | 0.150 | Intrinsic value × quantity |

**Cost implementation.** Charge futures STT when a sale occurs, including the sale to open a short. On a roll identify the actual sell leg in each contract. For options, the seller pays on premium turnover. The purchaser pays exercise STT when the option is exercised. The intrinsic basis for an exercised call is max(settlement − strike, 0), reversed for a put. Multiply points by contracts and the effective lot size. Treat brokerage, slippage, bid–ask spread and financing as separately labelled scenario assumptions. The statutory rates above describe STT alone. [NSE 2016](https://archives.nseindia.com/content/circulars/FATAX32385.pdf) · [NSE exercise-base change](https://archives.nseindia.com/content/circulars/FATAX41919.pdf) · [NSE 2023](https://archives.nseindia.com/content/circulars/FATAX56235.pdf) · [NSE 2024](https://archives.nseindia.com/content/circulars/FATAX63809.pdf) · [NSE current levy table](https://www.nseindia.com/static/invest/first-time-investor-sebi-turnover-fees-stt-other-levies)

## Regulatory timeline

| Date | Primary-source finding | Committee interpretation |
|---|---|---|
| 27 Mar 2026 | The government announced a ₹10/litre excise reduction on each of petrol and diesel with immediate effect. It said retail pump prices would stay unchanged. | Tag the fiscal decision separately from retail pump-price changes. [R-038] |
| 10 Oct 2026 | RBI issued circulars 25 and 26. The threshold for contracted exposures without establishing underlying exposure fell from USD 100m to USD 5m equivalent. The exchange-traded threshold aggregates across recognised exchanges. RBI separately opened a dollar window for public-sector oil marketing companies. | Identify the entity, instrument and exposure. The documentation threshold does not authorise unhedged speculation. [R-039] |
| 10–12 Oct 2026 | RBI introduced an INR cash foreign exchange risk reserve (FERR), initially 20% of notional for covered contracts. The amended scope and FAQ cover specified purchases of foreign currency against INR, including qualifying current-account hedges above USD 2m, and specified authorised-dealer own-book hedges. | A dealer reserve is distinct from portfolio transaction tax. Consult the FAQ for exclusions. [R-039] |
| 5 Nov 2026 | SEBI circular HO/(561)2026-MRD-POD2/I/25177/2026 sets a single USD 5m threshold across INR pairs and recognised exchanges. FPI shorts are capped. Larger FPI longs require underlying Indian debt or equity exposure. Domestic clients above the threshold are subject to RBI conditions. | Apply domestic and FPI rules separately. A domestic INR equity portfolio's tested instrument is an equity index derivative. [D-032] [R-040] |
| 4 Dec 2026 | RBI raised the policy repo rate by 50 basis points to 6.00% and retained calibrated tightening. | Date of the decision. It falls after the latest acquired EIA observation. Use it as context outside that sample. [R-041] |

[Petroleum Ministry announcement](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2245970&lang=1&reg=1) · [RBI FX measures](https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=63783) · [RBI oil-company window](https://www.rbi.org.in/scripts/FS_PressRelease.aspx?fn=6&prid=63784) · [RBI FERR clarification](https://www.rbi.org.in/commonman/Upload/English/FAQs/PDFs/FERR15102026.pdf) · [SEBI circular](https://www.sebi.gov.in/legal/circulars/nov-2026/revision-of-limits-relating-to-requirement-of-underlying-exposure-for-currency-derivatives-contracts_105614.html) · [RBI monetary policy resolution](https://www.rbi.org.in/scriptS/BS_PressReleaseDisplay.aspx?prid=64116)
