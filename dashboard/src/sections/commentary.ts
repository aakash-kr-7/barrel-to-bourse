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
  renderMarkdown(view.body, n.commentary, facts);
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
            el("span", "", ...row.fact_ids.flatMap((id, i) => [i ? " · " : "", fact(facts, id)])),
          ];
        }),
      ),
    ),
    el(
      "p",
      "source",
      "Drafted with AI assistance from fact placeholders only; every number was checked against facts.json by an automated gate and by the author.",
    ),
  );
  if (view.body.textContent?.includes("USD/INR"))
    view.body.append(el("p", "source", data["meta.json"].fx_sign_phrase));
  return view.node;
}
