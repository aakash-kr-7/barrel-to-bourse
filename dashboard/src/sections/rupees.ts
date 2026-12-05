import { renderChart } from "../charts/base";
import { seriesColour, token } from "../charts/theme";
import { el, estimate, fact, type Child, table } from "../components/dom";
import { fixedNote, section } from "../components/section";
import { chartValue } from "../format/chart";
import { indices, seriesLabels } from "../state/selection";
import type { Spec } from "../types/contract";
import { source, type Context } from "./context";
import { curves, range, whiskers } from "./result-charts";

const modelNames: Record<Spec, string> = {
  brent_usd_only: "Brent (USD) only",
  brent_inr_only: "Brent (INR) only",
  usdinr_only: "USD/INR only",
  two_factor: "Two-factor",
};

export function renderRupees(context: Context): HTMLElement {
  const { data, facts, filters, explore } = context;
  const view = section(
    "rupees",
    "Is crude priced in rupees a better signal than crude priced in dollars?",
    "Brent in rupees is Brent in dollars plus the rupee move. We test whether splitting it into its two parts explains equities better.",
    "If almost all of rupee-priced crude's variation comes from dollar crude, then 'crude in rupees' mostly repeats 'crude in dollars', and the rupee's own signal is diluted.",
  );
  view.body.append(fixedNote(explore) ?? el("span"));
  const models = data["results/q5_models.json"];
  const modelPath = "results/q5_models.json#models";
  const modelGrid = el("div", "split-grid");
  const frequency = explore || filters.freq === "annual_fy" ? "daily" : filters.freq;
  for (const y of indices(filters)) {
    const rows = models.models.filter((entry) => entry.y === y && entry.freq === frequency);
    const best = rows
      .filter((entry) => entry.aic.value !== null)
      .reduce<number | null>((min, entry) => Math.min(min ?? Infinity, entry.aic.value!), null);
    const Wald = models.tests.find(
      (entry) => entry.y === y && entry.freq === frequency && entry.test === "wald_equal_betas",
    );
    const comparison = el(
      "article",
      "result-table model-table",
      el("h3", "", "Compare models for " + seriesLabels[y]),
    );
    const rowsText = rows.map((row): Child[] => {
      const id = row.r2.fact_id;
      const observations = el("span", "fact", id ? facts.partDisplay(id, "n") : "—");
      if (id) {
        observations.dataset.factId = id;
        observations.dataset.factPart = "n";
      }
      return [
        modelNames[row.spec] + (row.aic.value !== null && row.aic.value === best ? " · ✓ lowest AIC" : ""),
        ...[row.r2, row.adj_r2, row.aic, row.bic, row.oos_r2].map((entry) => fact(facts, entry.fact_id)),
        observations,
      ];
    });
    comparison.append(
      el(
        "div",
        "table-scroll",
        table(
          "Model comparison",
          ["Model", "R²", "Adj. R²", "AIC", "BIC", "Out-of-sample R²", "Observations"],
          rowsText,
        ),
      ),
    );
    if (Wald)
      comparison.append(
        el(
          "p",
          "",
          "Wald test that crude and the rupee have equal coefficients: ",
          Wald.stat.fact_id ? el("span", "", "χ² ", estimate(facts, Wald.stat), ", ") : null,
          "p ",
          estimate(facts, Wald.p),
        ),
      );
    comparison.append(el("p", "source", source(context, modelPath, true)));
    modelGrid.append(comparison);
    whiskers(
      modelGrid,
      context,
      "q5-coefficients-" + y,
      "HAC coefficient intervals for " + seriesLabels[y],
      modelPath,
      rows.flatMap((row) =>
        row.coefs.map((coef) => ({
          label: (row.spec === "two_factor" ? "Two-factor: " : "") + seriesLabels[coef.term],
          value: coef.beta,
          lo: coef.ci_lo,
          hi: coef.ci_hi,
          factId: coef.fact_id,
          n: row.n,
          colour: seriesColour(coef.term),
          shape:
            coef.term === "brent_inr"
              ? ("diamond" as const)
              : coef.term === "usdinr"
                ? ("square" as const)
                : ("circle" as const),
        })),
      ),
      "beta",
      "% per one percent move",
      true,
    );
  }
  view.body.append(modelGrid);
  const variance = data["results/q5_variance.json"],
    vPath = "results/q5_variance.json#share_oil";
  const values = [variance.share_oil.value, variance.share_fx.value];
  const varianceChart = renderChart(view.body, {
    id: "variance",
    title: "How much of rupee-priced crude's variation comes from oil?",
    source: vPath,
    caption: source(context, vPath, true),
    compact: true,
    ...(values.some((value) => value === null)
      ? { message: "Variance shares are unavailable." }
      : {
          options: {
            grid: { left: 18, right: 22, top: 22, bottom: 30 },
            xAxis: {
              type: "value",
              min: 0,
              max: 1,
              axisLabel: { formatter: (v: number) => chartValue("probability", v) },
            },
            yAxis: { type: "category", data: ["Variance"], show: false },
            tooltip: {
              trigger: "item",
              renderMode: "richText",
              valueFormatter: (v: number) => chartValue("probability", v),
            },
            series: values.map((value, i) => ({
              type: "bar",
              stack: "variance",
              name: i ? "Rupee share" : "Oil share",
              data: [value],
              barWidth: 24,
              itemStyle: {
                color: seriesColour(i ? "usdinr" : "brent_usd"),
                borderColor: token("surface"),
                borderWidth: 2,
              },
            })),
          },
        }),
    headers: ["Quantity", "Share"],
    rows: () => [
      [
        "Brent (INR) variance",
        el(
          "span",
          "",
          "Oil ",
          estimate(facts, variance.share_oil),
          " · Rupee ",
          estimate(facts, variance.share_fx),
        ),
      ],
    ],
  });
  varianceChart.append(
    el(
      "p",
      "",
      "Oil share ",
      estimate(facts, variance.share_oil),
      " · Rupee share ",
      estimate(facts, variance.share_fx),
      " · Correlation between Brent (INR) and Brent (USD) ",
      estimate(facts, variance.corr_inr_usd),
    ),
  );
  const rolling = data["results/q5_rolling_betas.json"],
    rollingGrid = el("div", "small-grid");
  const active = range(context, rolling.dates);
  for (const x of ["brent_usd", "usdinr"] as const) {
    curves(
      rollingGrid,
      context,
      "q5-rolling-" + x,
      "Rolling beta to " + seriesLabels[x],
      "results/q5_rolling_betas.json#series",
      active.dates,
      rolling.series
        .filter((row) => row.factor === x && indices(filters).includes(row.y))
        .map((row) => ({
          label: seriesLabels[row.y],
          values: active.slice(row.beta),
          lo: active.slice(row.lo),
          hi: active.slice(row.hi),
          dashed: row.y === "n500",
          colour: seriesColour(x),
        })),
      "beta",
      "Beta",
      x === "usdinr",
    );
  }
  view.body.append(rollingGrid);
  return view.node;
}
