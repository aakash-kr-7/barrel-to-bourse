import { renderChart } from "../charts/base";
import { seriesColour, token } from "../charts/theme";
import { chartData, el, estimate, table } from "../components/dom";
import { frequencyLabels } from "../components/filters";
import { fixedNote, section } from "../components/section";
import { chartValue } from "../format/chart";
import { seriesLabels } from "../state/selection";
import { source, type Context } from "./context";
import { curves, range, whiskers } from "./result-charts";

export function renderSpread(context: Context): HTMLElement {
  const { data, facts, explore } = context;
  const view = section(
    "spread",
    "Does the Nifty 500 react differently from the Nifty 50?",
    "We compare the two indices on the same days, so any difference is not an artefact of different samples.",
    "Start with the paired difference and its interval. Sector weights provide context for interpreting the comparison.",
  );
  const file = data["results/q4_spread.json"],
    path = "results/q4_spread.json";
  view.body.append(fixedNote(explore) ?? el("span"));
  const lead = el("div", "detail-exhibit");
  const differences = file.diff_boot.filter((row) => row.freq === "daily");
  whiskers(
    lead,
    context,
    "spread-daily-gap",
    "The broad-market and large-cap estimates were close",
    path + "#diff_boot",
    differences.map(({ factor, diff }) => ({
      label: seriesLabels[factor],
      value: diff.value,
      lo: diff.ci_lo,
      hi: diff.ci_hi,
      colour: seriesColour(factor),
      factId: diff.fact_id,
      n: diff.n,
    })),
    "beta",
    "Nifty 500 minus Nifty 50 sensitivity",
    true,
  );
  view.body.append(lead);
  const paired = el("div", "small-grid");
  for (const x of ["brent_usd", "usdinr"] as const) {
    const diff = file.diff_boot.find((row) => row.factor === x && row.freq === "daily")?.diff;
    whiskers(
      paired,
      context,
      "spread-paired-" + x,
      "Same-day betas to " + seriesLabels[x],
      path + "#betas",
      [
        ...file.betas
          .filter((row) => row.factor === x && row.freq === "daily" && row.y !== "spread")
          .map((row) => ({
            label: row.y === "n50" ? "Nifty 50" : "Nifty 500",
            value: row.beta,
            lo: row.ci_lo,
            hi: row.ci_hi,
            colour: seriesColour(x),
            dashed: row.y === "n500",
            factId: row.fact_id,
            n: row.n,
          })),
        ...(diff
          ? [
              {
                label: "Nifty 500 − Nifty 50",
                value: diff.value,
                lo: diff.ci_lo,
                hi: diff.ci_hi,
                colour: token("ink"),
                shape: "square" as const,
                factId: diff.fact_id,
                n: diff.n,
              },
            ]
          : []),
      ],
      "beta",
      "Beta (% per %)",
      x === "usdinr",
    );
  }
  const rows = file.spread_corr.filter((row) => row.freq !== "annual_cy");
  lead.append(paired);
  view.body.append(
    el(
      "div",
      "table-scroll",
      table(
        "Correlation of the Nifty return spread with crude and the rupee",
        ["Frequency", "Factor", "Correlation and interval"],
        rows.map((row) => [
          frequencyLabels[row.freq],
          seriesLabels[row.factor],
          estimate(facts, row.r, true),
        ]),
      ),
    ),
    el("p", "source", source(context, path + "#spread_corr", true)),
    chartData(el("p", "source", "⚠ " + data["meta.json"].annual_caveat), path + "#spread_corr"),
  );
  const sectors = file.sector_weights.rows;
  const title = "Sector weights (context, 30 Nov 2026 factsheet)";
  const sectorChart = renderChart(view.body, {
    id: "sector-weights",
    title,
    source: path + "#sector_weights",
    caption:
      "Source: " +
      file.sector_weights.source +
      "; analysis: " +
      path +
      ". Context for interpretation only; weights at one date do not establish why the indices differ.",
    ...(sectors.length
      ? {
          options: {
            grid: { left: 126, right: 68, top: 16, bottom: 34 },
            tooltip: {
              trigger: "axis",
              renderMode: "richText",
              confine: true,
              valueFormatter: (v: number) => chartValue("probability", v),
            },
            xAxis: {
              type: "value",
              min: 0,
              axisLabel: { formatter: (v: number) => chartValue("probability", v) },
            },
            yAxis: {
              type: "category",
              inverse: true,
              data: sectors.map((row) => row.sector),
              axisLabel: { interval: 0, width: 110, overflow: "truncate" },
            },
            series: (["n50", "n500"] as const).map((y) => ({
              type: "bar",
              name: seriesLabels[y],
              barMaxWidth: 9,
              data: sectors.map((row) => row[y].value),
              itemStyle: {
                color: seriesColour(y),
                opacity: y === "n500" ? 0.4 : 1,
                borderWidth: y === "n500" ? 1 : 0,
                borderColor: token("ink"),
                borderRadius: [0, 4, 4, 0],
              },
              label: {
                show: true,
                position: "right",
                color: token("ink"),
                formatter: (item: { dataIndex: number }) => {
                  const id = sectors[item.dataIndex]?.[y].fact_id;
                  return id ? facts.display(id) : "—";
                },
              },
            })),
          },
        }
      : { message: "Sector weights are unavailable." }),
    headers: ["Sector", "Nifty 50", "Nifty 500"],
    rows: () => sectors.map((row) => [row.sector, estimate(facts, row.n50), estimate(facts, row.n500)]),
  });
  sectorChart.classList.add("sector-chart");
  chartData(sectorChart.querySelector("h3")!, path + "#sector_weights.as_of");
  const rolling = file.rolling,
    dates = range(context, rolling.dates);
  const grid = el("div", "small-grid");
  for (const row of rolling.series) {
    const title = "Rolling spread beta to " + seriesLabels[row.factor];
    curves(
      grid,
      context,
      "spread-rolling-" + row.factor,
      title,
      path + "#rolling",
      dates.dates,
      [
        {
          label: seriesLabels[row.factor],
          colour: seriesColour(row.factor),
          values: dates.slice(row.beta),
          lo: dates.slice(row.lo),
          hi: dates.slice(row.hi),
        },
      ],
      "beta",
      "Beta (% per %)",
      row.factor === "usdinr",
    );
  }
  view.body.append(grid);
  return view.node;
}
