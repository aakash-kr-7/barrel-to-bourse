// Date-range presets for the top bar [D-084]. Each is tied to a dated
// anchor with its research entry. "cutoff" resolves to meta.analytical_cutoff.
// The Russia-Ukraine and West Asia presets equal the H6 windows in
// docs/engine_api.md (CY2022 and CY2026 to the cutoff), so the filter and the
// hypothesis test describe the same days.
import type { ISODate } from "../types/contract";

export interface Preset {
  id: "full" | "pre_covid" | "covid_2020" | "russia_ukraine_2022" | "west_asia_2026" | "holdout";
  label: string;
  start: ISODate;
  end: ISODate | "cutoff";
  /** the dated record the window is anchored to */
  anchor: { date: ISODate; what: string; ref: string };
}

export const PRESETS: readonly Preset[] = [
  {
    id: "full",
    label: "Full sample",
    start: "2016-04-01",
    end: "cutoff",
    anchor: {
      date: "2016-04-01",
      what: "analysis start; analytical cutoff from cutoffs.json",
      ref: "D-018, D-044",
    },
  },
  {
    id: "pre_covid",
    label: "Pre-COVID",
    start: "2016-04-01",
    end: "2020-02-14",
    anchor: { date: "2020-02-15", what: "start of the pre-registered ex-COVID window", ref: "D-071" },
  },
  {
    id: "covid_2020",
    label: "COVID 2020",
    start: "2020-02-15",
    end: "2020-06-30",
    anchor: { date: "2020-03-11", what: "WHO characterises COVID-19 as a pandemic", ref: "R-042, D-071" },
  },
  {
    id: "russia_ukraine_2022",
    label: "Russia–Ukraine 2022",
    start: "2022-01-01",
    end: "2022-12-31",
    anchor: { date: "2022-02-24", what: "Russian military operations in Ukraine begin", ref: "R-042" },
  },
  {
    id: "west_asia_2026",
    label: "West Asia 2026",
    start: "2026-01-01",
    end: "cutoff",
    anchor: { date: "2026-03-11", what: "IEA stock release amid Middle East disruption", ref: "R-042" },
  },
  {
    id: "holdout",
    label: "Test period 2024–26",
    start: "2024-01-01",
    end: "cutoff",
    anchor: { date: "2024-01-01", what: "start of the decision-test period", ref: "D-014" },
  },
] as const;

export function resolvePreset(p: Preset, cutoff: ISODate): { start: ISODate; end: ISODate } {
  return { start: p.start, end: p.end === "cutoff" ? cutoff : p.end };
}
