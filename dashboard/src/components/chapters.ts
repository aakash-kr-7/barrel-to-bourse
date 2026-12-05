// Chapter registry for the self-guided layout (D-131): where each section sits in the
// navigation, which filters it follows, and its plain-language "In short" takeaway.
// Takeaways are signed-off readings. Every number in them is a registered fact, bound
// through `say`; when a fact is absent (for example in the synthetic fixture) the
// takeaway is left out rather than shown with a gap. No causal verbs (AGENTS.md §9).
import { FactLookupError, formatCI, readingDisplay, type Facts } from "../format/facts";
import type { Context } from "../sections/context";
import { el } from "./dom";

export type Scope = "fixed" | "filters" | "partial" | "index" | "snapshot";

export interface Chapter {
  id: string;
  group: string;
  nav: string;
  scope: Scope;
  takeaway?: (context: Context) => Node | null;
}

/** Fill `{fact.id}`, `{fact.id#ci}`, `{fact.id#ci_low}`, `{fact.id#ci_high}` or `{fact.id#n}`
 *  from facts.json. Throws FactLookupError when a fact or a part is missing. */
export function say(facts: Facts, template: string, tag: "p" | "span" = "p"): HTMLElement {
  const node = el(tag);
  let last = 0;
  for (const match of template.matchAll(/\{([a-z0-9_.]+)(?:#(ci|ci_low|ci_high|n))?\}/g)) {
    const [whole, id, part] = match as unknown as [string, string, string | undefined];
    if (match.index! > last) node.append(template.slice(last, match.index));
    if (!facts.has(id)) throw new FactLookupError("missing " + id);
    const span = el("span", "fact");
    span.dataset.factId = id;
    if (part === "ci") {
      const interval = formatCI(facts.get(id));
      if (!interval) throw new FactLookupError("no interval for " + id);
      span.textContent = "95% CI " + interval;
      span.dataset.factPart = "ci";
    } else if (part) {
      span.textContent = facts.partDisplay(id, part);
      span.dataset.factPart = part;
    } else span.textContent = readingDisplay(facts.display(id));
    node.append(span);
    last = match.index! + whole.length;
  }
  if (last < template.length) node.append(template.slice(last));
  return node;
}

/** A takeaway made of one or more sentences; null if any fact is missing. */
function sentences(facts: Facts, ...templates: string[]): HTMLElement | null {
  try {
    const node = el("div", "takeaway__text");
    for (const template of templates) node.append(say(facts, template));
    return node;
  } catch (error) {
    if (error instanceof FactLookupError) return null;
    throw error;
  }
}

function snapshot({ data, facts }: Context): HTMLElement | null {
  const rows = data["results/q2_kpi.json"].pairs;
  const crude = rows.find((row) => row.pair === "brent_usd__n500");
  const rupee = rows.find((row) => row.pair === "usdinr__n500");
  if (!crude?.latest.fact_id || !crude.pctile.fact_id || !rupee?.latest.fact_id) return null;
  const share = crude.pctile.value ?? 0.5;
  const unusual =
    share <= 0.1
      ? "Crude's latest 60-day correlation with the Nifty 500 is unusually low by its own standards: {" +
        crude.pctile.fact_id +
        "} of past windows were at or below today's {" +
        crude.latest.fact_id +
        "}."
      : share >= 0.9
        ? "Crude's latest 60-day correlation with the Nifty 500, {" +
          crude.latest.fact_id +
          "}, is unusually high by its own standards (percentile {" +
          crude.pctile.fact_id +
          "})."
        : "Crude's latest 60-day correlation with the Nifty 500, {" +
          crude.latest.fact_id +
          "}, is within its usual range (percentile {" +
          crude.pctile.fact_id +
          "}).";
  const typical = (rupee.pctile.value ?? 0) > 0.25 && (rupee.pctile.value ?? 1) < 0.75;
  return sentences(
    facts,
    unusual,
    typical
      ? "The rupee's, {" +
          rupee.latest.fact_id +
          "}, sits close to its long-run average of {" +
          rupee.hist_mean.fact_id +
          "}: today's rupee link is ordinary."
      : "The rupee's, {" +
          rupee.latest.fact_id +
          "}, is away from its long-run average of {" +
          rupee.hist_mean.fact_id +
          "} (percentile {" +
          rupee.pctile.fact_id +
          "}).",
  );
}

const crudeVar = (data: Context["data"]) => data["results/q5_variance.json"].share_oil.fact_id ?? "missing";

export const CHAPTERS: readonly Chapter[] = [
  { id: "headline", group: "Committee briefing", nav: "Finding and action", scope: "fixed" },
  {
    id: "decisions",
    group: "Committee briefing",
    nav: "Decision tests",
    scope: "fixed",
    takeaway: ({ facts }) =>
      sentences(
        facts,
        "No test on unseen 2024–26 data supported acting. The shock test had only a {decision.dev.power_at_min_rd.n500.primary} chance of detecting the effect the gate required.",
      ),
  },
  { id: "commentary", group: "Committee briefing", nav: "Monitoring playbook", scope: "fixed" },
  {
    id: "metrics",
    group: "Market evidence",
    nav: "Market snapshot",
    // MP-03: the level cards are fixed native snapshots; only the correlations and slopes follow the filters.
    scope: "snapshot",
    takeaway: snapshot,
  },
  {
    id: "heatmap",
    group: "Market evidence",
    nav: "Correlations",
    scope: "filters",
    takeaway: ({ facts }) =>
      sentences(
        facts,
        "The Nifty 500 has tended to fall when the rupee weakens. Its daily correlation with USD/INR is {q1.corr.daily.usdinr__n500_tri.pearson}, versus {q1.corr.daily.brent_usd__n500_tri.pearson} with Brent in dollars.",
        "The Nifty 50 and Nifty 500 move closely together (correlation {q1.corr.daily.n50_tri__n500_tri.pearson}).",
      ),
  },
  {
    id: "rolling",
    group: "Market evidence",
    nav: "Change over time",
    scope: "filters",
    takeaway: ({ facts }) =>
      sentences(
        facts,
        "The crude link is not stable: its 60-day correlation with the Nifty 500 has ranged from {q2.rolling60_min.daily.brent_usd__n500_tri.full} to {q2.rolling60_max.daily.brent_usd__n500_tri.full}. A single long-run average hides long stretches in both directions.",
        "The rupee link is steadier: its 60-day correlation with the Nifty 500 was negative in {kpi.corr60.shareneg.usdinr__n500_tri} of windows. Step through the events under the chart to see what coincided with each turn.",
      ),
  },
  {
    id: "leadlag",
    group: "Market evidence",
    nav: "Timing and lags",
    scope: "filters",
    takeaway: ({ facts }) =>
      sentences(
        facts,
        "Most of the association is same-day. Crude's lag +1 bar is consistent with the three market clocks (Brent is assessed after the NSE close), not with a tradable lead.",
        "Beyond lag +1, crude in dollars reached {q3.leadlag_maxabs.daily.brent_usd__n500_tri.lags_2_20}, above its family-wise band of {q3.leadlag_band.daily.brent_usd__n500_tri.max_stat}; the rupee stayed within its band ({q3.leadlag_maxabs.daily.usdinr__n500_tri.lags_2_20} against {q3.leadlag_band.daily.usdinr__n500_tri.max_stat}). Both readings are descriptive; neither was tested as a trading rule.",
      ),
  },
  {
    id: "spread",
    group: "Exposure and stress",
    nav: "Broad market vs large caps",
    scope: "partial",
    takeaway: ({ facts }) =>
      sentences(
        facts,
        "The estimated difference in sensitivity (Nifty 500 minus Nifty 50, % index return per % factor return) is {q4.beta_diff.daily.n500_minus_n50.usdinr} to the rupee ({q4.beta_diff.daily.n500_minus_n50.usdinr#ci}) and {q4.beta_diff.daily.n500_minus_n50.brent_usd} to crude ({q4.beta_diff.daily.n500_minus_n50.brent_usd#ci}).",
        "Both intervals include zero. The data leave room for a modest difference in either direction.",
      ),
  },
  {
    id: "rupees",
    group: "Exposure and stress",
    nav: "Crude and rupee effects",
    scope: "partial",
    takeaway: ({ data, facts }) =>
      sentences(
        facts,
        "Pricing crude in rupees adds nothing beyond its two parts. {" +
          crudeVar(data) +
          "} of rupee-priced crude's daily variance comes from dollar crude, and the test that crude and the rupee share one coefficient was rejected (p {q5.wald_p.daily.n500_tri.two_factor}).",
        "Split into its parts, the rupee carries the association ({q5.beta.daily.n500_tri.usdinr_two_factor}) and crude's own coefficient is close to zero ({q5.beta.daily.n500_tri.brent_usd_two_factor}, {q5.beta.daily.n500_tri.brent_usd_two_factor#ci}).",
      ),
  },
  {
    id: "regimes",
    group: "Exposure and stress",
    nav: "Volatility and shocks",
    scope: "index",
    takeaway: ({ facts }) =>
      sentences(
        facts,
        "The rupee link is stronger in volatile markets: a slope of {q5.beta.daily.n500_tri.usdinr_two_factor__vol_1} on high-volatility days against {q5.beta.daily.n500_tri.usdinr_two_factor__vol_0} on calm days (difference {regime.diff.vol.usdinr__n500.beta}, {regime.diff.vol.usdinr__n500.beta#ci}).",
        "Crude's correlation changed sign between two kinds of day, sorted by the signs of Brent and the US-close VIX: {h3.corr.daily.brent_usd__n500_tri.demand} ({h3.corr.daily.brent_usd__n500_tri.demand#ci}, n {h3.corr.daily.brent_usd__n500_tri.demand#n}) when they moved in opposite directions (the demand proxy) and {h3.corr.daily.brent_usd__n500_tri.supply} ({h3.corr.daily.brent_usd__n500_tri.supply#ci}, n {h3.corr.daily.brent_usd__n500_tri.supply#n}) when they moved together (the supply or risk-off proxy). The sign proxy is a description, not an identified oil shock, and it is known only after the Indian close, so it cannot trigger a trade.",
      ),
  },
  { id: "audit", group: "Reference", nav: "Sources and methods", scope: "fixed" },
  { id: "dictionary", group: "Reference", nav: "Data dictionary", scope: "fixed" },
];

export const chapter = (id: string): Chapter | undefined => CHAPTERS.find((entry) => entry.id === id);

export const SCOPE_TEXT: Record<Scope, { signed: string; explore: string }> = {
  // Fixed chapters read the same in both modes: their text must never change (QA_SPEC §2).
  fixed: {
    signed: "Signed-off result · filters do not apply",
    explore: "Signed-off result · filters do not apply",
  },
  filters: {
    signed: "Follows the evidence filters",
    explore: "Recomputed for your selection",
  },
  partial: {
    signed: "Signed-off tables · rolling charts follow the period",
    explore: "Rolling charts recomputed · tables stay signed-off",
  },
  index: {
    signed: "Signed-off result · follows the index filter",
    explore: "Signed-off result · not recomputed for your selection",
  },
  snapshot: {
    signed: "Latest levels fixed · correlations and slopes follow the filters",
    explore: "Correlations and slopes recomputed · latest levels stay fixed",
  },
};

/** The chapter header pieces added to every section: a kicker, the filter scope tag,
 *  and the "In short" takeaway, inserted after the subtitle. */
export function decorate(node: HTMLElement, context: Context): void {
  const entry = chapter(node.id);
  if (!entry || entry.id === "headline") return;
  node.classList.add("chapter");
  node.dataset.scope = entry.scope;
  const heading = node.querySelector(".section-heading");
  const scope = el(
    "p",
    "scope-tag",
    context.explore ? SCOPE_TEXT[entry.scope].explore : SCOPE_TEXT[entry.scope].signed,
  );
  scope.dataset.scope = entry.scope;
  if (context.explore) scope.dataset.mode = "explore";
  // The rail already names the group. Show filter scope when it matters.
  if (entry.scope !== "fixed") heading?.before(el("div", "chapter-meta", scope));
  const related: Record<string, [string, string]> = {
    metrics: ["heatmap", "Compare returns across frequencies"],
    heatmap: ["rolling", "See how the correlations changed over time"],
    rolling: ["leadlag", "Examine the timing of market moves"],
    leadlag: ["rupees", "Compare oil and currency sensitivities"],
    rupees: ["spread", "Compare broad-market and large-cap exposure"],
    spread: ["regimes", "Compare exposure across market conditions"],
    regimes: ["decisions", "Review the tests on unseen data"],
    decisions: ["commentary", "Open the monitoring playbook"],
    audit: ["dictionary", "Look up a data field"],
  };
  const next = related[entry.id];
  if (next) {
    const link = el("a", "pv-evidence", next[1] + " →");
    link.href = "#" + next[0];
    node.append(link);
  }
  const text = entry.takeaway?.(context);
  if (!text) return;
  const box = el(
    "aside",
    "takeaway",
    el(
      "p",
      "takeaway__label",
      context.explore && entry.scope !== "fixed" ? "In short · signed-off reading" : "In short",
    ),
    text,
  );
  box.setAttribute("aria-label", "In short");
  const subtitle = node.querySelector(":scope > .subtitle");
  (subtitle ?? heading)?.after(box);
}
