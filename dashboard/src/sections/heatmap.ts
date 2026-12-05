import { disposeCharts, renderChart } from "../charts/base";
import { token } from "../charts/theme";
import { choose, crudeLabels, frequencyLabels } from "../components/filters";
import { chartData, el, fact, type Child } from "../components/dom";
import { section } from "../components/section";
import { chartValue } from "../format/chart";
import { ANNUAL_MESSAGE, factors, pairLabel, seriesLabels, seriesOrder } from "../state/selection";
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
type Cell = { pair: PairId; a: number; b: number; cell: CorrCell | null; reason: string | null };

export function renderHeatmap(context: Context): HTMLElement {
  const { data, facts, filters, explore, selection } = context;
  const file = data["results/q1_corr.json"];
  const view = section(
    "heatmap",
    "How strongly do the five series move together at each frequency?",
    "Correlation of returns (not prices). Blue means they tend to move together, red means opposite directions.",
    "Read across a row and down a column for a pair. The shading shows the direction and strength, and hatched cells have intervals that include zero or fail the annual threshold.",
  );
  const target = el("div");
  let freq = filters.freq,
    crude = filters.crude;
  const frequency = choose(
    "heatmap-frequency",
    "Heatmap frequency",
    freqOptions,
    frequencyLabels,
    freq,
    (value) => {
      freq = value;
      draw();
    },
  );
  const unit = choose("heatmap-crude", "Heatmap crude unit", crudeOptions, crudeLabels, crude, (value) => {
    crude = value;
    draw();
  });
  if (explore) frequency.input.disabled = true;
  view.body.append(el("div", "local-controls", frequency.label, unit.label), target);
  function draw() {
    const chartSource = explore ? "returns_daily.json#columns" : "results/q1_corr.json#frequencies." + freq;
    const caption = source(context, chartSource, true);
    const graph = el("div");
    const active = factors({ ...filters, crude });
    const disabled = seriesOrder.map(
      (id) => id.startsWith("brent") && !active.includes(id as "brent_usd" | "brent_inr"),
    );
    const cells: Cell[] = [];
    for (let b = 1; b < seriesOrder.length; b++)
      for (let a = 0; a < b; a++) {
        if (disabled[a] || disabled[b]) continue;
        const x = seriesOrder[a]!,
          y = seriesOrder[b]!,
          pair: PairId = `${x}__${y}`;
        if (!explore)
          cells.push({
            pair,
            a,
            b,
            cell: file.frequencies[freq].cells.find((cell) => cell.x === x && cell.y === y) ?? null,
            reason: null,
          });
        else if (selection.frame) {
          const { pearson, spearman } = selection.corr(pair);
          if (pearson.kind === "insufficient")
            cells.push({ pair, a, b, cell: null, reason: pearson.message });
          else {
            const ci = pearson.ci;
            cells.push({
              pair,
              a,
              b,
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
    const byPosition = new Map(cells.map((cell) => [cell.a + ":" + cell.b, cell]));
    const strongest = cells
      .filter(({ cell }) => cell && !cell.x.startsWith("n") && cell.y.startsWith("n"))
      .reduce<Cell | null>(
        (best, next) => (Math.abs(next.cell!.r) > (best ? Math.abs(best.cell!.r) : -1) ? next : best),
        null,
      );
    const title =
      strongest && !explore
        ? frequencyLabels[freq] + ": the strongest link is " + pairLabel(strongest.pair)
        : "Return correlations by pair";
    const grid = { left: 78, right: 10, top: 16, bottom: 56 };
    const plotData = seriesOrder.flatMap((_, b) =>
      seriesOrder.slice(0, b + 1).map((__, a) => {
        const cell = byPosition.get(a + ":" + b)?.cell;
        return {
          value: [a, b, cell?.r ?? 0],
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
      }),
    );
    const names = seriesOrder.map((id) => seriesLabels[id]);
    const axisNames = names.map((name) => name.replace(" ", "\n"));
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
    const problem = explore && !selection.frame ? ANNUAL_MESSAGE : cells.find((cell) => cell.reason)?.reason;
    const block = renderChart(graph, {
      id: "heatmap-chart",
      title,
      source: chartSource,
      caption,
      explore,
      ...(strongest?.cell?.fact_id && !explore ? { titleValue: fact(facts, strongest.cell.fact_id) } : {}),
      ...(problem ? { message: problem } : {}),
      options: {
        grid,
        tooltip: {
          trigger: "item",
          renderMode: "richText",
          confine: true,
          formatter: ({ value }: { value: number[] }) => {
            const entry = byPosition.get(value[0] + ":" + value[1]);
            return entry ? describe(entry) : "No separate comparison";
          },
        },
        xAxis: {
          type: "category",
          data: axisNames,
          axisLabel: { interval: 0, width: 58, overflow: "break" },
        },
        yAxis: { type: "category", inverse: true, data: names, axisLabel: { width: 68, overflow: "break" } },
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
      headers: ["Pair", "Pearson", "Fisher interval", "Spearman", "Observations", "Significance"],
      rows: () =>
        seriesOrder.flatMap((y, b) =>
          seriesOrder.slice(0, b + 1).map((x, a): Child[] => {
            const cell = byPosition.get(a + ":" + b)?.cell;
            return [
              seriesLabels[x] + " and " + seriesLabels[y],
              cell?.fact_id ? fact(facts, cell.fact_id) : chartValue("correlation", cell?.r),
              cell
                ? chartValue("correlation", cell.ci_lo) + " to " + chartValue("correlation", cell.ci_hi)
                : "—",
              chartValue("correlation", cell?.spearman),
              chartValue("count", cell?.n),
              cell ? (cell.sig ? "Significant" : "(n.s.)") : "—",
            ];
          }),
        ),
    });
    const plot = block.querySelector(".plot");
    if (plot) {
      const overlay = chartData(el("div", "heat-labels"), chartSource, explore);
      overlay.setAttribute("aria-hidden", "true");
      for (let b = 0; b < seriesOrder.length; b++)
        for (let a = 0; a < seriesOrder.length; a++) {
          const item = byPosition.get(a + ":" + b);
          const cell = item?.cell;
          const label = el(
            "span",
            cell?.sig && Math.abs(cell.r) >= 0.4 ? "light-label" : "",
            a > b ? "" : cell?.fact_id ? fact(facts, cell.fact_id) : chartValue("correlation", cell?.r),
            cell && !cell.sig ? el("small", "", "(n.s.)") : null,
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
    if (freq === "annual_fy" && !explore)
      graph.append(chartData(el("p", "source", "⚠ " + data["meta.json"].annual_caveat), chartSource));
    disposeCharts(target);
    target.replaceChildren(graph);
  }
  draw();
  return view.node;
}
