import { chartData, el, fact, factPart, table } from "../components/dom";
import { choose, crudeLabels, frequencyLabels } from "../components/filters";
import { chartValue } from "../format/chart";
import type { Facts } from "../format/facts";
import { defaultFilters, EXPLORE_LABEL } from "../state/mode";
import { createSelection, factors, FX_LABEL, seriesLabels, seriesOrder } from "../state/selection";
import type { DataBundle, LevelColumn, PairId } from "../types/contract";

export function svg<K extends keyof SVGElementTagNameMap>(
  tag: K,
  attributes: Record<string, string | number>,
  ...children: Node[]
) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
  node.append(...children);
  return node;
}

export const publishers = () => el("p", "pv-source", "Sources: EIA, RBI, FBIL, NSE Indices");
export function interval(facts: Facts, id: string | null) {
  return id && facts.get(id).ci_low !== null ? fact(facts, id, true) : null;
}

export function estimateDisclosure(facts: Facts, id: string | null) {
  const point = fact(facts, id);
  const band = interval(facts, id);
  if (!band || !id) return point;
  const sample = facts.get(id).n;
  return el(
    "details",
    "pv-estimate",
    el("summary", "", point),
    el("small", "", band, sample ? el("span", "", " · n = ", factPart(facts, id, "n")) : null),
  );
}

const levels = [
  ["brent_usd", "Brent (USD)", "USD/barrel", "brent-usd"],
  ["brent_inr", "Brent (INR)", "INR/barrel", "brent-inr"],
  ["usdinr", FX_LABEL, "INR per USD", "usdinr"],
  ["n50_pri", "Nifty 50", "price index", "n50"],
  ["n500_pri", "Nifty 500", "price index", "n500"],
] as const;

function sparkline(values: readonly number[], label: string, series: string) {
  const min = Math.min(...values);
  const span = Math.max(...values) - min || 1;
  const points = values
    .map((v, i) => [(i * 150) / Math.max(values.length - 1, 1), 34 - (30 * (v - min)) / span].join(","))
    .join(" ");
  const line = svg("polyline", { points, class: "pv-trace" });
  line.style.setProperty("--series", "var(--s-" + series + ")");
  return svg(
    "svg",
    { viewBox: "0 0 150 38", role: "img", "aria-label": label + ", daily level trend this year" },
    line,
  );
}

export function snapshot(data: DataBundle, facts: Facts) {
  const { dates, columns } = data["levels_daily.json"];
  const year = data["meta.json"].analytical_cutoff.slice(0, 4);
  const from = Math.max(
    0,
    dates.findIndex((date) => date.startsWith(year)),
  );
  const cards = el(
    "div",
    "pv-levels",
    ...levels.map(([key, label, unit, series]) => {
      const value = fact(facts, "kpi.level.native." + key);
      value.title = "Latest series publication: " + facts.display("kpi.level.native_date." + key);
      return el(
        "article",
        "pv-level",
        el("h3", "", label),
        el("div", "pv-value", value),
        el("small", "", unit),
        sparkline(columns[key as LevelColumn].slice(from), label, series),
        el("p", "", fact(facts, "kpi.ytd.cy2026." + key), " YTD"),
      );
    }),
  );
  const rows = data["results/q2_kpi.json"].pairs;
  const history = rows.filter((row) => row.pair.endsWith("n50") || row.pair.endsWith("n500"));
  const corr = table(
    "Rolling correlations",
    ["Index and factor", "Latest", "History mean", "Historical rank"],
    history.map((row) => {
      const [x, y] = row.pair.split("__") as ["brent_usd" | "brent_inr" | "usdinr", "n50" | "n500"];
      const value = row.latest.value;
      const low = value !== null && row.hist_p10.value !== null && value < row.hist_p10.value;
      const high = value !== null && row.hist_p90.value !== null && value > row.hist_p90.value;
      return [
        seriesLabels[y] + " · " + seriesLabels[x],
        estimateDisclosure(facts, row.latest.fact_id),
        fact(facts, row.hist_mean.fact_id),
        el(
          "span",
          low || high ? "pv-unusual" : "",
          fact(facts, row.pctile.fact_id),
          low ? " · Unusually low" : high ? " · Unusually high" : "",
        ),
      ];
    }),
  );
  const models = data["results/q5_models.json"].models;
  const betas = table(
    "Daily equity sensitivity",
    ["Index", seriesLabels.brent_usd, FX_LABEL],
    models
      .filter((row) => row.freq === "daily" && row.spec === "two_factor")
      .map((row) => [
        seriesLabels[row.y],
        ...(["brent_usd", "usdinr"] as const).map((term) => {
          const id = row.coefs.find((coef) => coef.term === term)?.fact_id ?? null;
          return estimateDisclosure(facts, id);
        }),
      ]),
  );
  return el(
    "div",
    "pv-stack",
    cards,
    el(
      "p",
      "pv-muted",
      "Levels use each series’ latest available publication. Sparklines use common trading dates. YTD is the simple change since last year-end.",
    ),
    el(
      "div",
      "pv-snapshot-tables",
      el("div", "", el("h3", "", "Where today’s 60-day correlations sit"), corr),
      el("div", "", el("h3", "", "Sensitivity per 1% factor move"), betas),
    ),
    publishers(),
  );
}

