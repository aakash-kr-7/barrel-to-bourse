import { disposeCharts, renderChart } from "../charts/base";
import { token } from "../charts/theme";
import { choose, crudeLabels, frequencyLabels, segments } from "../components/filters";
import { chartData, el, fact } from "../components/dom";
import { horizonChart } from "../components/horizons";
import { section } from "../components/section";
import { chartValue } from "../format/chart";
import { ANNUAL_MESSAGE, createSelection, factors, pairLabel, seriesOrder } from "../state/selection";
import type { CorrCell, PairId } from "../types/contract";
import { source, type Context } from "./context";

const edges = [-1, -0.6, -0.4, -0.3, -0.2, -0.1, 0.1, 0.2, 0.3, 0.4, 0.6, 1];
const fills = [
  "neg-3",
  "neg-2",
  "neg-1",
  "neg-0b",
  "neg-0a",
  "mid",
  "pos-0a",
  "pos-0b",
  "pos-1",
  "pos-2",
  "pos-3",
];
const freqOptions = ["daily", "weekly", "monthly", "annual_fy"] as const;
const crudeOptions = ["usd", "inr", "both"] as const;
type Cell = { pair: PairId; cell: CorrCell | null; reason: string | null };

export function renderHeatmap(context: Context): HTMLElement {
  const { data, facts, filters, explore, selection } = context;
  const file = data["results/q1_corr.json"];
  const view = section(
    "heatmap",
    "How strongly do the five series move together at each frequency?",
    "Blue means the returns tend to move together. Red means they tend to move in opposite directions.",
    "Each tile compares one pair. Hatched cells have intervals that include zero or fail the annual threshold. Open the data table for intervals and observations.",
  );
  const target = el("div");
  let freq = filters.freq,
    crude = filters.crude;
  const meta = data["meta.json"];
  const customRange = filters.start !== meta.analysis_start || filters.end !== meta.analytical_cutoff;
  const frequency = segments(
    "heatmap-frequency",
    "Heatmap frequency",
    freqOptions,
    frequencyLabels,
    (value) => {
      freq = value;
      frequency.update(freq, customRange && freq !== "annual_fy" ? "annual_fy" : undefined);
      draw();
    },
  );
  frequency.update(freq, customRange && freq !== "annual_fy" ? "annual_fy" : undefined);
  const unit = choose("heatmap-crude", "Heatmap crude unit", crudeOptions, crudeLabels, crude, (value) => {
    crude = value;
    draw();
  });
  view.body.append(
    el(
      "div",
      "detail-exhibit",
      el("div", "local-controls", frequency.node, unit.label),
      target,
      horizonChart(facts, meta.annual_caveat),
    ),
  );
  function draw() {
    const recompute = explore && (freq !== "annual_fy" || customRange);
    const activeSelection =
      freq === filters.freq ? selection : recompute ? createSelection(data, { ...filters, freq }) : null;
    const chartSource = recompute ? "returns_daily.json#columns" : "results/q1_corr.json#frequencies." + freq;
    const caption = source(context, chartSource, true);
    const graph = el("div");
    const active = [...factors({ ...filters, crude }), "n50", "n500"];
    const series = seriesOrder.filter((id) => active.includes(id));
    const cells: Cell[] = [];
    for (let b = 1; b < series.length; b++)
      for (let a = 0; a < b; a++) {
        const x = series[a]!,
          y = series[b]!,
          pair: PairId = `${x}__${y}`;
        if (!recompute)
          cells.push({
            pair,
            cell: file.frequencies[freq].cells.find((cell) => cell.x === x && cell.y === y) ?? null,
            reason: null,
          });
        else if (activeSelection?.frame) {
          const { pearson, spearman } = activeSelection.corr(pair);
          if (pearson.kind === "insufficient") cells.push({ pair, cell: null, reason: pearson.message });
          else {
            const ci = pearson.ci;
            cells.push({
              pair,
              reason: null,
              cell: {
                x,
                y,
                r: pearson.r,
                ci_lo: ci?.lo ?? pearson.r,
                ci_hi: ci?.hi ?? pearson.r,
                ci_method: "fisher",
                boot_lo: null,
                boot_hi: null,
                n: pearson.n,
                spearman: spearman.kind === "ok" ? spearman.r : null,
                sig: Boolean(ci && (ci.lo > 0 || ci.hi < 0)),
                fact_id: null,
              },
            });
          }
        }
      }
    const strongest = cells
      .filter(({ cell }) => cell && !cell.x.startsWith("n") && cell.y.startsWith("n"))
      .reduce<Cell | null>(
        (best, next) => (Math.abs(next.cell!.r) > (best ? Math.abs(best.cell!.r) : -1) ? next : best),
        null,
      );
    const title =
      strongest && !recompute
        ? frequencyLabels[freq] + ": the strongest link is " + pairLabel(strongest.pair)
        : "Return correlations by pair";
    const columns = 2;
    const rowCount = Math.ceil(cells.length / columns);
    const plotData = cells.map(({ cell }, index) => {
      return {
        value: [index % columns, Math.floor(index / columns), cell?.r ?? 0],
        itemStyle: cell
          ? {
              borderColor: token("surface"),
              borderWidth: 2,
              opacity: cell.sig ? 1 : 0.35,
              ...(!cell.sig
                ? {
                    decal: {
                      symbol: "rect",
                      color: token("ink-3"),
                      dashArrayX: [1, 0],
                      dashArrayY: [1, 5],
                      rotation: Math.PI / 4,
                    },
                  }
                : {}),
            }
          : { color: token("surface"), borderColor: token("hairline"), borderWidth: 1 },
      };
    });
    const describe = ({ pair, cell, reason }: Cell) => {
      if (!cell) return pairLabel(pair) + " · " + (reason ?? "Not available");
      return (
        pairLabel(pair) +
        ", " +
        frequencyLabels[freq].toLowerCase() +
        ": r = " +
        (cell.fact_id ? facts.display(cell.fact_id) : chartValue("correlation", cell.r)) +
        "; 95% CI " +
        chartValue("correlation", cell.ci_lo) +
        " to " +
        chartValue("correlation", cell.ci_hi) +
        " (Fisher)" +
        (cell.boot_lo === null
          ? ""
          : "; bootstrap CI " +
            chartValue("correlation", cell.boot_lo) +
            " to " +
            chartValue("correlation", cell.boot_hi)) +
        "; Spearman " +
        chartValue("correlation", cell.spearman) +
        "; n = " +
        chartValue("count", cell.n)
      );
    };
    const problem =
      recompute && !activeSelection?.frame ? ANNUAL_MESSAGE : cells.find((cell) => cell.reason)?.reason;
    const block = renderChart(graph, {
      id: "heatmap-chart",
      title,
      source: chartSource,
      caption,
      explore: recompute,
      height: rowCount * 74,
      ...(strongest?.cell?.fact_id && !recompute ? { titleValue: fact(facts, strongest.cell.fact_id) } : {}),
      ...(problem ? { message: problem } : {}),
      ...(rowCount
        ? {
            options: {
              grid: { left: 0, right: 0, top: 0, bottom: 0 },
              tooltip: {
                trigger: "item",
                renderMode: "richText",
                confine: true,
                formatter: ({ value }: { value: number[] }) => {
                  const entry = cells[value[1]! * columns + value[0]!];
                  return entry ? describe(entry) : "No separate comparison";
                },
              },
              xAxis: { type: "category", show: false, data: Array.from({ length: columns }, (_, i) => i) },
              yAxis: {
                type: "category",
                show: false,
                inverse: true,
                data: Array.from({ length: rowCount }, (_, i) => i),
              },
              visualMap: {
                type: "piecewise",
                show: false,
                dimension: 2,
                pieces: fills.map((fill, i) => ({
                  gte: edges[i],
                  [i === fills.length - 1 ? "lte" : "lt"]: edges[i + 1],
                  color: token("div-" + fill),
                })),
              },
              series: [{ type: "heatmap", data: plotData }],
            },
          }
        : {}),
      headers: ["Pair", "Pearson", "Fisher interval", "Spearman", "Observations", "Significance"],
      rows: () =>
        cells.map(({ pair, cell }) => [
          pairLabel(pair),
          cell?.fact_id ? fact(facts, cell.fact_id) : chartValue("correlation", cell?.r),
          cell ? chartValue("correlation", cell.ci_lo) + " to " + chartValue("correlation", cell.ci_hi) : "—",
          chartValue("correlation", cell?.spearman),
          chartValue("count", cell?.n),
          cell ? (cell.sig ? "Significant" : "(n.s.)") : "—",
        ]),
    });
    const plot = block.querySelector(".plot");
    if (plot) {
      const overlay = chartData(el("div", "heat-labels"), chartSource, recompute);
      overlay.setAttribute("aria-hidden", "true");
      overlay.style.setProperty("--heat-rows", String(rowCount));
      for (const { pair, cell } of cells) {
        const label = el(
          "span",
          cell?.sig && Math.abs(cell.r) >= 0.4 ? "light-label" : "",
          el("span", "heat-pair", pairLabel(pair)),
          el(
            "span",
            "heat-value",
            cell?.fact_id ? fact(facts, cell.fact_id) : chartValue("correlation", cell?.r),
            cell && !cell.sig ? el("small", "", " (n.s.)") : null,
          ),
        );
        overlay.append(label);
      }
      const shell = el("div", "heat-plot-shell", overlay);
      plot.before(shell);
      shell.append(plot);
    }
    const legend = chartData(el("div", "heat-legend"), chartSource);
    for (let i = 0; i < fills.length; i++) {
      const label = el(
        "span",
        "",
        [0, 1, 2, 4, 5, 7, 9, 10].includes(i) ? chartValue("correlation", i === 5 ? 0 : edges[i]) : "",
      );
      label.style.setProperty("--swatch", token("div-" + fills[i]));
      legend.append(label);
    }
    legend.append(el("span", "", "+1"));
    graph.append(legend);
    if (freq === "annual_fy" && !recompute)
      graph.append(chartData(el("p", "source", "⚠ " + data["meta.json"].annual_caveat), chartSource));
    disposeCharts(target);
    target.replaceChildren(graph);
  }
  draw();
  return view.node;
}
