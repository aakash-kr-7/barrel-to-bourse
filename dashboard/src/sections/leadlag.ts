import { disposeCharts, renderChart } from "../charts/base";
import { whiskerOptions, zero } from "../charts/options";
import { seriesColour, token } from "../charts/theme";
import { chartData, el, fact } from "../components/dom";
import { choose } from "../components/filters";
import { section } from "../components/section";
import { chartValue } from "../format/chart";
import { ANNUAL_MESSAGE, factors, indices, seriesLabels, UNAVAILABLE } from "../state/selection";
import { estimateDisclosure } from "../story/market";
import type { FactorId, IndexId, PairId } from "../types/contract";
import { source, type Context } from "./context";

const THREE_CLOCKS =
  "USD/INR is fixed around midday in India. Nifty normally closes at 15:30 IST. Brent is assessed later in the European trading day. The study uses observation dates and the exact time the Brent price became available is unknown.";
const returns = { close_to_close: "Close to close", open_to_close: "Open to close" } as const;

export function renderLeadLag(context: Context): HTMLElement {
  const { data, filters, facts, explore, selection } = context;
  const lagUnit = { daily: "trading days", weekly: "weeks", monthly: "months", annual_fy: "fiscal years" }[
    filters.freq
  ];
  const view = section(
    "leadlag",
    "Does crude or the rupee move first, or only at the same time?",
    `At lag 0, the returns share a date. Positive lags put crude or the currency first and negative lags put the Nifty first. Lags are measured in ${lagUnit}.`,
    "Compare each bar with the shaded reference band for all lags tested together. Open Go deeper for the overnight and intraday estimates.",
  );
  chartData(view.node.querySelector<HTMLElement>(".subtitle")!, "results/q3_leadlag.json#curves");
  const output = el("div");
  const depth = el("div", "leadlag-depth");
  const factorOptions = factors(filters);
  let factor: FactorId = factorOptions[0]!,
    index: IndexId = indices(filters).at(-1)!;
  let variant: keyof typeof returns = "close_to_close";
  const a = choose("lag-factor", "Factor", factorOptions, seriesLabels, factor, (value) => {
    factor = value;
    draw();
  });
  const b = choose("lag-index", "Index", indices(filters), seriesLabels, index, (value) => {
    index = value;
    draw();
  });
  const v = choose(
    "lag-variant",
    "Next-day index return",
    ["close_to_close", "open_to_close"],
    returns,
    variant,
    (value) => {
      variant = value;
      draw();
    },
  );
  v.input.disabled = filters.freq !== "daily";
  view.body.append(
    el(
      "div",
      "detail-exhibit",
      el(
        "p",
        "chart-reading",
        "Left: Nifty moves first. Zero: same observation date. Right: crude or the rupee moves first.",
      ),
      el("p", "chart-reading", THREE_CLOCKS),
      el("div", "local-controls", a.label, b.label, v.label),
      output,
    ),
    depth,
  );
  function draw() {
    disposeCharts(output);
    disposeCharts(depth);
    output.replaceChildren();
    depth.replaceChildren();
    const path = explore ? "returns_daily.json#columns" : "results/q3_leadlag.json#curves";
    const pair: PairId = `${factor}__${index}`;
    const stored = data["results/q3_leadlag.json"].curves.find(
      (row) => row.x === factor && row.y === index && row.freq === filters.freq && row.y_return === variant,
    );
    const sample = explore && selection.frame ? selection.lead(pair, variant === "open_to_close") : null;
    const lags =
      sample?.kind === "ok"
        ? sample.lags
        : stored && !explore
          ? stored.k.map((k, i) => ({ k, rho: stored.rho[i] ?? null, n: stored.n[i] ?? 0 }))
          : [];
    const band = !explore ? stored?.maxstat_band : undefined;
    const outsideBand = (rho: number | null) => band !== undefined && rho !== null && Math.abs(rho) > band;
    const equityFirst =
      factor !== "usdinr" &&
      filters.freq === "daily" &&
      variant === "close_to_close" &&
      [-14, -15].every((k) => outsideBand(lags.find((row) => row.k === k)?.rho ?? null));
    const pw = lags.map((row, i) => ({
      low: !explore ? stored?.pw_lo[i] : row.n ? -1.96 / Math.sqrt(row.n) : null,
      high: !explore ? stored?.pw_hi[i] : row.n ? 1.96 / Math.sqrt(row.n) : null,
    }));
    const max =
      Math.max(band ?? 0, ...lags.map((row) => Math.abs(row.rho ?? 0)), ...pw.map((row) => row.high ?? 0)) *
        1.2 || 1;
    const title = "Correlation across lags for " + seriesLabels[factor] + " and " + seriesLabels[index];
    const left = el("div");
    const problem =
      explore && !selection.frame
        ? ANNUAL_MESSAGE
        : sample?.kind === "insufficient"
          ? sample.message
          : !lags.length
            ? UNAVAILABLE
            : null;
    renderChart(left, {
      id: "leadlag-chart",
      title,
      source: path,
      caption: source(context, path, factor === "usdinr"),
      explore,
      ...(problem ? { message: problem } : {}),
      ...(lags.length
        ? {
            options: {
              grid: { left: 62, right: 24, top: 30, bottom: 60 },
              xAxis: {
                type: "category",
                name: "Timing difference (" + lagUnit + ")",
                nameLocation: "middle",
                nameGap: 32,
                data: lags.map((row) => chartValue("lag", row.k)),
                axisLabel: { hideOverlap: true, interval: (index: number) => lags[index]!.k % 5 === 0 },
              },
              yAxis: {
                type: "value",
                name: "Correlation",
                min: -max,
                max,
                axisLabel: { formatter: (value: number) => chartValue("correlation", value) },
              },
              tooltip: {
                trigger: "item",
                renderMode: "richText",
                confine: true,
                formatter: (item: { dataIndex: number; seriesType: string }) => {
                  const row = lags[item.dataIndex];
                  if (!row || item.seriesType !== "bar") return "";
                  return (
                    chartValue("lag", row.k) +
                    " · " +
                    chartValue("correlation", row.rho) +
                    " · n = " +
                    chartValue("count", row.n) +
                    (row.k === 1 && filters.freq === "daily"
                      ? "\n" + THREE_CLOCKS.replaceAll(". ", ".\n")
                      : "")
                  );
                },
              },
              series: [
                {
                  type: "bar",
                  barMaxWidth: "70%",
                  data: lags.map((row) => {
                    const outside = outsideBand(row.rho);
                    const highlight = row.k === 0 || row.k === 1;
                    const equity = equityFirst && (row.k === -14 || row.k === -15);
                    return {
                      value: row.rho,
                      itemStyle: {
                        color: seriesColour(factor),
                        opacity: highlight || equity ? 1 : 0.43,
                        borderWidth: outside || highlight || equity ? 2 : 0,
                        borderColor: token(highlight ? "ink" : "ink-2"),
                        borderRadius: (row.rho ?? 0) < 0 ? [0, 0, 4, 4] : [4, 4, 0, 0],
                      },
                      label: outside
                        ? {
                            show: true,
                            formatter: "*",
                            color: token("ink"),
                            position: (row.rho ?? 0) < 0 ? "bottom" : "top",
                          }
                        : undefined,
                    };
                  }),
                  markLine: { ...zero(), data: [{ yAxis: 0 }] },
                  markArea:
                    band === undefined
                      ? undefined
                      : {
                          silent: true,
                          itemStyle: { color: token("accent-wash") },
                          data: [[{ yAxis: -band }, { yAxis: band }]],
                        },
                },
                ...(["low", "high"] as const).map((key) => ({
                  type: "line",
                  symbol: "none",
                  silent: true,
                  data: pw.map((row) => row[key]),
                  lineStyle: { width: 1, type: "dotted", color: token("ink-3") },
                })),
              ],
            },
          }
        : {}),
      headers: [
        `Lag (${lagUnit})`,
        "Correlation (unitless)",
        "Observations",
        "Single-lag low",
        "Single-lag high",
      ],
      rows: () =>
        lags.map((row, i) => [
          chartValue("lag", row.k),
          stored?.fact_ids[String(row.k)] && !explore
            ? fact(facts, stored.fact_ids[String(row.k)])
            : chartValue("correlation", row.rho),
          chartValue("count", row.n),
          chartValue("correlation", pw[i]?.low),
          chartValue("correlation", pw[i]?.high),
        ]),
    });
    if (!explore && stored && lags.length) {
      const quick = el(
        "div",
        "lag-readouts",
        ...([0, 1] as const).flatMap((k) => {
          const id = stored.fact_ids[String(k)];
          const row = lags.find((entry) => entry.k === k);
          if (!row || !id) return [];
          return [
            el(
              "article",
              "lag-readout",
              el("h4", "", k === 0 ? "Same period · lag 0" : "Factor one period earlier · lag +1"),
              estimateDisclosure(facts, id),
              band === undefined
                ? null
                : el(
                    "p",
                    "source",
                    outsideBand(row.rho) ? "Outside the band for all lags" : "Inside the band for all lags",
                  ),
            ),
          ];
        }),
      );
      left.prepend(chartData(quick, path));
    }
    if (equityFirst) {
      left.append(
        chartData(
          el(
            "p",
            "lag-interpretation",
            "The marked Brent comparisons put equities first by about three trading weeks. They are historical associations.",
          ),
          path,
        ),
      );
    }
    if (lags.length && filters.freq === "daily") {
      const clock = el("button", "read-button", "Why lag +1?");
      clock.type = "button";
      const note = el("p", "read-panel", THREE_CLOCKS);
      note.id = "three-clocks";
      note.hidden = true;
      clock.setAttribute("aria-expanded", "false");
      clock.setAttribute("aria-controls", note.id);
      clock.addEventListener("click", () => {
        note.hidden = !note.hidden;
        clock.setAttribute("aria-expanded", String(!note.hidden));
      });
      clock.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !note.hidden) {
          note.hidden = true;
          clock.setAttribute("aria-expanded", "false");
        }
      });
      left.append(chartData(el("div", "", clock, note), path));
    }
    left.append(
      el(
        "p",
        "source",
        explore
          ? "The reference band for all lags is available for the full sample."
          : "Dotted lines: single-lag band, for reference only.",
      ),
    );
    if (!explore && band !== undefined)
      left.append(
        chartData(
          el(
            "p",
            "source",
            "Shading shows the reference band when all lags are tested together. Stars mark bars outside it.",
          ),
          path,
        ),
      );
    output.append(left);
    const tzPath = "results/q3_tz_split.json#rows";
    const rows = data["results/q3_tz_split.json"].rows.filter(
      (row) => row.test === "tz_split" && row.y === index,
    );
    const whiskers = rows.map((row) => ({
      label: row.component + " and " + seriesLabels[row.x],
      value: row.beta,
      lo: row.ci_lo,
      hi: row.ci_hi,
      colour: seriesColour(row.x),
    }));
    const right = el("div");
    renderChart(right, {
      id: "timezone-chart",
      title: "Where does the next-day move happen?",
      source: tzPath,
      caption:
        source(context, tzPath, true).replace(/\.$/, "") +
        ". Overnight = previous close to today's open; intraday = open to close.",
      ...(rows.length ? { options: whiskerOptions(whiskers, "Beta", "beta") } : { message: UNAVAILABLE }),
      headers: ["Factor and timing", "Sensitivity", "Likely range", "Observations"],
      rows: () =>
        rows.map((row, i) => [
          whiskers[i]!.label,
          fact(facts, row.fact_id),
          fact(facts, row.fact_id, true),
          chartValue("count", row.n),
        ]),
    });
    if (explore)
      right.append(
        el("p", "source", "Signed-off result (full sample); not recomputed for the selected period."),
      );
    depth.append(right);
  }
  draw();
  return view.node;
}
