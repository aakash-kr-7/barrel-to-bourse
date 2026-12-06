import { chartData, disclosure, el, table } from "../components/dom";
import { checkSource } from "../components/evidence";
import { FX_LABEL } from "../format/fx";
import type { CommitteeEvidence, CommitteeSample } from "../types/contract";

const number = (value: number) =>
  value
    .toFixed(2)
    .replace(/^[-]0\.00$/, "0.00")
    .replace("-", "−");
function cell(estimate: CommitteeSample["pairs"][string] | undefined) {
  if (!estimate) return "Unavailable";
  const { r, lo, hi } = estimate;
  return el("span", "", el("strong", "", number(r)), el("br"), `${number(lo)} to ${number(hi)}`);
}

function exhibit(
  label: string,
  samples: [string, CommitteeSample][],
  pairs: [string, string][],
  source: string,
) {
  return chartData(
    el(
      "div",
      "table-scroll",
      table(
        label,
        ["Period", "First and last usable dates", "n", ...pairs.map(([, title]) => title)],
        samples.map(([period, sample]) => [
          period,
          `${sample.first} to ${sample.last}`,
          sample.n.toLocaleString("en-US"),
          ...pairs.map(([id]) => cell(sample.pairs[id])),
        ]),
      ),
    ),
    source,
  );
}

const SVG = "http://www.w3.org/2000/svg";
function shape(tag: string, attributes: Record<string, string | number>) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
  return node;
}

/** The overview's one compact chart: the USD/INR and Nifty 500 same-date correlation in
 *  each fixed period, with its 95% interval, on a shared -0.8 to +0.2 scale. */
function compactChart(evidence: CommitteeEvidence) {
  const { daily } = evidence;
  const rows: [string, CommitteeSample][] = [
    ["Full study", daily.full],
    ["2024–25", daily["2024_25"]],
    ["2026 to cutoff", daily["2026"]],
    ["2024–26 to cutoff", daily.recent],
  ];
  const [lo, hi] = [-0.8, 0.2];
  const width = 220,
    rowH = 26,
    top = 6,
    height = top + rows.length * rowH + 16;
  const x = (value: number) => (width * (Math.min(hi, Math.max(lo, value)) - lo)) / (hi - lo);
  const plot = shape("svg", {
    viewBox: `0 0 ${width} ${height}`,
    class: "compact-chart__plot",
    "aria-hidden": "true",
    focusable: "false",
  });
  for (const tick of [-0.6, -0.4, -0.2, 0]) {
    plot.append(
      shape("line", {
        x1: x(tick),
        x2: x(tick),
        y1: 0,
        y2: height - 14,
        class: tick === 0 ? "compact-chart__zero" : "compact-chart__grid",
      }),
    );
    const label = shape("text", { x: x(tick), y: height - 2, class: "compact-chart__tick" });
    label.textContent = tick === 0 ? "0" : tick.toFixed(1).replace("-", "−");
    plot.append(label);
  }
  const labels = el("ul", "compact-chart__labels");
  const summary: string[] = [];
  rows.forEach(([period, sample], index) => {
    const estimate = sample.pairs.fx_n500;
    const y = top + index * rowH + rowH / 2;
    labels.append(
      el("li", "", el("span", "", period), el("strong", "", estimate ? number(estimate.r) : "—")),
    );
    if (!estimate) return;
    summary.push(`${period} ${number(estimate.r)} (${number(estimate.lo)} to ${number(estimate.hi)})`);
    plot.append(
      shape("line", { x1: x(estimate.lo), x2: x(estimate.hi), y1: y, y2: y, class: "compact-chart__range" }),
      shape("circle", { cx: x(estimate.r), cy: y, r: 4, class: "compact-chart__point" }),
    );
  });
  const figure = el(
    "figure",
    "compact-chart",
    el("div", "compact-chart__body", labels, plot),
    el(
      "figcaption",
      "",
      "Same-date daily correlation and 95% interval · correlation of log returns · fixed result",
    ),
  );
  figure.setAttribute("role", "img");
  figure.setAttribute(
    "aria-label",
    FX_LABEL + " and Nifty 500 daily correlation by period, with 95% intervals: " + summary.join("; ") + ".",
  );
  return chartData(figure, "committee.json#daily");
}

