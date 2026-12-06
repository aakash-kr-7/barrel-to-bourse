import type { CustomSeriesOption } from "echarts/charts";
import { chartValue } from "../format/chart";
import type { FactKind } from "../types/contract";
import { token } from "./theme";

type NumberKind = FactKind | "return";
export interface Curve {
  label: string;
  values: (number | null)[];
  lo?: (number | null)[];
  hi?: (number | null)[];
  colour: string;
  dashed?: boolean;
  step?: boolean;
}
export interface Whisker {
  label: string;
  value: number | null;
  lo: number | null;
  hi: number | null;
  colour: string;
  shape?: "circle" | "diamond" | "square";
  dashed?: boolean;
  hollow?: boolean;
}

export const zero = () => ({
  symbol: "none",
  silent: true,
  label: { show: false },
  lineStyle: { color: token("axis"), type: "solid", width: 1 },
});

export function lineOptions(
  dates: (string | number)[],
  curves: Curve[],
  units: string,
  kind: NumberKind,
  options: {
    correlation?: boolean;
    zoom?: boolean;
    areas?: unknown[];
    marks?: unknown[];
    time?: boolean;
  } = {},
) {
  const timeValues = options.time ? dates.map((date) => Date.parse(String(date))) : null;
  const narrowTime = timeValues && (globalThis.innerWidth ?? 1440) < 700;
  const fullYears = timeValues && (timeValues.at(-1) ?? 0) - (timeValues[0] ?? 0) > 365 * 86_400_000;
  const timeLabel = (value: number) => {
    const date = new Date(value);
    return fullYears
      ? String(date.getUTCFullYear())
      : date.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
  };
  const zeroLine = { ...zero(), data: [{ yAxis: 0 }, ...(options.marks ?? [])] };
  // End labels of several lines can land on top of each other (P12 QA, FIX-LOOP-003):
  // rank the lines by their last value and spread the labels vertically in that order.
  const last = (values: (number | null)[]) => {
    for (let i = values.length - 1; i >= 0; i--) if (values[i] != null) return values[i]!;
    return null;
  };
  const labelled = curves.map((curve, index) => ({ index, end: last(curve.values) }));
  const ranked = labelled
    .filter((row) => row.end !== null)
    .sort((a, b) => (b.end as number) - (a.end as number))
    .map((row) => row.index);
  const offsetFor = (index: number): [number, number] => {
    const rank = ranked.indexOf(index);
    if (ranked.length < 2 || rank < 0) return [0, 0];
    return [0, Math.round((rank - (ranked.length - 1) / 2) * 14)];
  };
  const series = curves.flatMap((curve, index) => {
    const line = {
      type: "line",
      id: "curve-" + index,
      name: curve.label,
      data: timeValues ? curve.values.map((value, i) => [timeValues[i], value]) : curve.values,
      symbol: "none",
      connectNulls: false,
      step: curve.step ? "end" : false,
      lineStyle: { width: 2, type: curve.dashed ? "dashed" : "solid", color: curve.colour },
      itemStyle: { color: curve.colour },
      endLabel: {
        show: !narrowTime,
        formatter: () => curve.label,
        offset: offsetFor(index),
        color: token("ink"),
        fontSize: 12,
        width: 88,
        overflow: "break",
      },
      labelLayout: { moveOverlap: "shiftY" },
      ...(index === 0
        ? {
            markLine: zeroLine,
            markArea: { data: options.areas ?? [], label: { show: !narrowTime, color: token("ink-2") } },
          }
        : {}),
    };
    if (!curve.lo || !curve.hi) return [line];
    const band: CustomSeriesOption = {
      type: "custom",
      silent: true,
      data: [0],
      z: 1,
      clip: true,
      tooltip: { show: false },
      renderItem: (_params, api) => {
        const parts: {
          type: "polygon";
          shape: { points: number[][] };
          style: { fill: string; opacity: number };
        }[] = [];
        let upper: number[][] = [],
          lower: number[][] = [];
        const finish = () => {
          if (upper.length)
            parts.push({
              type: "polygon",
              shape: { points: upper.concat(lower.reverse()) },
              style: { fill: curve.colour, opacity: 0.12 },
            });
          upper = [];
          lower = [];
        };
        for (let i = 0; i < dates.length; i++) {
          const low = curve.lo?.[i],
            high = curve.hi?.[i];
          if (low == null || high == null) finish();
          else {
            upper.push(api.coord([timeValues?.[i] ?? i, high]));
            lower.push(api.coord([timeValues?.[i] ?? i, low]));
          }
        }
        finish();
        return { type: "group", children: parts };
      },
    };
    return [band, line];
  });
  return {
    useUTC: Boolean(timeValues),
    grid: {
      left: narrowTime ? 49 : 58,
      right: narrowTime ? 23 : 100,
      top: 36,
      bottom: options.zoom ? 62 : 40,
    },
    tooltip: {
      trigger: "axis",
      renderMode: "richText",
      confine: true,
      axisPointer: { type: "cross" },
      valueFormatter: (value: number | [number, number]) =>
        chartValue(kind, Array.isArray(value) ? value[1] : value),
    },
    xAxis: timeValues
      ? {
          type: "time",
          min: timeValues[0],
          max: timeValues.at(-1),
          ...(fullYears ? { minInterval: 365 * 86_400_000, splitNumber: 10 } : {}),
          axisLabel: { hideOverlap: true, showMinLabel: false, showMaxLabel: false, formatter: timeLabel },
        }
      : { type: "category", boundaryGap: false, data: dates, axisLabel: { hideOverlap: true } },
    yAxis: {
      type: "value",
      name: units,
      ...(options.correlation ? { min: -1, max: 1 } : {}),
      axisLabel: { formatter: (v: number) => chartValue(kind, v) },
    },
    dataZoom: options.zoom
      ? [
          {
            type: "slider",
            filterMode: "none",
            height: 16,
            bottom: 4,
            showDataShadow: false,
            brushSelect: false,
          },
        ]
      : [],
    series,
  };
}
export function lineRows(dates: (string | number)[], curves: Curve[], kind: NumberKind) {
  return dates.map((date, i) => [
    String(date),
    ...curves.flatMap((curve) => {
      const value = chartValue(kind, curve.values[i]);
      return curve.lo && curve.hi
        ? [value, chartValue(kind, curve.lo[i]), chartValue(kind, curve.hi[i])]
        : [value];
    }),
  ]);
}
export function lineHeaders(first: string, curves: Curve[]): string[] {
  return [
    first,
    ...curves.flatMap((curve) => (curve.lo && curve.hi ? [curve.label, "CI low", "CI high"] : [curve.label])),
  ];
}

