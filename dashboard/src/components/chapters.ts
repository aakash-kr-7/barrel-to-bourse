// The assignment order is the Detailed analysis navigation (D-142).
import { FactLookupError, type Facts } from "../format/facts";
import { publishers } from "../story/market";
import type { Context } from "../sections/context";
import { disclosure, el, fact, factPart } from "./dom";
import { checkSource } from "./evidence";

interface Chapter {
  id: string;
  nav: string;
  question: string;
  answer: string;
  meaning: string;
  certainty: string;
  facts?: string[];
  source: string;
  next?: [string, string];
  supporting?: boolean;
  hypotheses?: string[];
}

const DAILY_FX = "q1.corr.daily.usdinr__n500_tri.pearson";
const DAILY_OIL = "q1.corr.daily.brent_usd__n500_tri.pearson";
const LATEST_OIL = "kpi.corr60.latest.brent_usd__n500_tri";
const LAG_ZERO = "q3.leadlag.daily.usdinr__n500_tri.lag0";
const SPREAD_FX = "q4.beta_diff.daily.n500_minus_n50.usdinr";
const USD_BETA = "q5.beta.daily.n500_tri.brent_usd_two_factor";
const FX_BETA = "q5.beta.daily.n500_tri.usdinr_two_factor";
const VOL_GAP = "regime.diff.vol.usdinr__n500.beta";
const SHOCK = "decision.holdout.shock_rd.n500.primary";

