import { el, fact, table } from "../components/dom";
import { section } from "../components/section";
import { renderMarkdown } from "../format/markdown";
import type { Context } from "./context";

const links = {
  H1: "rupees",
  H2: "rupees",
  H3: "regimes",
  H4: "leadlag",
  H5: "spread",
  H6: "regimes",
} as Record<string, string>;
// Short reader labels for each evidence fact, so the scorecard is not a bare row of numbers
// (P12 QA). Labels carry no digits: the DOM number check allows only registered values.
function evidenceLabel(id: string): string {
  const freq = id.includes(".weekly.") ? "weekly" : id.includes(".monthly.") ? "monthly" : "daily";
  const factor = id.includes("usdinr") ? "rupee" : "crude";
  if (id.startsWith("h1.r2_diff")) return "Explained-variance gap, rupee minus crude";
  if (id.startsWith("q5.wald_p")) return "Equal-coefficient test p-value, " + freq;
  if (id.startsWith("q5.aic") && id.endsWith("two_factor")) return "AIC two-factor model, " + freq;
  if (id.startsWith("q5.aic")) return "AIC Brent (INR) model, " + freq;
  if (id.startsWith("h3.corr_diff")) return "Difference";
  if (id.startsWith("h3.corr") && id.endsWith("demand")) return "Demand-led days";
  if (id.startsWith("h3.corr") && id.endsWith("supply")) return "Supply-led days";
  if (id.startsWith("q3.leadlag_maxabs")) return "Largest multi-day lag correlation, " + factor;
  if (id.startsWith("q3.leadlag_band")) return "Family-wise band, " + factor;
  if (id.startsWith("q4.beta_diff")) return "Broad minus large-cap slope, " + factor;
  if (id.startsWith("h6.")) return "Change in absolute crude slope between the two windows";
  return "Value";
}
const statuses = {
  supported: "✓ Supported",
  not_supported: "✗ Not supported",
  inconclusive: "? Inconclusive",
  pending_P07: "… Pending",
};

export function renderCommentary({ data, facts }: Context): HTMLElement {
  const view = section(
    "commentary",
    "What does this mean for the committee?",
    "Read the takeaways and compare the possible committee responses.",
    "The playbook pairs each signal state with evidence and an action. The scorecard links each hypothesis to its evidence.",
  );
  const n = data["narrative.json"];
  // The document's own title repeats the section heading (P12 QA); start at its first section.
  renderMarkdown(view.body, n.commentary.slice(n.commentary[0]?.type === "h" ? 1 : 0), facts);
  if (n.playbook.header.length) {
    const p = el("div", "table-scroll");
    renderMarkdown(p, [{ type: "table", ...n.playbook }], facts);
    view.body.append(p);
  }
  view.body.append(
    el("h3", "", "Hypothesis scorecard"),
    el(
      "div",
      "table-scroll",
      table(
        "Hypothesis scorecard",
        ["Hypothesis", "Claim", "Status", "Analysis", "Evidence"],
        data["results/hypotheses.json"].rows.map((row) => {
          const link = el("a", "", row.id);
          link.href = "#" + (links[row.id] ?? "commentary");
          link.addEventListener("click", (event) => {
            event.preventDefault();
            document.querySelector(link.hash)?.scrollIntoView();
          });
          return [
            link,
            row.claim,
            statuses[row.status],
            row.label,
            el(
              "span",
              "",
              ...row.fact_ids.flatMap((id, i) => [
                (i ? "; " : "") + evidenceLabel(id) + " ",
                fact(facts, id),
              ]),
            ),
          ];
        }),
      ),
    ),
    el(
      "p",
      "source",
      "Drafted with AI assistance from fact placeholders only. An automated gate checked every number against facts.json; each change from the checked draft is listed in docs/ai/commentary_edit_diff.md.",
    ),
  );
  if (view.body.textContent?.includes("USD/INR"))
    view.body.append(el("p", "source", data["meta.json"].fx_sign_phrase));
  return view.node;
}