const frequencies = ["daily", "weekly", "monthly", "annual_fy"] as const;
const heatLabels = { ...seriesLabels, brent_usd: "Oil USD", brent_inr: "Oil INR" };
const balance = (value: number) => (value < 0 ? "var(--bad)" : "var(--s-n50)");

export function frequencyTile(data: DataBundle, facts: Facts) {
  const meta = data["meta.json"];
  const baseline = defaultFilters(meta.analysis_start, meta.analytical_cutoff);
  const results = data["results/q1_corr.json"].frequencies;
  const panel = el("div", "pv-stack");
  const output = el("div", "pv-stack");
  const readout = el("p", "pv-heat-note", "Select a cell for its confidence interval and sample.");
  readout.setAttribute("aria-live", "polite");
  const frequency = choose("pv-frequency", "Return frequency", frequencies, frequencyLabels, "daily", draw);
  const unit = choose(
    "pv-crude",
    "Crude currency",
    ["both", "usd", "inr"] as const,
    crudeLabels,
    "both",
    draw,
  );
  const dates = (label: string, value: string) => {
    const input = el("input");
    input.type = "date";
    input.min = baseline.start;
    input.max = baseline.end;
    input.value = value;
    input.addEventListener("change", draw);
    return { input, label: el("label", "control", label, input) };
  };
  const start = dates("From", baseline.start);
  const end = dates("To", baseline.end);
  const reset = el("button", "pv-reset", "Reset dates");
  reset.type = "button";
  reset.addEventListener("click", () => {
    start.input.value = baseline.start;
    end.input.value = baseline.end;
    draw();
  });
  panel.append(
    el(
      "div",
      "pv-controls",
      frequency.label,
      unit.label,
      el(
        "details",
        "pv-date-filter",
        el("summary", "", "Date range"),
        el("div", "pv-controls", start.label, end.label, reset),
      ),
    ),
    readout,
    output,
    publishers(),
  );

  function draw() {
    const freq = frequency.input.value as (typeof frequencies)[number];
    const crude = unit.input.value as keyof typeof crudeLabels;
    const range = { start: start.input.value, end: end.input.value };
    const custom = range.start !== baseline.start || range.end !== baseline.end;
    readout.hidden = false;
    const invalid =
      !start.input.validity.valid ||
      !end.input.validity.valid ||
      !range.start ||
      !range.end ||
      range.start > range.end;
    if (invalid || (custom && freq === "annual_fy")) {
      output.replaceChildren(
        el(
          "p",
          "",
          invalid ? "Choose a valid date range." : "Use the full date range for financial-year results.",
        ),
      );
      readout.hidden = true;
      return;
    }
    readout.textContent = "Select a cell for its confidence interval and sample.";
    const filters = { ...baseline, ...range, freq, crude };
    const selection = custom ? createSelection(data, filters) : null;
    const active = factors(filters);
    const shown = seriesOrder.filter((id) => id === "n50" || id === "n500" || active.includes(id));
    const registered = results[freq];
    const cells = shown.map((y) => [
      heatLabels[y],
      ...shown.map((x) => {
        if (x === y) return "—";
        const [a, b] = seriesOrder.indexOf(x) < seriesOrder.indexOf(y) ? [x, y] : [y, x];
        const record = registered.cells.find((cell) => cell.x === a && cell.y === b);
        const derived = selection?.corr((a + "__" + b) as PairId).pearson;
        const value = selection ? (derived?.kind === "ok" ? derived.r : null) : record?.r;
        if (value == null) return "—";
        const cell = el(
          "button",
          "pv-heat-cell",
          selection
            ? chartData(el("span", "", chartValue("correlation", value)), "returns_daily.json#columns", true)
            : fact(facts, record?.fact_id),
        );
        cell.type = "button";
        cell.setAttribute("aria-label", heatLabels[x] + " and " + heatLabels[y] + ": " + cell.textContent);
        cell.style.setProperty(
          "--fill",
          "color-mix(in srgb, " +
            balance(value) +
            " " +
            Math.round(Math.abs(value) * 42) +
            "%, var(--surface))",
        );
        cell.addEventListener("click", () => {
          readout.replaceChildren(el("strong", "", heatLabels[x] + " and " + heatLabels[y]), " · ");
          if (derived?.kind === "ok") {
            const ci = derived.ci;
            readout.append(
              chartData(
                el(
                  "span",
                  "",
                  ci
                    ? chartValue("correlation", ci.lo) +
                        " to " +
                        chartValue("correlation", ci.hi) +
                        " · n = " +
                        derived.n
                    : "Interval unavailable · n = " + derived.n,
                ),
                "returns_daily.json#columns",
                true,
              ),
            );
          } else if (record?.fact_id) {
            readout.append(
              interval(facts, record.fact_id) ?? "Interval unavailable",
              " · n = ",
              factPart(facts, record.fact_id, "n"),
            );
          }
        });
        return cell;
      }),
    ]);
    const heat = table("Return correlation heatmap", ["Pair", ...shown.map((id) => heatLabels[id])], cells);
    heat.classList.add("pv-heat");
    const heatScroll = el("div", "table-scroll pv-heat-scroll", heat);
    heatScroll.setAttribute("aria-label", "Return correlation heatmap, scrolls sideways when needed");
    output.replaceChildren(
      custom
        ? el("p", "pv-explore", EXPLORE_LABEL)
        : el("p", "pv-muted", "Full sample · blue moves together · red moves in opposite directions"),
      heatScroll,
    );
    if (freq === "annual_fy")
      output.append(
        el(
          "p",
          "pv-muted",
          registered.caveat ?? "n = 10 years; |r| must exceed 0.63 to be significant at 5%",
        ),
      );
    if (!custom) {
      const comparison = table(
        "Nifty 500 across frequencies",
        ["With Nifty 500", ...frequencies.map((f) => frequencyLabels[f])],
        active.map((x) => [
          heatLabels[x],
          ...frequencies.map((f) =>
            estimateDisclosure(
              facts,
              results[f].cells.find((cell) => cell.x === x && cell.y === "n500")?.fact_id ?? null,
            ),
          ),
        ]),
      );
      comparison.classList.add("pv-frequency-comparison");
      const comparisonScroll = el("div", "table-scroll pv-heat-scroll", comparison);
      comparisonScroll.setAttribute(
        "aria-label",
        "Nifty 500 across frequencies, scrolls sideways when needed",
      );
      output.append(comparisonScroll);
      if (freq !== "annual_fy")
        output.append(
          el(
            "p",
            "pv-muted",
            results.annual_fy.caveat ?? "n = 10 years; |r| must exceed 0.63 to be significant at 5%",
          ),
        );
    }
  }
  draw();
  return panel;
}