/** The two routes out of the overview: a visible pair of primary links. */
export function entryPoints() {
  const card = (href: string, title: string, text: string) => {
    const link = el("a", "entry-point", el("strong", "", title, " →"), el("span", "", text));
    link.href = href;
    return link;
  };
  const nav = el(
    "nav",
    "entry-points",
    card(
      "#analysis",
      "Detailed analysis",
      "Key metrics, the five study answers, filters, commentary and data notes.",
    ),
    card(
      "#replay",
      "Run a simulation",
      "Replay a recorded 2026 alert: decide at the open, then see the outcome.",
    ),
  );
  nav.setAttribute("aria-label", "Explore the study");
  return nav;
}

export function committeeAnswer(evidence: CommitteeEvidence) {
  const { daily, volatility } = evidence;
  const current = daily["2026"].pairs.fx_n500!;
  const earlier = daily["2024_25"].pairs.fx_n500!;
  const comparison = el(
    "div",
    "committee-comparison",
    el("p", "", "Daily correlation · USD/INR and Nifty 500"),
    el(
      "dl",
      "",
      el(
        "div",
        "",
        el(
          "dt",
          "",
          "2026 through " +
            new Intl.DateTimeFormat("en-GB", {
              day: "numeric",
              month: "long",
              timeZone: "UTC",
            }).format(new Date(evidence.cutoff)) +
            ` · ${daily["2026"].n} sessions`,
        ),
        el("dd", "committee-number", number(current.r)),
      ),
      el(
        "div",
        "",
        el("dt", "", `2024–2025 · ${daily["2024_25"].n} sessions`),
        el("dd", "", number(earlier.r)),
      ),
    ),
    el("p", "", `2026 estimate, 95% confidence interval ${number(current.lo)} to ${number(current.hi)}`),
    compactChart(evidence),
    checkSource({ key: "committee", title: "2026 rupee and Nifty 500 correlation" }),
  );
  return el(
    "div",
    "pv-hero",
    el(
      "div",
      "committee-lead",
      el(
        "div",
        "committee-summary",
        el("h1", "", "Nifty 500 tended to fall when the rupee weakened"),
        el("p", "", "Should sharp moves in Brent or the rupee change the Indian equity allocation?"),
        el("p", "", "The range for the change includes zero. A lasting shift is uncertain."),
        el(
          "p",
          "committee-action",
          el("strong", "", "Keep the allocation. Monitor the rupee."),
          " Review exposure at the next meeting if an existing alert fires. The trading tests did not support a hedge or rebalance.",
        ),
        el(
          "div",
          "committee-links",
          checkSource({
            key: "decisions",
            title: "Evidence for keeping the current allocation",
            factIds: [
              "decision.holdout.shock_rd.n500.primary",
              "decision.holdout.hedge_cvar_c_minus_s.n500_tri.base",
              "decision.holdout.downside_bss_vs_vol_pct.n500.holdout",
            ],
          }),
        ),
        entryPoints(),
      ),
      chartData(comparison, "committee.json#daily.2026"),
    ),
    disclosure(
      "Compare all four periods",
      exhibit(
        "Same-date daily return correlations and 95% confidence intervals",
        [
          ["Full study", daily.full],
          ["2024–26 through cutoff", daily.recent],
          ["2024–25", daily["2024_25"]],
          ["2026 through cutoff", daily["2026"]],
        ],
        [
          ["oil_fx", "Brent USD and " + FX_LABEL],
          ["oil_n500", "Brent USD and Nifty 500"],
          ["fx_n500", FX_LABEL + " and Nifty 500"],
          ["oil_n50", "Brent USD and Nifty 50"],
          ["fx_n50", FX_LABEL + " and Nifty 50"],
        ],
        "committee.json#daily",
      ),
      el("p", "", evidence.timing_note),
      checkSource({ key: "committee", title: "Matched dates and period comparison" }),
    ),
    disclosure(
      "Explore Brent and equity volatility",
      el(
        "p",
        "",
        "Brent and equity swings were less closely linked after excluding windows that touched 2020.",
      ),
      exhibit(
        "Correlation of recent return volatility and 95% confidence intervals",
        [
          ["Full study", volatility.full],
          ["2024–26 through cutoff", volatility.recent],
          ["Excluding all windows touching 2020", volatility.ex_2020],
        ],
        [
          ["oil_n500", "Brent USD and Nifty 500"],
          ["oil_n50", "Brent USD and Nifty 50"],
        ],
        "committee.json#volatility",
      ),
      el(
        "p",
        "",
        "Each window measures how much daily returns varied over twenty trading sessions. Adjacent windows share many of the same sessions.",
      ),
      checkSource({ key: "volatility", title: "Brent and equity volatility comparison" }),
    ),
  );
}
