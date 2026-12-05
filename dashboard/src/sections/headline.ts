// The summary (D-131): the finding, its uncertainty, the recommended action with the
// three decision-test verdicts behind it, and one chart that shows why. Everything here
// is signed-off and never changes with the filters. A first-time reader should be able to
// state the finding, the action and where the evidence is from this block alone.
import { seriesColour } from "../charts/theme";
import { say } from "../components/chapters";
import { actionChip, chartData, el, fact, prose } from "../components/dom";
import { forest, type ForestRow } from "../components/forest";
import { section } from "../components/section";
import { FactLookupError } from "../format/facts";
import { seriesLabels } from "../state/selection";
import type { Context } from "./context";
import { verdicts, verdictText } from "./verdicts";

export const headlineHelp =
  "The sentence is the study's main finding. The bar chart beside the action shows each slope with its 95% confidence interval: if an interval does not touch the zero line, the relationship is distinguishable from no relationship at the 5% level. The action comes from a rule fixed before the 2024–26 data were examined.";

const PATHS = [
  ["metrics", "Market snapshot", "Latest levels and whether today's links are unusual"],
  ["rolling", "Relationships over time", "How the links shift, with events marked on the timeline"],
  ["decisions", "Decision tests", "Three rules fixed in advance, tested on unseen 2024–26 data"],
  ["audit", "Sources and methods", "Where every number comes from, and the limits"],
] as const;

function jump(href: string, ...children: (Node | string)[]): HTMLAnchorElement {
  const link = el("a", "", ...children);
  link.href = "#" + href;
  return link;
}

/** Split the headline's first sentence off as its lead, keeping fact spans intact. */
function lead(heading: HTMLElement): void {
  const first = heading.firstChild;
  if (!(first instanceof Text)) return;
  const stop = first.data.indexOf(". ");
  if (stop < 0) return;
  first.splitText(stop + 1);
  const opening = el("span", "headline__lead", first.data);
  first.remove();
  const tail = el("span", "headline__rest");
  tail.append(...Array.from(heading.childNodes));
  heading.replaceChildren(opening, " ", tail);
}

function whyChart(context: Context): HTMLElement | null {
  const { data, facts } = context;
  const key = data["narrative.json"].headline.key_fact_id;
  const rows: ForestRow[] = [];
  for (const x of ["usdinr", "brent_usd"] as const) {
    for (const y of ["n50", "n500"] as const) {
      const model = data["results/q5_models.json"].models.find(
        (entry) => entry.freq === "daily" && entry.y === y && entry.spec === "two_factor",
      );
      const coef = model?.coefs.find((entry) => entry.term === x);
      if (!coef?.fact_id || coef.ci_lo === null || coef.ci_hi === null || coef.beta === null) continue;
      rows.push({
        group:
          x === "usdinr" ? "A one per cent weaker rupee (USD/INR up)" : "A one per cent rise in Brent (USD)",
        label: seriesLabels[y],
        value: coef.beta,
        lo: coef.ci_lo,
        hi: coef.ci_hi,
        colour: seriesColour(x),
        dashed: y === "n500",
        emphasis: coef.fact_id === key,
        reading: [
          fact(facts, coef.fact_id),
          " ",
          el("span", "forest__ci-text", fact(facts, coef.fact_id, true)),
        ],
      });
    }
  }
  if (rows.length < 2) return null;
  const path = "results/q5_models.json#models";
  const meta = data["meta.json"];
  return el(
    "figure",
    "answer-chart",
    el("h3", "answer-chart__title", "Equities move with the rupee, not with crude"),
    el(
      "p",
      "answer-chart__sub",
      "Same-day change in each index, in per cent, for each move below with the other held fixed. Lines are 95% intervals; a line that crosses zero means no detectable link.",
    ),
    forest(rows, "% change in the index on the same day", path),
    el(
      "figcaption",
      "source",
      "Two-factor daily model, full sample, HAC intervals. Source: ",
      jump("rupees", "model comparison"),
      " (" + path + "). " + meta.fx_sign_phrase,
    ),
  );
}

