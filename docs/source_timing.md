# When the committee could know a daily observation

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

| IST on the Indian session date | Observation or release | How to use it |
|---|---|---|
| 09:00–09:15 | Normal NSE cash pre-open, including order collection, matching and transition. Continuous trading starts at 09:15. | Use the actual session timetable for special sessions. The indicative auction index can change before matching. |
| 11:30–12:30 | RBI initially polled banks in a random five-minute interval. The revised RBI method and the FBIL transaction method use a random fifteen-minute interval. | This is the fixing window. Check the fallback rules on a day without sufficient eligible trades. |
| About 13:30 historically, about 13:00 from 6 January 2025 | Mumbai benchmark publication | A strategy using the published fixing can observe it only after release. |
| 15:30 | Normal NSE cash close | PRI close and TRI are closing index levels. The FX fixing samples an earlier market. |
| Later European trading day | EIA calls its North Sea Brent observation a daily closing spot price. Its methodology identifies Refinitiv. | The exact assessment time and an enforceable London-afternoon fixing are unverified. A UK clock time moves one hour against IST as British Summer Time changes. |
| 21:30 EDT season / 22:30 EST season | New York noon buying rate, U.S. Board H.10 | US-dollar validation quote. Dates in the source are New York dates. |
| Next IST morning | Cboe VIX close on the US trade date | Retain the publisher's US date and holiday schedule. End-of-session volatility is unavailable at the preceding Indian close. |

[NSE market opening](https://www.nseindia.com/static/products-services/equity-market-pre-open) · [RBI polling method](https://rbi.org.in/SCRIPTS/BS_PressReleaseDisplay.aspx?prid=31801) · [RBI revised method](https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=36787) · [FBIL methodology](https://www.fbil.org.in/uploads/FBIL_REFERENCE_RATE_FINAL_fa318d5727.pdf) · [Publication-time change](https://www.fbil.org.in/uploads/Press_Release_Revised_Time_of_Publication_of_FBIL_Reference_Rate_39972819e0.pdf) · [EIA method](https://www.eia.gov/analysis/handbook/pdf/STEO_Crude_Oil_Price.pdf) · [Board H.10](https://www.federalreserve.gov/releases/h10/) · [Cboe VIX FAQ](https://www.cboe.com/tradable_products/vix/faqs)

Define lag k as corr(crude or FX return at t, equity return at t+k) on the common-session grid. At zero the observation dates coincide while their information windows differ. At +1, compare a source return with the following Indian equity return. For crude, separate the Indian overnight gap from the ensuing open-to-close move. A large overnight association can occur before a position entered at the open earns anything. At −1 the equity return is earlier on the common grid. Neither sign establishes a mechanism. An omitted holiday can make a one-row lag span several civil days. [D-012] [D-030]

**Execution and release lag.** D-015 starts the outcome at the next eligible NSE open. EIA publishes its historical observations in batches. A next-open replay using the eventual spot value is a retrospective timing scenario until a contemporaneous, licensed spot quote is evidenced. A strictly executable public-release replay waits for actual publication and then the next eligible open. The same release-time discipline applies to H.10 controls. A final-vintage observation date alone cannot establish a point-in-time feature. [D-015] [D-027]