export const CHAPTERS: readonly Chapter[] = [
  {
    id: "headline",
    nav: "Full-study sensitivity",
    question: "How much did Nifty move with oil and the rupee?",
    answer: "",
    meaning:
      "The rupee relationship is useful for reviewing exposure. The tests on 2024–26 data we had not looked at support keeping the equity allocation in place.",
    certainty:
      "The likely range (95% confidence interval) is shown below. The two markets can move together in response to the same news.",
    facts: [FX_BETA],
    source: "results/q5_models.json and results/decision_shock.json",
    next: ["heatmap", "Compare returns at each frequency"],
  },
  {
    id: "heatmap",
    nav: "Return correlations",
    question:
      "How strongly are the returns of Brent crude, USD/INR, the Nifty 50 and the Nifty 500 correlated, at daily, weekly, monthly and annual frequency?",
    answer:
      "Daily Nifty 500 returns moved opposite the currency factor ({" +
      DAILY_FX +
      "}) and had a much weaker link with dollar Brent ({" +
      DAILY_OIL +
      "}).",
    meaning:
      "Check the frequency you use to review exposure. The direction and strength of the relationship can change when returns are grouped over longer periods.",
    certainty:
      "These likely ranges describe daily returns and treat each day as independent. The data table adds ranges that allow for clustered days; where one includes zero, read that link as unclear. Financial-year estimates have a small sample and are descriptive.",
    facts: [DAILY_FX, DAILY_OIL],
    source: "results/q1_corr.json and returns_daily.json",
    next: ["rolling", "See how the relationship changed"],
  },
  {
    id: "rolling",
    nav: "Changes and unusual periods",
    question: "Has the relationship changed over time, and were there anomalies?",
    answer:
      "The latest 60-day oil correlation with the Nifty 500 was {" +
      LATEST_OIL +
      "}; the rupee correlation was negative in {kpi.corr60.shareneg.usdinr__n500_tri} of historical windows.",
    meaning:
      "Use the window history to tell a recent move from a persistent exposure. Treat the event labels as context for what coincided with an unusual window.",
    certainty:
      "The likely range below is for the latest Brent–Nifty 500 window. Adjacent windows share observations, so the curve is smoother than a series of independent tests.",
    facts: [LATEST_OIL],
    source: "results/q2_rolling.json, results/q2_anomalies.json and events.json",
    next: ["leadlag", "Check which market moved first"],
  },
  {
    id: "leadlag",
    nav: "Which market moved first?",
    question:
      "Do moves in crude or the rupee lead equity moves by days or weeks, or only happen at the same time?",
    answer:
      "The clearest rupee link was on the same trading date ({" +
      LAG_ZERO +
      "}). The largest marked Brent comparisons put equities first by about three trading weeks.",
    meaning:
      "A same-date association is evidence about exposure. The clocks and availability of the public Brent observation limit its use as a timing signal.",
    certainty:
      "The likely range below describes the same-day rupee estimate. The wider reference band adjusts for checking many timings together.",
    facts: [LAG_ZERO],
    source: "results/q3_leadlag.json and results/q3_tz_split.json",
    next: ["spread", "Compare broad-market and large-cap exposure"],
    hypotheses: ["H4"],
  },
  {
    id: "spread",
    nav: "Nifty 500 vs Nifty 50",
    question: "Does the broader market (Nifty 500) react differently from large caps (Nifty 50)?",
    answer:
      "The broader market reacted similarly: its daily currency sensitivity was {" +
      SPREAD_FX +
      "} relative to the large-cap estimate.",
    meaning:
      "The historical evidence gives little basis to choose a different currency rule for broad-market and large-cap exposure.",
    certainty:
      "The difference uses the same dates for both indices. Its likely range includes small differences in either direction.",
    facts: [SPREAD_FX],
    source: "results/q4_spread.json",
    next: ["rupees", "Compare crude in rupees and dollars"],
    hypotheses: ["H5"],
  },
  {
    id: "rupees",
    nav: "Brent in rupees vs dollars",
    question: "Is crude priced in rupees a better signal for Indian equities than crude priced in dollars?",
    answer:
      "Rupee-priced crude added little as a signal; dollar oil accounted for {q5.var.daily.brent_inr.share_oil} of its daily variation.",
    meaning:
      "Keep the oil and currency exposures separate. The rupee carries the stronger daily association with equities.",
    certainty:
      "The oil coefficient below holds the currency move fixed. Its likely range includes zero. The variance split describes the fitted sample.",
    facts: [USD_BETA],
    source: "results/q5_models.json and results/q5_variance.json",
    next: ["regimes", "See when the exposures changed"],
    hypotheses: ["H1", "H2"],
  },
  {
    id: "regimes",
    nav: "When it breaks (regimes)",
    question: "How does the relationship change across crude trends, rupee trends and market volatility?",
    answer:
      "The currency link was stronger in volatile markets: the estimated Nifty 500 sensitivity gap was {" +
      VOL_GAP +
      "} compared with calm markets.",
    meaning:
      "Pay closer attention to currency exposure in turbulent markets. Oil’s link varied with market conditions, so its average alone is a poor guide to stress.",
    certainty:
      "The likely range is for high minus low volatility. Brent–VIX direction uses the later US close and describes conditions after the fact.",
    facts: [VOL_GAP],
    source: "results/regimes.json",
    next: ["decisions", "Review the tests on 2024–26 data we had not looked at"],
    hypotheses: ["H3", "H6"],
  },
  {
    id: "decisions",
    nav: "Decision tests (2024–26 data)",
    question:
      "Would a shock trigger, a switched hedge or an added forecast improve the committee’s decision?",
    answer:
      "The shock study estimated a {" +
      SHOCK +
      "} change in next-week loss probability, with uncertainty spanning lower and higher risk.",
    meaning:
      "The shock comparison gives limited grounds for a trade. The switched hedge cost more and had worse tail losses than the fixed hedge, and the forecast was no better than a simple baseline of recent volatility.",
    certainty:
      "The shock estimate compares trigger and ordinary weeks. Overlapping episodes and a small sample leave substantial uncertainty about the risk difference.",
    facts: [SHOCK],
    source: "results/decision_shock.json, results/decision_hedge.json and results/decision_model.json",
    next: ["commentary", "Open the monitoring playbook"],
  },
  {
    id: "commentary",
    nav: "Monitoring playbook",
    question: "What should the investment committee watch, and when should it act?",
    answer:
      "Monitor rupee stress and keep the equity allocation in place when rupee-priced crude crosses the daily {protocol.threshold.daily.brent_inr.q95}% trigger.",
    meaning: "Use a trip to check portfolio exposure, then take the evidence to the next committee review.",
    certainty:
      "The trigger was fixed before the test. The likely range covers the possible change in next-week loss risk following an alert.",
    facts: [SHOCK],
    source: "docs/playbook.md and docs/ai/commentary_edit_diff.md",
    next: ["compile", "Read the data notes"],
  },
  {
    id: "compile",
    nav: "Compile and clean",
    question: "How were public prices compiled, aligned and checked?",
    answer:
      "The union calendar was reduced to {data.calendar.rows.daily.aligned} common trading days, including warm-up, before returns were computed.",
    meaning:
      "Check that a movement compares like-for-like trading intervals before using it to assess exposure.",
    certainty:
      "Calendar counts are audit totals. The forward-fill comparison is a separate demonstration; its data never enters the analysis.",
    source: "data/raw/manifest.csv, data/raw/download_log.csv and results/data_audit.json",
    next: ["audit", "Open the full sources and limits"],
  },
  {
    id: "ai",
    nav: "AI use and checks",
    question: "Where did AI add value, and how were its outputs checked?",
    answer:
      "The event review accepted {ai.events.accepted} of {ai.events.proposed} suggestions; the commentary also passed the fact and recommendation checks.",
    meaning:
      "An event note starts a source check. The committee can trace its date and description, and the approved recommendation remains tied to the decision tests.",
    certainty:
      "The counts describe the review log. Accepted events provide historical context; the final owner spot-check is tracked separately.",
    source: "docs/ai_usage_note.md, docs/event_log.csv and docs/ai/commentary_edit_diff.md",
  },
  {
    id: "audit",
    nav: "Sources, dictionary and limits",
    question: "Where did the data come from, and what are the study’s limits?",
    answer:
      "Publisher, time and unit trace each series through the common cutoff of {data.analytical_cutoff.daily.core}.",
    meaning:
      "Use the source clock and unit to reproduce an observation. Use the dictionary to trace a dataset field back to its inputs.",
    certainty:
      "The common cutoff is a coverage date. Publisher observation and release times, few episodes on 2024–26 data we had not looked at and an index-based hedge proxy limit the trading conclusions.",
    source: "docs/data_sources.md, docs/data_dictionary.md and docs/limitations.md",
    next: ["dictionary", "Search the data dictionary"],
  },
  {
    id: "metrics",
    nav: "Market snapshot",
    supporting: true,
    question: "Where are the series now, and are the current relationships unusual?",
    answer:
      "The latest 60-day oil correlation with the Nifty 500 was {" +
      LATEST_OIL +
      "}, against a historical average of {kpi.corr60.histmean.brent_usd__n500_tri}.",
    meaning:
      "Treat today’s correlation as an exposure check. A native price release can be newer than the last common trading date.",
    certainty: "The likely range applies to the latest matched window for dollar Brent and the Nifty 500.",
    facts: [LATEST_OIL],
    source: "results/q2_kpi.json and results/q5_models.json",
    next: ["headline", "See the full-study betas"],
  },
  {
    id: "dictionary",
    nav: "Search the data dictionary",
    supporting: true,
    question: "How is each dataset field defined and derived?",
    answer:
      "The dictionary traces the dataset through {data.analytical_cutoff.daily.core} from field name to source, unit and calculation.",
    meaning: "Find the field used in an exhibit, then check its timestamp and transformation.",
    certainty:
      "Dictionary entries record definitions. Any uncertainty on a specific statistic is shown on its analysis page.",
    source: "docs/data_dictionary.md",
    next: ["audit", "Return to sources and limits"],
  },
];

