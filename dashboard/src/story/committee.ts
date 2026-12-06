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
    checkSource({ key: "committee", title: "2026 rupee and Nifty 500 correlation" }),
  );
  const anchor = (href: string, label: string) => {
    const link = el("a", "", label);
    link.href = href;
    return link;
  };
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
          anchor("#analysis", "Read the five study answers"),
        ),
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
