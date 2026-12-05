import {
  crossCorr,
  mean,
  olsBeta1,
  olsBeta2,
  pearson,
  rollingCorr,
  selectReturns,
  spearman,
} from "../engine";
import {
  RETURN_COLUMNS,
  type DataBundle,
  type FactorId,
  type IndexId,
  type PairId,
  type ReturnColumn,
  type SeriesId,
} from "../types/contract";
import type { Filters } from "./mode";
import { FX_LABEL } from "../format/fx";

export { FX_LABEL } from "../format/fx";

export const ANNUAL_MESSAGE = "Annual figures exist only for the full sample (n = 10 years).";
export const FY_NEEDS_FULL_RANGE =
  "FY needs the full date range. Set the period back to Full sample (or press Reset) to use it.";
export const UNAVAILABLE = "Not available for this selection";
export const SHOCK_NOTE = "Daily shock-type data is unavailable. See Regimes for bucket-level results.";
export const seriesLabels: Record<SeriesId, string> = {
  brent_usd: "Brent (USD)",
  brent_inr: "Brent (INR)",
  usdinr: FX_LABEL,
  n50: "Nifty 50",
  n500: "Nifty 500",
};
export const seriesOrder = ["brent_usd", "brent_inr", "usdinr", "n50", "n500"] as const;

export function pairLabel(pair: PairId): string {
  const [a, b] = splitPair(pair);
  return seriesLabels[a] + " and " + seriesLabels[b];
}
export function splitPair(pair: PairId): [SeriesId, SeriesId] {
  return pair.split("__") as [SeriesId, SeriesId];
}
export function fromReturn(series: SeriesId): ReturnColumn {
  return `r_${series}`;
}
export function factors(filters: Filters): FactorId[] {
  if (filters.crude === "usd") return ["brent_usd", "usdinr"];
  if (filters.crude === "inr") return ["brent_inr", "usdinr"];
  return ["brent_usd", "brent_inr", "usdinr"];
}
export function indices(filters: Filters): IndexId[] {
  return filters.index === "both" ? ["n50", "n500"] : [filters.index];
}
export function factorPairs(filters: Filters): PairId[] {
  return factors(filters).flatMap((x) => indices(filters).map((y): PairId => `${x}__${y}`));
}

export function createSelection(data: DataBundle, filters: Filters) {
  const frequency = filters.freq;
  const frame =
    frequency === "annual_fy"
      ? null
      : selectReturns(
          data["returns_daily.json"],
          data["levels_daily.json"],
          frequency,
          filters.start,
          filters.end,
          data["meta.json"].analytical_cutoff,
          RETURN_COLUMNS,
        );
  const correlation = new Map<PairId, ReturnType<typeof correlationFor>>();
  const rolling = new Map<string, ReturnType<typeof rollingFor>>();
  const reg = new Map<IndexId, ReturnType<typeof betaFor>>();
  const lag = new Map<string, ReturnType<typeof leadFor>>();
  function vectors(pair: PairId): [(number | null)[], (number | null)[]] {
    const [x, y] = splitPair(pair);
    return [frame?.columns[fromReturn(x)] ?? [], frame?.columns[fromReturn(y)] ?? []];
  }
  function correlationFor(pair: PairId) {
    const [x, y] = vectors(pair);
    return { pearson: pearson(x, y), spearman: spearman(x, y) };
  }
  function rollingFor(pair: PairId, window: number) {
    return rollingCorr(...(vectors(pair) as [number[], number[]]), window);
  }
  function betaFor(index: IndexId) {
    return olsBeta2(
      frame?.columns[fromReturn(index)] ?? [],
      frame?.columns.r_brent_usd ?? [],
      frame?.columns.r_usdinr ?? [],
    );
  }
  function leadFor(pair: PairId, intraday: boolean) {
    const [x, y] = vectors(pair);
    const equity = splitPair(pair)[1];
    if (intraday && frequency === "daily" && frame && (equity === "n50" || equity === "n500")) {
      const daily = data["returns_daily.json"];
      const dates = new Set(frame.dates);
      return crossCorr(
        x,
        daily.columns[`r_${equity}_intraday`].filter((_, i) => dates.has(daily.dates[i]!)),
        20,
      );
    }
    return crossCorr(x, y, frequency === "weekly" ? 8 : 20);
  }
  function corr(pair: PairId) {
    if (!correlation.has(pair)) correlation.set(pair, correlationFor(pair));
    return correlation.get(pair)!;
  }
  function roll(pair: PairId, window: number) {
    const key = pair + ":" + window;
    if (!rolling.has(key)) rolling.set(key, rollingFor(pair, window));
    return rolling.get(key)!;
  }
  function beta(index: IndexId) {
    if (!reg.has(index)) reg.set(index, betaFor(index));
    return reg.get(index)!;
  }
  function lead(pair: PairId, intraday = false) {
    const key = pair + ":" + intraday;
    if (!lag.has(key)) lag.set(key, leadFor(pair, intraday));
    return lag.get(key)!;
  }
  function history(pair: PairId) {
    const result = roll(pair, 60);
    if (result.kind !== "ok") return null;
    const current = result.rho[result.last];
    if (current == null) return null;
    const values = result.rho.filter((point): point is number => point !== null).sort((a, b) => a - b);
    // Match the signed-off result's interpolation (q2 history, D-090).
    const quantile = (probability: number) => {
      const rank = (values.length - 1) * probability;
      const lower = Math.floor(rank);
      const first = values[lower]!,
        second = values[Math.ceil(rank)]!;
      return first + (second - first) * (rank - lower);
    };
    return {
      min: values[0]!,
      max: values.at(-1)!,
      mean: mean(values),
      p10: quantile(0.1),
      p90: quantile(0.9),
      percentile: mean(values.map((value) => Number(value <= current))),
    };
  }
  function sample() {
    if (!frame) return { filters, annual: true, pairs: [] };
    return {
      filters,
      annual: false,
      pairs: factorPairs(filters).map((pair) => {
        const [x, y] = vectors(pair);
        return {
          pair,
          ...corr(pair),
          beta: olsBeta1(y, x),
          lead: lead(pair),
          rolling: roll(pair, 60),
          history: history(pair),
          beta2: beta(splitPair(pair)[1] as IndexId),
        };
      }),
    };
  }
  return { frame, corr, roll, beta, lead, history, sample };
}
export type Selection = ReturnType<typeof createSelection>;