export const chapter = (id: string): Chapter | undefined => CHAPTERS.find((entry) => entry.id === id);

export function say(facts: Facts, template: string, tag: "p" | "span" = "p"): HTMLElement {
  const node = el(tag);
  let last = 0;
  for (const match of template.matchAll(/\{([a-z0-9_.]+)(?:#(ci|ci_low|ci_high|n))?\}/g)) {
    const [whole, id, part] = match as unknown as [string, string, string | undefined];
    if (match.index! > last) node.append(template.slice(last, match.index));
    if (!facts.has(id)) throw new FactLookupError("missing " + id);
    node.append(part && part !== "ci" ? factPart(facts, id, part) : fact(facts, id, part === "ci"));
    last = match.index! + whole.length;
  }
  if (last < template.length) node.append(template.slice(last));
  return node;
}

function answerText(facts: Facts, entry: Chapter): HTMLElement {
  try {
    return say(facts, entry.answer);
  } catch (error) {
    if (!(error instanceof FactLookupError)) throw error;
    return el("p", "", "See the available evidence below.");
  }
}

const hypothesisStatus = {
  supported: "Supported",
  not_supported: "Evidence did not support the claim",
  inconclusive: "Inconclusive",
  pending_P07: "Pending",
};

export function decorate(node: HTMLElement, context: Context): void {
  const entry = chapter(node.id);
  const heading = node.querySelector<HTMLElement>(":scope > .section-heading > h2");
  const body = node.querySelector<HTMLElement>(":scope > .section-body");
  if (!entry || !heading || !body) return;
  const { facts, data } = context;
  node.classList.add("detail-page");
  heading.textContent = entry.question;
  const subtitle = node.querySelector(":scope > .subtitle");
  const help = node.querySelector<HTMLElement>(":scope > .read-panel");
  const deep = disclosure("More results");
  deep.classList.add("detail-fold");
  const method = disclosure("Method and source");
  method.classList.add("detail-fold");
  const headline = node.querySelector<HTMLElement>(".headline__sentence");
  const answer = headline ?? answerText(facts, entry);
  answer.classList.add("detail-answer");
  if (context.explore) answer.prepend(el("span", "", "Full-study answer. "));
  if (headline) {
    const recommendation = body.querySelector(".action-card__chip");
    if (recommendation) answer.after(recommendation);
  } else heading.parentElement?.after(answer);
  const key =
    entry.id === "headline"
      ? "sensitivity"
      : entry.id === "commentary"
        ? "decisions"
        : entry.id === "compile" || entry.id === "dictionary"
          ? "audit"
          : undefined;
  const claim = checkSource({
    key,
    title: entry.nav,
    path: entry.source,
    factIds: [
      ...new Set([
        ...(entry.facts ?? []),
        ...Array.from(answer.querySelectorAll<HTMLElement>("[data-fact-id]"), (span) => span.dataset.factId!),
      ]),
    ],
  });
  answer.after(el("div", "claim-evidence", claim));
  for (const exhibitTable of body.querySelectorAll<HTMLTableElement>("table")) {
    if (exhibitTable.closest(".chart")) continue;
    const title = exhibitTable.caption?.textContent ?? entry.nav;
    const path = exhibitTable.closest<HTMLElement>("[data-chart-data]")?.dataset.chartData ?? entry.source;
    const rows = () =>
      [...exhibitTable.tBodies]
        .flatMap((part) => [...part.rows])
        .map((row) => [...row.cells].map((cell) => cell.textContent ?? ""));
    const headers = [...(exhibitTable.tHead?.rows[0]?.cells ?? [])].map((cell) => cell.textContent ?? "");
    exhibitTable.parentElement?.before(
      checkSource({
        key,
        path,
        title,
        headers,
        rows,
        filtered: Boolean(exhibitTable.closest('[data-explore="true"]')),
      }),
    );
  }
  const primary = body.querySelector<HTMLElement>(
    ":scope > .detail-exhibit, :scope > .answer-grid > .answer-chart",
  );
  if (primary) primary.classList.add("detail-exhibit");
  const exhibit = primary ?? body.querySelector<HTMLElement>(":scope > .chart, :scope > .table-scroll");
  if (exhibit && !exhibit.querySelector(".detail-scope") && !exhibit.classList.contains("chart")) {
    const mark = el("span", "detail-scope detail-scope--exhibit", "▣");
    mark.title = "Fixed result";
    mark.setAttribute("role", "img");
    mark.setAttribute("aria-label", "Fixed result");
    exhibit.prepend(mark);
  }
  const detailGroup = el("div", "detail-fold__body");
  for (const child of [...body.children]) if (child !== exhibit) detailGroup.append(child);
  if (subtitle?.textContent) method.append(el("p", "", subtitle.textContent));
  subtitle?.remove();
  if (help?.textContent) method.append(el("p", "", help.textContent));
  help?.remove();
  node.querySelector(".read-button")?.remove();
  const oldConfidence = node.querySelector(".headline__certainty");
  oldConfidence?.remove();

  const claims = data["results/hypotheses.json"].rows.filter((row) => entry.hypotheses?.includes(row.id));
  if (claims.length)
    detailGroup.append(
      el("h3", "", "Checks behind this answer"),
      el(
        "ul",
        "",
        ...claims.map((row) =>
          el("li", "", el("strong", "", row.claim), " · " + hypothesisStatus[row.status]),
        ),
      ),
    );
  deep.append(detailGroup);
  method.append(publishers(), el("p", "source", "Trace: " + entry.source));
  const certainty = el("div", "detail-note", el("h3", "", "How sure are we"), el("p", "", entry.certainty));
  for (const id of entry.facts ?? []) {
    if (!facts.has(id)) continue;
    const row = facts.get(id);
    const ci = row.ci_low !== null ? fact(facts, id, true) : null;
    const n = row.n === null ? null : el("span", "", "n = ", factPart(facts, id, "n"));
    if (ci || n) certainty.append(el("p", "detail-interval", fact(facts, id), ci, n));
  }
  body.replaceChildren(
    ...(exhibit ? [exhibit] : []),
    el(
      "div",
      "detail-notes",
      el("div", "detail-note", el("h3", "", "What it means for the committee"), el("p", "", entry.meaning)),
      certainty,
    ),
    ...(detailGroup.childElementCount ? [deep] : []),
    method,
  );
  if (entry.id === "headline") {
    const evidence = el("a", "pv-evidence", "Review the shock test →");
    evidence.href = "#decision-shock";
    node.append(evidence);
  }
  if (entry.next) {
    const [id, label] = entry.next;
    const link = el("a", "pv-evidence", label + " →");
    link.href = "#" + id;
    node.append(link);
  }
}

// Assignment "expected output" element each section delivers, and whether its exhibits
// follow the analysis filters. Shown above every section heading and in the output map.
export type SectionInputs = "fixed" | "filters" | "range" | "index";
export const OUTPUTS: Record<string, string> = {
  metrics: "Key metrics · latest level, YTD, 60-session vs full history, betas",
  headline: "Key metrics · full-study betas to crude and the rupee",
  heatmap: "Correlation heatmap · Q1",
  rolling: "Rolling correlation with events · Q2",
  leadlag: "Lead–lag chart · Q3",
  spread: "Nifty 500 vs Nifty 50 · Q4",
  rupees: "Crude in rupees vs dollars · Q5",
  regimes: "Regime comparison",
  decisions: "Decision tests on 2024–26 data",
  commentary: "Commentary and recommendation",
  compile: "Data notes · compile and clean",
  ai: "Data notes · AI use",
  audit: "Data notes · sources, refresh and limits",
  dictionary: "Data notes · data dictionary",
};
export const SCOPE_TEXT: Record<SectionInputs, string> = {
  fixed: "Fixed result",
  filters: "Follows filters",
  range: "Follows date range",
  index: "Follows index filter",
};

export function labelOutput(node: HTMLElement, inputs: SectionInputs): void {
  const heading = node.querySelector<HTMLElement>(":scope > .section-heading");
  const output = OUTPUTS[node.id];
  if (!heading || !output || node.querySelector(":scope > .output-kicker")) return;
  const scope = el("span", "output-scope", (inputs === "fixed" ? "▣ " : "↔ ") + SCOPE_TEXT[inputs]);
  scope.dataset.scope = inputs;
  heading.before(el("p", "output-kicker", el("span", "", output), scope));
}
