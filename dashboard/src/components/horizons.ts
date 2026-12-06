import { el, fact, factPart, table } from "./dom";
import { interval } from "./interval";
import { checkSource } from "./evidence";
import type { Facts } from "../format/facts";
import { FX_LABEL } from "../state/selection";

const CORRELATIONS = [
  ["Daily", "q1.corr.daily.brent_usd__n500_tri.pearson_bootstrap"],
  ["Weekly", "q1.corr.weekly.brent_usd__n500_tri.pearson_bootstrap"],
  ["Monthly", "q1.corr.monthly.brent_usd__n500_tri.pearson_bootstrap"],
  ["Fiscal year", "q1.corr.annual_fy.brent_usd__n500_tri.pearson"],
] as const;
const MONTHLY_TERMS = [
  ["Brent (USD)", "q5.beta.monthly.n500_tri.brent_usd_two_factor"],
  [FX_LABEL, "q5.beta.monthly.n500_tri.usdinr_two_factor"],
] as const;

export function horizonChart(facts: Facts, caveat: string) {
  if (!CORRELATIONS.every(([, id]) => facts.has(id))) return null;
  const plot = el("dl", "horizon-plot");
  for (const [label, id] of CORRELATIONS) {
    const entry = facts.get(id);
    plot.append(
      el(
        "div",
        "horizon-plot__row",
        el("dt", "", label),
        el("dd", "horizon-plot__estimate", fact(facts, id)),
        el(
          "dd",
          "horizon-plot__mark",
          interval(entry.ci_low!, entry.ci_high!, Number(entry.value), { min: -1, max: 1 }),
        ),
        el(
          "dd",
          "horizon-plot__detail",
          "Likely range ",
          factPart(facts, id, "ci_low"),
          " to ",
          factPart(facts, id, "ci_high"),
          " · n = ",
          factPart(facts, id, "n"),
        ),
      ),
    );
  }
  return el(
    "div",
    "pv-stack horizon-exhibit",
    el("h3", "", "Brent and the Nifty 500 across horizons"),
    el(
      "p",
      "",
      "The daily link was weak. The monthly estimate was larger, but its likely range spans zero. The fiscal-year estimate came from too few years to guide a trade.",
    ),
    plot,
    checkSource({
      key: "heatmap",
      title: "Brent and Nifty 500 at each frequency",
      factIds: CORRELATIONS.map(([, id]) => id),
    }),
    el("p", "pv-muted", caveat),
    el(
      "p",
      "pv-muted",
      "Descriptive results for the full study. Daily, weekly and monthly likely ranges account for returns clustered in time.",
    ),
  );
}

export function monthlyModel(facts: Facts) {
  if (!MONTHLY_TERMS.every(([, id]) => facts.has(id))) return null;
  return el(
    "article",
    "pv-stack result-table monthly-model",
    el("h3", "", "Monthly check: crude still moved with equities after accounting for the rupee"),
    el(
      "p",
      "",
      "Exploratory reading of the registered descriptive model, outside the pre-registered trading tests. Each estimate shows the change in monthly Nifty 500 return per one percent move in that factor, holding the other fixed.",
    ),
    table(
      "Nifty 500 monthly model",
      ["Factor", "Estimate", "Likely range", "Months"],
      MONTHLY_TERMS.map(([label, id]) => [
        label,
        fact(facts, id),
        el("span", "", factPart(facts, id, "ci_low"), " to ", factPart(facts, id, "ci_high")),
        factPart(facts, id, "n"),
      ]),
    ),
    el(
      "p",
      "pv-muted",
      "These are estimates on the same months. They describe exposure and give no test of whether crude helps forecast next-month returns.",
    ),
  );
}