export function renderHeadline(context: Context): HTMLElement {
  const { data, facts } = context;
  const n = data["narrative.json"],
    meta = data["meta.json"];
  const view = section(
    "headline",
    "What should the committee do, and how sure are we?",
    "The finding, its uncertainty and the proposed action.",
    headlineHelp,
  );
  view.node.classList.add("headline");
  // The help text names the 5% level, a fixed method label rather than a result.
  chartData(view.help, "narrative.json#headline");
  const pending = n._meta.placeholder || n.headline.action === "PENDING";
  const heading = prose(
    "h1",
    pending
      ? "Headline pending: it is chosen by the pre-registered rule at sign-off (H3)"
      : n.headline.sentence,
    facts,
  );
  heading.className = "headline__sentence";
  if (!pending) lead(heading);
  // Top row: the heading question on the left, "How to read" on the right; then the claim.
  const top = view.node.querySelector<HTMLElement>(".section-heading")!;
  const question = top.querySelector("h2")!;
  question.className = "headline__question";
  const subtitle = view.node.querySelector<HTMLElement>(":scope > .subtitle");
  subtitle?.remove();
  top.after(heading);
  if (n.headline.key_fact_id && !pending) {
    const entry = facts.get(n.headline.key_fact_id);
    if (entry.ci_low !== null && entry.ci_high !== null && typeof entry.value === "number") {
      heading.after(
        el(
          "div",
          "headline__certainty",
          el("span", "headline__certainty-label", "How sure"),
          fact(facts, entry.id, true),
          prose("span", n.headline.confidence_line, facts),
        ),
      );
    }
  }

  // The action, and the three tests it rests on.
  const action = el("div", "action-card");
  action.append(
    el("p", "action-card__label", "Recommended action"),
    el("div", "action-card__chip", actionChip(n.headline.action)),
  );
  if (!pending) action.append(prose("p", n.headline.action_sentence, facts));
  const tests = el("ul", "verdicts");
  for (const verdict of verdicts(data)) {
    let reading: HTMLElement | null = null;
    try {
      reading = verdict.reading ? say(facts, verdict.reading, "span") : null;
    } catch (error) {
      if (!(error instanceof FactLookupError)) throw error;
    }
    const status = el("span", "verdict__status", verdictText(verdict));
    status.dataset.kind = verdict.kind;
    tests.append(
      el(
        "li",
        "verdict",
        el("span", "verdict__head", jump(verdict.anchor, verdict.title), status),
        el("span", "verdict__question", verdict.question),
        reading ? el("span", "verdict__reading", reading) : null,
      ),
    );
  }
  action.append(el("p", "action-card__sub", "Why: the decision tests on unseen 2024–26 data"), tests);
  try {
    action.append(
      say(
        facts,
        "The shock test could detect the required effect only {decision.dev.power_at_min_rd.n500.primary} of the time, so “no action” means the bar was not met, not that shocks are harmless.",
      ),
    );
    action.lastElementChild!.className = "action-card__note";
  } catch (error) {
    if (!(error instanceof FactLookupError)) throw error;
  }
  const why = pending ? null : whyChart(context);
  view.body.append(el("div", "answer-grid", action, why));

  // Paths into the evidence.
  const paths = el("nav", "paths");
  paths.setAttribute("aria-label", "Read the evidence");
  paths.append(
    el("p", "paths__label", "Read the evidence"),
    el(
      "ul",
      "paths__list",
      ...PATHS.map(([id, title, text]) =>
        el("li", "", jump(id, el("span", "paths__title", title), el("span", "paths__text", text))),
      ),
    ),
  );
  view.body.append(paths);
  const brent = meta.native_latest.find((row) => row.series === "brent_usd");
  view.body.append(
    el(
      "p",
      "source",
      "Data as of ",
      fact(facts, meta.cutoff_fact_id),
      " (last date common to all four series). Brent latest ",
      fact(facts, brent?.fact_id),
      ". Signed-off view: these numbers never change with the filters.",
    ),
  );
  return view.node;
}