export function whiskerOptions(rows: Whisker[], units: string, kind: NumberKind) {
  const series: CustomSeriesOption = {
    type: "custom",
    clip: true,
    encode: { x: [1, 2, 3], y: 0 },
    data: rows.map((row, i) => [i, row.value, row.lo ?? row.value, row.hi ?? row.value]),
    renderItem: (params, api) => {
      const row = rows[params.dataIndex]!;
      if (row.value === null) return;
      const mid = api.coord([api.value(1), api.value(0)]),
        lo = api.coord([api.value(2), api.value(0)]),
        hi = api.coord([api.value(3), api.value(0)]);
      const x = mid[0]!,
        y = mid[1]!;
      const style = { fill: row.hollow ? token("surface") : row.colour, stroke: row.colour, lineWidth: 2 };
      const marker =
        row.shape === "square"
          ? { type: "rect" as const, shape: { x: x - 4, y: y - 4, width: 8, height: 8 }, style }
          : row.shape === "diamond"
            ? {
                type: "polygon" as const,
                shape: {
                  points: [
                    [x, y - 5],
                    [x + 5, y],
                    [x, y + 5],
                    [x - 5, y],
                  ],
                },
                style,
              }
            : { type: "circle" as const, shape: { cx: x, cy: y, r: 4 }, style };
      return {
        type: "group",
        children: [
          {
            type: "line",
            shape: { x1: lo[0]!, x2: hi[0]!, y1: y, y2: y },
            style: { stroke: row.colour, lineWidth: 2, ...(row.dashed ? { lineDash: [6, 4] } : {}) },
          },
          marker,
        ],
      };
    },
  };
  return {
    grid: { left: 118, right: 24, top: 38, bottom: 30 },
    xAxis: {
      type: "value",
      name: units,
      nameLocation: "middle",
      nameGap: 26,
      axisLabel: { formatter: (v: number) => chartValue(kind, v), hideOverlap: true },
      ...(kind === "correlation" ? { min: -1, max: 1 } : {}),
    },
    yAxis: {
      type: "category",
      inverse: true,
      data: rows.map((row) => row.label),
      axisLabel: { width: 104, overflow: "break" },
    },
    tooltip: {
      trigger: "item",
      renderMode: "richText",
      confine: true,
      formatter: (p: { dataIndex: number }) => {
        const row = rows[p.dataIndex]!;
        return (
          row.label +
          "\n" +
          chartValue(kind, row.value) +
          " · likely range " +
          chartValue(kind, row.lo) +
          " to " +
          chartValue(kind, row.hi)
        );
      },
    },
    series: [
      series,
      { type: "scatter", symbolSize: 0, data: [], markLine: { ...zero(), data: [{ xAxis: 0 }] } },
    ],
  };
}
