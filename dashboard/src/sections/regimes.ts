import { seriesColour } from "../charts/theme";
import { el, estimate, table } from "../components/dom";
import { fixedNote, section } from "../components/section";
import { indices, pairLabel, seriesLabels, splitPair } from "../state/selection";
import { estimateDisclosure } from "../story/market";
import { source, type Context } from "./context";
import { whiskers, type ResultWhisker } from "./result-charts";

export function renderRegimes(context: Context): HTMLElement {
  const { data, facts, filters, explore } = context;
  const view = section(
    "regimes",
    "When does the relationship break down?",
    "Compare returns across oil trends, currency trends and market volatility. The Brent–VIX comparison uses the later US close and describes conditions retrospectively.",
    "Compare the same pair across the two named states. A hollow dot marks the correlation adjusted for volatility. A square marks the estimated change in equity return for a one-percent move in the factor.",
  );
  view.body.append(
    el(
      "p",
      "",
      "A change in source variance can change the correlation even when the slope is stable. Compare the slopes and their intervals. The adjusted correlation shows sensitivity to the Forbes–Rigobon assumptions.",
    ),
    fixedNote(explore) ?? el("span"),
  );
  const file = data["results/regimes.json"],
    path = "results/regimes.json";
  const grid = el("div", "small-grid");
  const index = indices(filters).at(-1)!;
  const pair = `usdinr__${index}` as const;
  const lead = el("div", "detail-exhibit");
  const vol = file.splits.find((split) => split.split === "vol");
  const marks = (vol?.rows ?? []).filter((row) => row.pair === pair).sort((a, b) => b.state - a.state);
  whiskers(
    lead,
    context,
    "regime-volatile-calm",
    seriesLabels[index] + " had a stronger currency link in volatile markets",
    path + "#splits",
    marks.map((row) => ({
      label: (row.state === 1 ? "Volatile" : "Calm") + " · " + seriesLabels.usdinr,
      value: row.beta.value,
      lo: row.beta.ci_lo,
      hi: row.beta.ci_hi,
      factId: row.beta.fact_id,
      n: row.n,
      colour: seriesColour("usdinr"),
      shape: row.state === 1 ? "square" : "circle",
    })),
    "beta",
    "Index return (%) per % currency move",
    true,
  );
  const ranked = file.splits
    .filter((split) => split.split !== "shock_type")
    .flatMap((split) => {
      const row = split.diff_tests.find((e) => e.stat === "beta" && e.pair === pair);
      return row ? [{ name: split.label, ...row.diff }] : [];
    })
    .sort((a, b) => Math.abs(b.value ?? 0) - Math.abs(a.value ?? 0));
  lead.append(
    el(
      "div",
      "table-scroll",
      table(
        "Currency sensitivity differences, largest first",
        ["Market condition", "Difference in sensitivity"],
        ranked.map((row) => [row.name, estimateDisclosure(facts, row.fact_id)]),
      ),
    ),
  );
  view.body.append(lead);
  for (const split of file.splits) {
    const panel = el(
      "div",
      "regime-panel",
      el("h3", "", split.label + " · " + seriesLabels[indices(filters).at(-1)!]),
    );
    const y = index;
    const keep = split.rows.filter((row) => splitPair(row.pair)[1] === y);
    const charts = el("div", "regime-charts");
    const point = (row: (typeof keep)[number], stat: "rho" | "rho_fr" | "beta"): ResultWhisker => {
      const estimate = row[stat];
      const [x] = splitPair(row.pair);
      return {
        label:
          (split.states.find((state) => state.code === row.state)?.label ?? "State") +
          " · " +
          seriesLabels[x] +
          (stat === "rho_fr" ? " · adjusted" : ""),
        value: estimate.value,
        lo: estimate.ci_lo,
        hi: estimate.ci_hi,
        factId: estimate.fact_id,
        n: row.n,
        colour: seriesColour(x),
        shape: stat === "beta" ? "square" : "circle",
        hollow: stat === "rho_fr",
      };
    };
    whiskers(
      charts,
      context,
      "regime-corr-" + split.split,
      "Correlation across states",
      path + "#splits",
      keep.flatMap((row) => [
        point(row, "rho"),
        ...(row.rho_fr.value !== null ? [point(row, "rho_fr")] : []),
      ]),
      "correlation",
      "Correlation",
      true,
    );
    whiskers(
      charts,
      context,
      "regime-beta-" + split.split,
      "Slope across states",
      path + "#splits",
      keep.map((row) => point(row, "beta")),
      "beta",
      "Beta (% per %)",
      true,
    );
    panel.append(
      charts,
      el(
        "div",
        "table-scroll",
        table(
          "State difference: " + split.states.map((row) => row.label).join(" minus "),
          ["Pair", "Statistic", "State difference", "p-value"],
          split.diff_tests
            .filter((row) => splitPair(row.pair)[1] === y)
            .map((row) => [
              pairLabel(row.pair),
              row.stat === "rho" ? "Correlation" : "Beta (% per %)",
              estimate(facts, row.diff, true),
              estimate(facts, row.p),
            ]),
        ),
      ),
    );
    grid.append(panel);
  }
  const { h3, h6 } = file;
  view.body.append(
    grid,
    el("h3", "", "Brent and Nifty correlations by Brent–VIX direction"),
    el(
      "p",
      "",
      pairLabel(h3.pair),
      " · Opposite directions ",
      estimate(facts, h3.rho_demand, true),
      " · Same direction ",
      estimate(facts, h3.rho_supply, true),
      " · Difference ",
      estimate(facts, h3.diff, true),
    ),
    el("h3", "", "Crude sensitivity across calendar windows"),
    el(
      "p",
      "",
      h6.window_2022.start,
      " to ",
      h6.window_2022.end,
      " · ",
      estimate(facts, h6.beta_2022, true),
      " · ",
      h6.window_2026.start,
      " to ",
      h6.window_2026.end,
      " · ",
      estimate(facts, h6.beta_2026, true),
      " · Absolute difference ",
      estimate(facts, h6.abs_diff, true),
    ),
    el("p", "source", source(context, path, true)),
  );
  return view.node;
}
