// The summary (D-131): the finding, its uncertainty, the recommended action with the
// three decision-test verdicts behind it, and one chart that shows why. Everything here
// is signed-off and never changes with the filters. A first-time reader should be able to
// state the finding, the action and where the evidence is from this block alone.
import { seriesColour } from "../charts/theme";
import { say } from "../components/chapters";
import { actionChip, chartData, el, fact, prose } from "../components/dom";
import { forest, type ForestRow } from "../components/forest";
import { section } from "../components/section";
import { FactLookupError, type Facts } from "../format/facts";
import { FX_LABEL, seriesLabels } from "../state/selection";
import type { Narrative } from "../types/contract";
import type { Context } from "./context";
import { verdicts, verdictText } from "./verdicts";

const COMMITTEE_BETA = "q5.beta.daily.n500_tri.usdinr_two_factor";
export function committeeRecommendation(facts: Facts, className = "") {
  const fxTrigger = "protocol.stress_fx20.daily.usdinr.q90";
  const oilTrigger = "protocol.threshold.daily.brent_inr.q95";
  return el(
    "p",
    className,
    "Keep the equity allocation in place and make no trade unless a fresh test passes, reviewing exposure at the next meeting if the rupee weakens",
    facts.has(fxTrigger)
      ? el("span", "", " by ", fact(facts, fxTrigger), "% or more over twenty trading sessions")
      : el("span", "", " past the rupee alert threshold"),
    " or rupee-priced Brent rises",
    facts.has(oilTrigger)
      ? el(
          "span",
          "",
          " by ",
          fact(facts, oilTrigger),
          "% or more in a day within the last five aligned trading sessions.",
        )
      : el("span", "", " past its daily alert threshold within the last five aligned trading sessions."),
  );
}

export function committeeHeadline(
  headline: Narrative["headline"],
  facts: Facts,
  tag: "h1" | "p" = "h1",
): HTMLElement | null {
  if (
    headline.key_fact_id !== COMMITTEE_BETA ||
    (headline.action !== "NO-ACTION" && headline.action !== "MONITOR")
  )
    return null;
  return el(
    tag,
    "",
    "For every 1% the rupee weakened, the Nifty 500 moved ",
    el("strong", "pv-key", fact(facts, COMMITTEE_BETA), "%"),
    " on the same trading date with Brent in dollars held fixed.",
  );
}

export const headlineHelp =
  "Each dot shows a slope and each line its likely range (95% confidence interval), using Newey–West (HAC) standard errors. A range that crosses zero leaves the direction uncertain. The action follows a rule fixed before the 2024–26 data were looked at.";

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
        group: x === "usdinr" ? FX_LABEL : "A one per cent rise in Brent (USD)",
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
  return el(
    "figure",
    "answer-chart",
    el("h3", "answer-chart__title", "How equities moved with the rupee and crude"),
    el(
      "p",
      "answer-chart__sub",
      "Estimated same-day index change, holding the other factor fixed. A line crossing zero indicates uncertainty about the direction.",
    ),
    forest(rows, "% change in the index on the same day", path),
    el(
      "figcaption",
      "source",
      "Daily estimates from the full study. Source: ",
      jump("rupees", "model comparison"),
      " (" + path + ").",
    ),
  );
}

// MP-01: one dated, point-in-time walk through the monitoring rule. The stress state is
// "twenty-session USD/INR return at or above its threshold, OR a Brent-INR shock on any of
// the last five aligned sessions" [D-063]. At the FBIL fixing the FX leg is known; the crude
// leg waits for EIA's London-close Brent prints. Checked on the aligned daily panel: on
// 2026-11-27 the FX leg was below its threshold and the 2026-11-25 Brent-INR return was
// above its shock threshold, so the state for 25 to 27 November reads on.
const MONITOR_DAY = [
  "At the FBIL fixing on 27 November 2026 (published near 13:00 IST), the twenty-session USD/INR return was below its {protocol.stress_fx20.daily.usdinr.q90}% rupee alert threshold, so the rupee alert was off.",
  "The crude alert needs EIA's London-close Brent prices for each of the last five sessions. They arrive after the NSE close, sometimes days later. Until all are in, the report shows the last fully checked day.",
  "Once the 25 November price arrived, Brent in rupees had risen {protocol.threshold.daily.brent_inr.q95}% or more that day, turning the crude alert on from 25 November to 27 November.",
  "The risk team reports which alert is on, and the committee reviews exposure at its next meeting. After such shocks, next-week loss risk changed by {decision.holdout.shock_rd.n500.primary} ({decision.holdout.shock_rd.n500.primary#ci}), a likely range spanning higher and lower risk.",
];

function monitorDay(context: Context): HTMLElement | null {
  try {
    const body = el("div", "monitor-day__body");
    for (const line of MONITOR_DAY) body.append(say(context.facts, line));
    const box = el("details", "monitor-day", el("summary", "", "Worked example: 27 November 2026"), body);
    return box;
  } catch (error) {
    if (error instanceof FactLookupError) return null;
    throw error;
  }
}

export function renderHeadline(context: Context): HTMLElement {
  const { data, facts } = context;
  const n = data["narrative.json"],
    meta = data["meta.json"];
  const view = section("headline", "Finding and action", "", headlineHelp);
  view.node.classList.add("headline");
  // The help text names the 5% level, a fixed method label rather than a result.
  chartData(view.help, "narrative.json#headline");
  const pending = n._meta.placeholder || n.headline.action === "PENDING";
  const committee = pending ? null : committeeHeadline(n.headline, facts, "p");
  const heading =
    committee ??
    prose(
      "p",
      pending
        ? "Headline pending: it is chosen by the pre-registered rule at sign-off (H3)"
        : n.headline.sentence,
      facts,
    );
  heading.className = "headline__sentence";
  if (!pending && !committee) lead(heading);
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
          el("span", "headline__certainty-label", "Likely range (95% confidence interval)"),
          prose("span", n.headline.confidence_line, facts),
        ),
      );
    }
  }

  // The action, and the three tests it rests on.
  const action = el("div", "action-card");
  action.append(
    el("p", "action-card__label", "Recommended action"),
    el(
      "div",
      "action-card__chip",
      committee ? committeeRecommendation(facts) : actionChip(n.headline.action),
    ),
  );
  if (!pending && !committee) action.append(prose("p", n.headline.action_sentence, facts));
  const tests = el("ul", "verdicts");
  for (const verdict of verdicts(data)) {
    const status = el("span", "verdict__status", verdictText(verdict));
    status.dataset.kind = verdict.kind;
    tests.append(
      el("li", "verdict", el("span", "verdict__head", jump(verdict.anchor, verdict.title), status)),
    );
  }
  action.append(el("p", "action-card__sub", "Decision tests on 2024–26 data we had not looked at"), tests);
  if (!pending) action.append(monitorDay(context) ?? el("span"));
  action.append(el("p", "action-card__next", jump("commentary", "Open the monitoring playbook →")));
  const why = pending ? null : whyChart(context);
  view.body.append(el("div", "answer-grid", action, why));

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
