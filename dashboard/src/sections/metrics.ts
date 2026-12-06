import { chartData, el, estimate, fact, insufficient, table } from "../components/dom";
import { historyGlyph, interval } from "../components/interval";
import { checkSource } from "../components/evidence";
import { section } from "../components/section";
import { chartValue } from "../format/chart";
import {
  ANNUAL_MESSAGE,
  FX_LABEL,
  factorPairs,
  indices,
  pairLabel,
  seriesLabels,
  UNAVAILABLE,
} from "../state/selection";
import type { Context } from "./context";

const levels = [
  { label: "Brent (USD)", key: "brent_usd", unit: "USD/bbl" },
  { label: "Brent (INR)", key: "brent_inr", unit: "INR/bbl" },
  { label: FX_LABEL, key: "usdinr", unit: "INR per USD" },
  { label: "Nifty 50 price index", key: "n50_pri", unit: "index points" },
  { label: "Nifty 500 price index", key: "n500_pri", unit: "index points" },
] as const;

export function renderMetrics(context: Context): HTMLElement {
  const { data, facts, explore, filters, selection } = context;
  const view = section(
    "metrics",
    "Where are the five series now, and is today's relationship unusual?",
    "Latest levels, this year's change, and how today's 60-day correlations compare with their own history.",
    "Each bar spans the lowest to highest 60-day correlation since 2016. The shaded part holds the middle eight tenths of history; the triangle is today. A triangle outside the shaded part means today's relationship is unusual by its own standards.",
  );
  chartData(view.help, "results/q2_kpi.json#pairs");
  // MP-03: the cards show each series' latest native close in every mode. Say so beside them,
  // so a period preset such as COVID 2020 is not read as recomputing them.
  const cardScope = el(
    "p",
    "source level-scope",
    explore
      ? "Fixed snapshot, not recomputed for your selection: each card shows the series' latest published value and its change this year."
      : "Fixed snapshot: each card shows the series' latest published value and its change this year. Filters do not change these cards.",
  );
  if (explore) cardScope.dataset.mode = "explore";
  const cards = el("div", "level-grid");
  // One exhibit, so levels, correlations and betas are all visible without opening anything.
  const exhibit = el("div", "detail-exhibit");
  for (const { label, key, unit } of levels) {
    cards.append(
      el(
        "article",
        "metric",
        el("h3", "", label),
        el("div", "metric-value num", fact(facts, "kpi.level.native." + key)),
        el("p", "source", unit, " · as of ", fact(facts, "kpi.level.native_date." + key)),
        el("p", "", "Year to date ", fact(facts, "kpi.ytd.cy2026." + key)),
        el("p", "source", "Simple change since 2025-12-31"),
        el("p", "", "Financial year to date ", fact(facts, "kpi.ytd.fy27." + key)),
        // Base date of the registered FY-to-date facts: the last common date of FY 2025-26 (P11-07).
        el(
          "p",
          "source",
          "Simple change since 2026-03-30, the last common date of the previous financial year",
        ),
        checkSource({
          key: "metrics",
          title: label + " level and year-to-date changes",
          factIds: ["kpi.level.native.", "kpi.level.native_date.", "kpi.ytd.cy2026.", "kpi.ytd.fy27."].map(
            (prefix) => prefix + key,
          ),
        }),
      ),
    );
  }
  view.body.append(exhibit);
  exhibit.append(
    el("h3", "", "Latest levels"),
    cardScope,
    cards,
    el(
      "h3",
      "",
      explore
        ? "Latest rolling correlations within selected period"
        : "Latest rolling correlations against their own history",
    ),
  );
  const picks = factorPairs(filters);
  if (explore && !selection.frame) exhibit.append(insufficient(ANNUAL_MESSAGE));
  else if (explore) {
    const strip = chartData(el("div", "table-scroll"), "returns_daily.json#columns", true);
    strip.append(
      table(
        "Rolling correlations within selected period",
        ["Pair", "Latest", "Fisher interval", "History range", "History mean", "Percentile"],
        picks.map((pair) => {
          const result = selection.roll(pair, 60);
          if (result.kind === "insufficient")
            return [pairLabel(pair), insufficient(result.message), "—", "—", "—", "—"];
          const actual = result.rho[result.last];
          const history = selection.history(pair);
          if (actual == null || !history) return [pairLabel(pair), UNAVAILABLE, "—", "—", "—", "—"];
          return [
            pairLabel(pair),
            chartValue("correlation", actual),
            chartValue("correlation", result.lo[result.last]) +
              " to " +
              chartValue("correlation", result.hi[result.last]),
            historyGlyph(history.min, history.max, history.p10, history.p90, history.mean, actual),
            chartValue("correlation", history.mean),
            chartValue("probability", history.percentile),
          ];
        }),
      ),
    );
    exhibit.append(strip);
  } else {
    const list = el("div", "kpi-strip");
    for (const pair of picks) {
      const row = data["results/q2_kpi.json"].pairs.find((entry) => entry.pair === pair);
      if (!row) {
        list.append(el("p", "", pairLabel(pair), " · ", UNAVAILABLE));
        continue;
      }
      const { hist_min, hist_max, hist_p10, hist_p90, hist_mean, latest } = row;
      const range = [
        hist_min.value,
        hist_max.value,
        hist_p10.value,
        hist_p90.value,
        hist_mean.value,
        latest.value,
      ];
      let glyph: HTMLElement | null = null;
      if (range.every((value): value is number => value !== null)) {
        const [min, max, p10, p90, mean, current] = range as [number, number, number, number, number, number];
        glyph = historyGlyph(min, max, p10, p90, mean, current);
      }
      list.append(
        el(
          "div",
          "kpi-row",
          el("span", "", pairLabel(pair)),
          estimate(facts, latest, true),
          glyph,
          el("span", "", "Percentile ", estimate(facts, row.pctile)),
          el("span", "", "History mean ", estimate(facts, hist_mean)),
          checkSource({
            key: "rolling",
            title: pairLabel(pair) + " recent and historical correlations",
            factIds: [latest.fact_id, hist_mean.fact_id, row.pctile.fact_id].filter(
              (id): id is string => id !== null,
            ),
          }),
        ),
      );
    }
    exhibit.append(list);
  }
  const betas = el("div", "small-grid");
  for (const y of indices(filters)) {
    const row = data["results/q5_models.json"].models.find(
      (entry) => entry.freq === "daily" && entry.y === y && entry.spec === "two_factor",
    );
    for (const x of ["brent_usd", "usdinr"] as const) {
      const card = el("article", "metric", el("h3", "", seriesLabels[y] + " on " + seriesLabels[x]));
      if (explore) {
        const result = selection.beta(y);
        card.append(
          chartData(
            !selection.frame
              ? insufficient(ANNUAL_MESSAGE)
              : result.kind === "insufficient"
                ? insufficient(result.message)
                : el("p", "metric-value num", chartValue("beta", x === "brent_usd" ? result.b1 : result.b2)),
            "returns_daily.json#columns",
            true,
          ),
        );
      } else {
        const coef = row?.coefs.find((entry) => entry.term === x);
        if (coef)
          card.append(
            el("p", "metric-value num", fact(facts, coef.fact_id)),
            interval(coef.ci_lo, coef.ci_hi, coef.beta),
            fact(facts, coef.fact_id, true),
          );
        else card.append(el("p", "", UNAVAILABLE));
      }
      const observations = explore ? selection.frame && selection.beta(y).n : row?.n;
      if (typeof observations === "number" && observations > 0)
        card.append(
          chartData(
            el("p", "source", chartValue("count", observations), " observations"),
            explore ? "returns_daily.json#columns" : "results/q5_models.json#models",
            explore,
          ),
        );
      card.append(el("p", "source", "% move in the index per one percent move in the factor"));
      const factId = row?.coefs.find((entry) => entry.term === x)?.fact_id;
      card.append(
        checkSource({
          key: "sensitivity",
          title: seriesLabels[y] + " sensitivity to " + seriesLabels[x],
          filtered: explore,
          factIds: factId && !explore ? [factId] : [],
          sample: observations ? chartValue("count", observations) + " return periods" : undefined,
        }),
      );
      betas.append(card);
    }
  }
  exhibit.append(
    el("h3", "", "Equity sensitivity to crude and the rupee"),
    betas,
    explore
      ? el("p", "source", "Least-squares estimate. Likely ranges are in the signed-off view.")
      : el("span"),
  );
  return view.node;
}
