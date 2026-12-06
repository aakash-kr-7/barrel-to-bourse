import { chartData, disclosure, el, fact, table } from "../components/dom";
import { checkSource } from "../components/evidence";
import type { Facts } from "../format/facts";
import { FX_LABEL } from "../format/fx";
import type { BrentIncrement, CommitteeEvidence, CommitteeSample } from "../types/contract";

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

const record = "build/results/brent_increment/evidence.json";
const pp = (value: number) => (value > 0 ? "+" : "") + value.toFixed(1).replace("-", "−");

function brentSummary(evidence: BrentIncrement) {
  const { n500, n50, a_days, a_episodes, b_days, b_episodes } = evidence.primary_dual_vs_fx_only;
  return chartData(
    el(
      "div",
      "committee-comparison",
      el("p", "", "Change in five-session loss risk when Brent also jumped"),
      el(
        "dl",
        "",
        ...(
          [
            ["Nifty 500", n500],
            ["Nifty 50", n50],
          ] as const
        ).map(([label, result]) =>
          el("div", "", el("dt", "", label), el("dd", "committee-number", `${pp(result.rd_pp)} pp`)),
        ),
      ),
      el(
        "p",
        "",
        `95% ranges: Nifty 500 ${pp(n500.ci_low)} to ${pp(n500.ci_high)} pp. Nifty 50 ${pp(n50.ci_low)} to ${pp(n50.ci_high)} pp.`,
      ),
      el(
        "p",
        "",
        `Both moves: ${a_days} days in ${a_episodes} episodes. Weaker rupee only: ${b_days} days in ${b_episodes} episodes. pp means percentage points.`,
      ),
    ),
    `${record}#primary_dual_vs_fx_only`,
  );
}

export function brentMethods(evidence: BrentIncrement) {
  const { thresholds, cutoff, primary_dual_vs_fx_only: primary } = evidence;
  return disclosure(
    "Headline evidence and method",
    brentSummary(evidence),
    chartData(
      el(
        "div",
        "",
        el(
          "p",
          "",
          `Both moves means Brent rose at least ${number(thresholds.frozen.r_brent_usd)}% in dollars and the rupee weakened at least ${number(thresholds.frozen.r_usdinr)}% on the same aligned date. These are the 95th-percentile daily log-return thresholds from April 2016 through December 2023. A log return is 100 times the natural log of the price ratio.`,
        ),
        el(
          "p",
          "",
          `For either index, a loss is a price-index fall of at least 2% from the next NSE open to the fifth close. The cutoff is ${cutoff.common_cutoff}. The estimate subtracts the loss rate on weaker-rupee-only days from the rate when both moves happened. The 95% intervals resample whole episodes (${primary.reps.toLocaleString("en-US")} draws). An episode groups alerts at most four NSE sessions apart.`,
        ),
        el(
          "p",
          "",
          "The Brent release time for each observation could not be verified. Next-open entry is retrospective. The later weekly-release scenario is documented in the evidence record. The 2024–26 period was already seen when this question was tested.",
        ),
        el(
          "p",
          "",
          "Daily correlation uses total returns, which include dividends. The five-session test uses price returns to measure the move from the next open. See Sources and limits for the publisher clocks and source files.",
        ),
        el("p", "", "Evidence record: ", el("code", "", record)),
      ),
      `${record}#cutoff`,
    ),
  );
}

export function committeeAnswer(
  evidence: CommitteeEvidence,
  brent: BrentIncrement | undefined,
  facts: Facts,
) {
  const { daily, volatility } = evidence;
  const primary = brent?.primary_dual_vs_fx_only;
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
        el(
          "h1",
          "",
          brent
            ? "Keep the allocation and monitor the rupee"
            : "Nifty 500 tended to fall when the rupee weakened",
        ),
        el(
          "p",
          "",
          brent
            ? "When the rupee was already weaker, a jump in Brent crude showed no clear increase in five-session loss risk for either Nifty index."
            : "The range for the change includes zero. A lasting shift is uncertain.",
        ),
        el(
          "p",
          "committee-insight",
          "The clearer signal is the rupee itself. For every 1% the rupee weakened, the Nifty 500 moved ",
          fact(facts, "q5.beta.daily.n500_tri.usdinr_two_factor"),
          "% the same day (",
          fact(facts, "q5.beta.daily.n500_tri.usdinr_two_factor", true),
          "). Brent priced in rupees explained almost none of the daily moves (R² ",
          fact(facts, "q5.r2.daily.n500_tri.brent_inr_only"),
          ", against ",
          fact(facts, "q5.r2.daily.n500_tri.usdinr_only"),
          " for the rupee). This is an association, not proof of cause.",
        ),
        el(
          "p",
          "committee-action",
          primary
            ? chartData(
                el(
                  "span",
                  "",
                  "Nifty 500: ",
                  el("b", "", `${pp(primary.n500.rd_pp)} percentage points`),
                  ` from ${primary.a_episodes} episodes with both moves. The range is wide and leaves room for a large increase.`,
                ),
                `${record}#primary_dual_vs_fx_only`,
              )
            : "Keep the allocation. Monitor the rupee.",
        ),
        el(
          "p",
          "",
          "Review at the next meeting if the rupee weakens by at least ",
          fact(facts, "protocol.stress_fx20.daily.usdinr.q90"),
          "% over twenty sessions or Brent in rupees rises by at least ",
          fact(facts, "protocol.threshold.daily.brent_inr.q95"),
          "% in any of the last five sessions.",
        ),
        el(
          "div",
          "committee-links",
          primary
            ? checkSource({
                key: "brent",
                sample: `${primary.a_days} days in ${primary.a_episodes} episodes with both moves. ${primary.b_days} days in ${primary.b_episodes} episodes with a weaker rupee only.`,
                headers: ["Index", "Change in loss risk (percentage points)", "95% range"],
                rows: () => [
                  [
                    "Nifty 500",
                    pp(primary.n500.rd_pp),
                    `${pp(primary.n500.ci_low)} to ${pp(primary.n500.ci_high)}`,
                  ],
                  [
                    "Nifty 50",
                    pp(primary.n50.rd_pp),
                    `${pp(primary.n50.ci_low)} to ${pp(primary.n50.ci_high)}`,
                  ],
                ],
              })
            : checkSource({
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
      brent ? brentSummary(brent) : chartData(comparison, "committee.json#daily.2026"),
    ),
    disclosure(
      "How daily rupee and equity moves changed across four periods",
      ...(brent ? [chartData(comparison, "committee.json#daily.2026")] : []),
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
