// Return series for a selection: daily slices of the aligned returns, and
// weekly/monthly returns resampled from daily LEVELS by the same end-of-period
// rule as crn.align.resample [D-004, D-040]:
//   * a period's level is the level on its last aligned date;
//   * its return is 100 ln(level_end / previous period's level_end);
//   * weekly = ISO week (Mon-Sun), complete when its Friday <= cutoff;
//     monthly = calendar month, complete when its last day <= cutoff;
//   * a period needs a base (a previous period inside levels_daily).
// A selection [start, end] keeps the complete periods whose LAST ALIGNED DATE
// falls inside it (the base may precede `start`), exactly like the full-sample
// tables, which keep periods ending on or after analysis_start.
import type { ISODate, LevelColumn, LevelsDaily, ReturnColumn, ReturnsDaily } from "../types/contract";

export type ExploreFreq = "daily" | "weekly" | "monthly";

/** Return column -> level column it is computed from. */
export const LEVEL_OF: Record<ReturnColumn, LevelColumn> = {
  r_brent_usd: "brent_usd",
  r_brent_inr: "brent_inr",
  r_usdinr: "usdinr",
  r_n50: "n50_tri",
  r_n500: "n500_tri",
};

export interface Frame<C extends string = string> {
  /** period end dates (daily: the date itself) */
  dates: ISODate[];
  /** period labels (daily: the date; weekly: 2016-W14; monthly: 2016-04) */
  labels: string[];
  columns: Record<C, (number | null)[]>;
}

/** Inclusive date filter on a column-oriented table (ISO strings compare lexically). */
export function sliceDaily<C extends string>(
  dates: readonly ISODate[],
  columns: Record<C, readonly (number | null)[]>,
  start: ISODate,
  end: ISODate,
  keep: readonly C[],
): Frame<C> {
  let i0 = lowerBound(dates, start);
  const i1 = upperBound(dates, end);
  if (i0 > i1) i0 = i1;
  const out = {} as Record<C, (number | null)[]>;
  for (const c of keep) out[c] = columns[c].slice(i0, i1) as (number | null)[];
  const d = dates.slice(i0, i1);
  return { dates: d, labels: d, columns: out };
}

function lowerBound(a: readonly string[], v: string): number {
  let lo = 0;
  let hi = a.length;
  while (lo < hi) {
    const m = (lo + hi) >>> 1;
    if (a[m]! < v) lo = m + 1;
    else hi = m;
  }
  return lo;
}

function upperBound(a: readonly string[], v: string): number {
  let lo = 0;
  let hi = a.length;
  while (lo < hi) {
    const m = (lo + hi) >>> 1;
    if (a[m]! <= v) lo = m + 1;
    else hi = m;
  }
  return lo;
}

// ---- calendar helpers (UTC, no time zone surprises) -------------------------------

function toUTC(d: ISODate): Date {
  return new Date(`${d}T00:00:00Z`);
}

function fmt(d: Date): ISODate {
  return d.toISOString().slice(0, 10);
}

/** ISO-8601 week label "YYYY-Www" (same as pandas isocalendar). */
export function isoWeekLabel(d: ISODate): string {
  const dt = toUTC(d);
  const dow = (dt.getUTCDay() + 6) % 7; // Monday = 0
  const thursday = new Date(dt.getTime() + (3 - dow) * 86_400_000);
  const year = thursday.getUTCFullYear();
  const jan1 = Date.UTC(year, 0, 1);
  const week = 1 + Math.floor((thursday.getTime() - jan1) / (7 * 86_400_000));
  return `${year}-W${String(week).padStart(2, "0")}`;
}

/** The date by which a period is complete: weekly its Friday, monthly its last day. */
export function completeBy(d: ISODate, freq: "weekly" | "monthly"): ISODate {
  const dt = toUTC(d);
  if (freq === "weekly") {
    const dow = (dt.getUTCDay() + 6) % 7;
    return fmt(new Date(dt.getTime() + (4 - dow) * 86_400_000));
  }
  return fmt(new Date(Date.UTC(dt.getUTCFullYear(), dt.getUTCMonth() + 1, 0)));
}

function periodLabel(d: ISODate, freq: "weekly" | "monthly"): string {
  return freq === "weekly" ? isoWeekLabel(d) : d.slice(0, 7);
}

export interface Period {
  label: string;
  endDate: ISODate;
  baseDate: ISODate | null;
  complete: boolean;
  /** index into levels.dates of the period-end row */
  endIndex: number;
}

/** End-of-period rows of the levels table (all periods, in date order). */
export function periods(levels: LevelsDaily, freq: "weekly" | "monthly", cutoff: ISODate): Period[] {
  const out: Period[] = [];
  const d = levels.dates;
  for (let i = 0; i < d.length; i++) {
    const lab = periodLabel(d[i]!, freq);
    const next = d[i + 1];
    if (next !== undefined && periodLabel(next, freq) === lab) continue; // not the last date of its period
    out.push({
      label: lab,
      endDate: d[i]!,
      baseDate: out.length ? out[out.length - 1]!.endDate : null,
      complete: completeBy(d[i]!, freq) <= cutoff,
      endIndex: i,
    });
  }
  return out;
}

/** Weekly or monthly log returns x 100 from end-of-period levels, for one selection. */
export function resampleReturns<C extends ReturnColumn>(
  levels: LevelsDaily,
  freq: "weekly" | "monthly",
  start: ISODate,
  end: ISODate,
  cutoff: ISODate,
  keep: readonly C[],
): Frame<C> {
  const ps = periods(levels, freq, cutoff);
  const dates: ISODate[] = [];
  const labels: string[] = [];
  const cols = {} as Record<C, (number | null)[]>;
  for (const c of keep) cols[c] = [];
  for (let j = 1; j < ps.length; j++) {
    const p = ps[j]!;
    if (!p.complete || p.endDate > cutoff || p.endDate < start || p.endDate > end) continue;
    const prev = ps[j - 1]!;
    dates.push(p.endDate);
    labels.push(p.label);
    for (const c of keep) {
      const L = levels.columns[LEVEL_OF[c]];
      cols[c].push(100 * Math.log(L[p.endIndex]! / L[prev.endIndex]!));
    }
  }
  return { dates, labels, columns: cols };
}

/** The return frame for a selection at any explore frequency. */
export function selectReturns<C extends ReturnColumn>(
  returns: ReturnsDaily,
  levels: LevelsDaily,
  freq: ExploreFreq,
  start: ISODate,
  end: ISODate,
  cutoff: ISODate,
  keep: readonly C[],
): Frame<C> {
  if (freq === "daily") return sliceDaily(returns.dates, returns.columns, start, end, keep);
  return resampleReturns(levels, freq, start, end, cutoff, keep);
}
