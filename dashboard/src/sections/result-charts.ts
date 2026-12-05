import { renderChart } from "../charts/base";
import {
  lineHeaders,
  lineOptions,
  lineRows,
  whiskerOptions,
  type Curve,
  type Whisker,
} from "../charts/options";
import { fact, type Child } from "../components/dom";
import { chartValue } from "../format/chart";
import { UNAVAILABLE } from "../state/selection";
import type { FactKind } from "../types/contract";
import { source, type Context } from "./context";

type Kind = FactKind | "return";
export type ResultWhisker = Whisker & { factId?: string | null; n?: number | null };

export function whiskers(
  parent: HTMLElement,
  context: Context,
  id: string,
  title: string,
  file: string,
  marks: ResultWhisker[],
  kind: Kind,
  units: string,
  fx = false,
): void {
  renderChart(parent, {
    id,
    title,
    source: file,
    caption: source(context, file, fx),
    // About 44 px per row keeps three-line category labels apart (P12 QA, FIX-LOOP-004).
    ...(marks.length >= 5 ? { height: Math.max(260, 70 + marks.length * 44) } : {}),
    ...(marks.some((row) => row.value !== null)
      ? { options: whiskerOptions(marks, units, kind) }
      : { message: UNAVAILABLE }),
    headers: ["Measure", "Estimate", "Interval", "Observations"],
    rows: () =>
      marks.map((row): Child[] => [
        row.label,
        row.factId ? fact(context.facts, row.factId) : chartValue(kind, row.value),
        row.factId
          ? fact(context.facts, row.factId, true)
          : chartValue(kind, row.lo) + " to " + chartValue(kind, row.hi),
        chartValue("count", row.n),
      ]),
  });
}

export function curves(
  parent: HTMLElement,
  context: Context,
  id: string,
  title: string,
  file: string,
  dates: (string | number)[],
  series: Curve[],
  kind: Kind,
  units: string,
  fx = false,
  dateHeading = "Date",
  areas?: unknown[],
): void {
  renderChart(parent, {
    id,
    title,
    source: file,
    caption: source(context, file, fx),
    ...(dates.length && series.some((line) => line.values.some((value) => value !== null))
      ? { options: lineOptions(dates, series, units, kind, areas ? { areas } : {}) }
      : { message: UNAVAILABLE }),
    headers: lineHeaders(dateHeading, series),
    rows: () => lineRows(dates, series, kind),
  });
}

export function range(
  context: Context,
  dates: string[],
): { dates: string[]; slice: (column: (number | null)[]) => (number | null)[] } {
  const keep: number[] = [];
  for (const [i, date] of dates.entries())
    if (!context.explore || (date >= context.filters.start && date <= context.filters.end)) keep.push(i);
  return { dates: keep.map((i) => dates[i]!), slice: (column) => keep.map((i) => column[i] ?? null) };
}
