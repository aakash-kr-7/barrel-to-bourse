// The two modes [D-081]. SIGNED-OFF (default) renders facts.json values and
// precomputed results only. EXPLORE starts when any filter leaves its default;
// it recomputes client-side through src/engine and shows a persistent amber
// label with a reset. Headline and commentary never change in either mode.
import type { ISODate } from "../types/contract";

export type Freq = "daily" | "weekly" | "monthly" | "annual_fy";
export type CrudeUnit = "usd" | "inr" | "both";
export type IndexSel = "n50" | "n500" | "both";

export interface Filters {
  start: ISODate;
  end: ISODate;
  freq: Freq;
  crude: CrudeUnit;
  index: IndexSel;
}

export const EXPLORE_LABEL = "Exploring selected period — not the signed-off result";

export function defaultFilters(analysisStart: ISODate, cutoff: ISODate): Filters {
  return { start: analysisStart, end: cutoff, freq: "daily", crude: "usd", index: "both" };
}

/** Explore mode is any departure of the DATE RANGE or FREQUENCY from the default.
 *  Crude unit and index only choose which signed-off results are shown. */
export function isExplore(f: Filters, d: Filters): boolean {
  return f.start !== d.start || f.end !== d.end || f.freq !== d.freq;
}
