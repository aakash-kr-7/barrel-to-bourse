import { actionChip, chartData, el, fact, prose } from "../components/dom";
import { interval } from "../components/interval";
import { section } from "../components/section";
import type { Context } from "./context";

export const headlineHelp =
  "The sentence is the study's main finding. The bar under it shows the 95% confidence interval: if it does not touch the zero line, the relationship is distinguishable from no relationship at the 5% level. The action comes from a rule fixed before the 2024–26 data were examined.";

export function renderHeadline({ data, facts }: Context): HTMLElement {
  const n = data["narrative.json"],
    meta = data["meta.json"];
  const view = section(
    "headline",
    "What should the committee do, and how sure are we?",
    "The finding, its uncertainty and the proposed action.",
    headlineHelp,
  );
  view.node.classList.add("headline");
  const pending = n._meta.placeholder || n.headline.action === "PENDING";
  const heading = prose(
    "h1",
    pending
      ? "Headline pending: it is chosen by the pre-registered rule at sign-off (H3)"
      : n.headline.sentence,
    facts,
  );
  heading.className = "headline__sentence";
  view.node.prepend(heading);
  if (n.headline.key_fact_id && !pending) {
    const entry = facts.get(n.headline.key_fact_id);
    if (entry.ci_low !== null && entry.ci_high !== null && typeof entry.value === "number") {
      heading.after(
        el(
          "div",
          "headline__row headline-interval",
          interval(entry.ci_low, entry.ci_high, entry.value),
          fact(facts, entry.id, true),
        ),
      );
    }
  }
  view.body.append(
    el(
      "p",
      "headline__row",
      actionChip(n.headline.action),
      pending ? null : prose("span", n.headline.confidence_line, facts),
    ),
  );
  if (!pending) view.body.append(prose("p", n.headline.action_sentence, facts));
  const brent = meta.native_latest.find((row) => row.series === "brent_usd");
  view.body.append(
    el(
      "p",
      "source",
      "Data as of ",
      fact(facts, meta.cutoff_fact_id),
      " (last date common to all four series). Brent latest ",
      fact(facts, brent?.fact_id),
    ),
  );
  chartData(view.help, "narrative.json#headline");
  return view.node;
}
