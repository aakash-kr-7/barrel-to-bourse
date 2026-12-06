// Run a simulation: a guided replay of the recorded decision-replay episode (D-153 pass,
// committee submission). The reader sees the signal and what was known at the decision
// point, records a review decision, and only then sees the recorded forward outcome and
// the baseline of ordinary days. Every number comes from results/decision_replay.json or
// the fact registry; nothing is recomputed here and the episode is labelled retrospective.
import { seriesColour, token } from "../charts/theme";
import { chartData, el, fact, factPart, type Child } from "../components/dom";
import { checkSource } from "../components/evidence";
import { chartValue } from "../format/chart";
import type { Facts } from "../format/facts";
import type { DecisionReplay } from "../types/contract";
import type { Context } from "./context";
import { curves } from "./result-charts";

const FILE = "results/decision_replay.json";
const HOLD = "decision.holdout.";
const IDS = {
  start: HOLD + "replay_start.primary.episode",
  alert: "protocol.threshold.daily.brent_inr.q95",
  loss: "protocol.loss_threshold.h5.n500.outcome",
  base: HOLD + "shock_p_base.n500.primary",
  n500: HOLD + "replay_outcome.n500.t5",
  n50: HOLD + "replay_outcome.n50.t5",
  p05: HOLD + "replay_baseline_p05.n500.t5",
  p50: HOLD + "replay_baseline_p50.n500.t5",
  p95: HOLD + "replay_baseline_p95.n500.t5",
  stress: HOLD + "replay_stress_on.n500_tri.t1",
  hedgeRatio: HOLD + "replay_h_c.n500_tri.t1",
  shock: HOLD + "shock_rd.n500.primary",
  episodes: HOLD + "shock_episodes.n500.primary",
  hedge: HOLD + "hedge_cvar_c_minus_s.n500_tri.base",
};

export const CHOICES = [
  {
    id: "keep",
    label: "Keep the allocation and review exposure at the next committee meeting",
  },
  { id: "hedge", label: "Switch on the stress hedge now" },
  { id: "cut", label: "Cut equity exposure now" },
] as const;
type Choice = (typeof CHOICES)[number]["id"];

const longDate = (iso: string | null) =>
  iso
    ? new Intl.DateTimeFormat("en-GB", {
        day: "numeric",
        month: "long",
        year: "numeric",
        timeZone: "UTC",
      }).format(new Date(iso + "T00:00:00Z"))
    : "—";

/** A registered number when the registry has it, otherwise the exported value. */
function number(facts: Facts, id: string, value: number | null | undefined): HTMLElement {
  return facts.has(id) ? fact(facts, id) : el("span", "", chartValue("return", value));
}
const optional = (facts: Facts, id: string) => (facts.has(id) ? fact(facts, id) : null);
const last = (values: readonly (number | null)[]) => values.at(-1) ?? null;

const AVAILABILITY: Record<DecisionReplay["timeline"][number]["clock"], [string, string]> = {
  brent_close: ["uncertain", "Timing uncertain"],
  nse_open: ["decision", "Decision point"],
  fbil_fix: ["after", "After the decision"],
  session: ["outcome", "Recorded outcome"],
};

// The step number is drawn by CSS from data-step, so the heading reads as its title alone.
function stepNumber(index: number) {
  const mark = el("span", "replay-step__number");
  mark.dataset.step = String(index);
  mark.setAttribute("aria-hidden", "true");
  return mark;
}

function step(index: number, title: string, ...body: Child[]) {
  const heading = el("h3", "replay-step__title", stepNumber(index), title);
  heading.tabIndex = -1;
  return el("section", "replay-step", heading, ...body);
}

function timelineRow(facts: Facts, row: DecisionReplay["timeline"][number]) {
  const [kind, label] = AVAILABILITY[row.clock];
  const status = el("span", "replay-status", label);
  status.dataset.kind = kind;
  const value =
    row.value.fact_id && facts.has(row.value.fact_id)
      ? el(
          "p",
          "replay-time__value",
          row.clock === "brent_close"
            ? "Brent in rupees, daily move: "
            : "Modelled next-week loss probability: ",
          fact(facts, row.value.fact_id),
          row.clock === "brent_close" ? "% (log return)" : null,
        )
      : null;
  return el(
    "li",
    "replay-time",
    el("p", "replay-time__head", el("strong", "", row.label), " · ", row.ts_ist, " ", status),
    el("p", "replay-time__known", row.known),
    value,
  );
}

function sourcesTable(context: Context) {
  const wanted = ["brent_usd", "usdinr", "brent_inr", "n500", "n50"];
  const rows = context.data["meta.json"].sources
    .filter((entry) => wanted.includes(entry.series))
    .sort((a, b) => wanted.indexOf(a.series) - wanted.indexOf(b.series));
  const list = el(
    "dl",
    "replay-sources",
    ...rows.map((entry) =>
      el(
        "div",
        "",
        el("dt", "", entry.label),
        el("dd", "", entry.publisher + ". " + entry.timestamp_note + "."),
      ),
    ),
  );
  // Publisher clock notes are catalogue text from meta.json, traced like chart data.
  return chartData(list, "meta.json#sources");
}

export function renderReplay(context: Context): HTMLElement {
  const { data, facts } = context;
  const replay = data["results/decision_replay.json"];
  const shock = data["results/decision_shock.json"];
  const node = el("section", "section replay");
  node.id = "replay";
  node.setAttribute("aria-labelledby", "replay-title");
  const title = el("h2", "", "Run a simulation: replay a recorded alert");
  title.id = "replay-title";
  title.tabIndex = -1;
  const badge = el("p", "replay-badge", "Retrospective replay · fixed result");
  node.append(
    el("p", "output-kicker", "Simulation"),
    title,
    badge,
    el(
      "p",
      "replay-lede",
      "Step through one alert from the 2024–26 test data. You see what was known at the decision point, choose a review decision, then see the outcome the study recorded and how it compares with ordinary days.",
    ),
  );
  if (replay.status !== "complete" || !replay.timeline.length) {
    node.append(el("p", "source", replay._meta.notes ?? "The decision replay is pending in this build."));
    return node;
  }
  const { episode, timeline, path } = replay;
  const before = timeline.filter((row) => row.clock !== "session");
  const after = timeline.filter((row) => row.clock === "session");
  const holdout = shock.status === "complete" ? shock.holdout : null;

  const eligibility = el(
    "dl",
    "replay-facts",
    el(
      "div",
      "",
      el("dt", "", "Test period"),
      el(
        "dd",
        "",
        holdout ? longDate(holdout.start) + " to " + longDate(holdout.end) + ". " : "2024–26 test data. ",
        "The alert rule and thresholds were fixed on earlier data before this period was examined.",
      ),
    ),
    el(
      "div",
      "",
      el("dt", "", "Signal"),
      el(
        "dd",
        "",
        "Brent in rupees moved ",
        episode.magnitude.fact_id && facts.has(episode.magnitude.fact_id)
          ? fact(facts, episode.magnitude.fact_id)
          : chartValue("statistic", episode.magnitude.value),
        "% on " + longDate(episode.trigger_date),
        facts.has(IDS.alert)
          ? el("span", "", ", above the pre-set ", fact(facts, IDS.alert), "% alert")
          : null,
        ". Eligible: inside the test period and above the alert.",
      ),
    ),
    el(
      "div",
      "",
      el("dt", "", "How it was chosen"),
      el(
        "dd",
        "",
        episode.selection_rule,
        " It is the largest alert in the test period, picked after the period ended. It is a retrospective example, not a live call.",
      ),
    ),
    el(
      "div",
      "",
      el("dt", "", "Episode"),
      el(
        "dd",
        "",
        "Alerts in this stretch began on ",
        facts.has(IDS.start) ? fact(facts, IDS.start) : "—",
        "; the replay uses its largest day. The signal closed after the Indian session, so the decision point is the next NSE open, not the same date.",
      ),
    ),
  );

  const choices = el("fieldset", "replay-choices");
  choices.append(el("legend", "", "Your review decision at the open"));
  const radios = CHOICES.map(({ id, label }) => {
    const input = el("input");
    input.type = "radio";
    input.name = "replay-choice";
    input.value = id;
    input.id = "replay-choice-" + id;
    const option = el("label", "replay-choice", input, el("span", "", label));
    option.htmlFor = input.id;
    choices.append(option);
    return input;
  });
  const reveal = el("button", "button-solid replay-reveal", "Record decision and reveal the outcome");
  reveal.type = "button";
  reveal.id = "replay-reveal";
  reveal.disabled = true;
  const hint = el("p", "replay-hint", "Choose one option to continue.");
  hint.id = "replay-hint";
  reveal.setAttribute("aria-describedby", hint.id);
  for (const input of radios)
    input.addEventListener("change", () => {
      reveal.disabled = false;
      hint.textContent = "Recorded outcomes stay hidden until you continue.";
    });

  const outcome = el("div", "replay-outcome");
  outcome.id = "replay-outcome";
  outcome.hidden = true;
  const reset = el("button", "button-quiet replay-reset", "Reset the replay");
  reset.type = "button";
  reset.id = "replay-reset";

  const decisionStep = step(
    2,
    "Decide what the committee does",
    el(
      "p",
      "",
      "At the open the model’s next-week loss probability for the Nifty 500 was ",
      before.find((row) => row.clock === "nse_open")?.value.fact_id &&
        facts.has(before.find((row) => row.clock === "nse_open")!.value.fact_id!)
        ? fact(facts, before.find((row) => row.clock === "nse_open")!.value.fact_id!)
        : "unavailable",
      facts.has(IDS.base)
        ? el(
            "span",
            "",
            ". On ordinary test days without an alert, a five-session fall past the ",
            optional(facts, IDS.loss),
            " loss line followed ",
            fact(facts, IDS.base),
            " of the time (n = ",
            factPart(facts, IDS.base, "n"),
            " days)",
          )
        : null,
      ".",
    ),
    choices,
    el("div", "replay-actions", reveal, hint),
  );

  function render(choice: Choice) {
    const n500 = last(path.realised_n500),
      p05 = last(path.baseline_p05),
      p95 = last(path.baseline_p95);
    const lossLine = facts.has(IDS.loss) ? Number(facts.get(IDS.loss).value) : null;
    const inside = n500 !== null && p05 !== null && p95 !== null && n500 >= p05 && n500 <= p95;
    const crossed = (value: number | null) => lossLine !== null && value !== null && value <= lossLine;
    const chart = el("div", "replay-chart");
    if (path.sessions.length)
      curves(
        chart,
        context,
        "replay-chart",
        "Recorded five-session path against ordinary test days",
        FILE + "#path",
        path.sessions,
        [
          {
            label: "Ordinary days, median and nine-in-ten range",
            values: path.baseline_p50,
            lo: path.baseline_p05,
            hi: path.baseline_p95,
            colour: token("ink-3"),
          },
          { label: "Nifty 50", values: path.realised_n50, colour: seriesColour("n50") },
          { label: "Nifty 500", values: path.realised_n500, colour: seriesColour("n500"), dashed: true },
        ],
        "return",
        "Cumulative return from the signal-day NSE close (%)",
        false,
        "Session",
      );
    const feedback: Record<Choice, Child[]> = {
      keep: [
        "You chose the study’s recommendation. The portfolio took the fall in full. The fall stayed ",
        inside ? "inside" : "outside",
        " the range after ordinary days, so one episode gives no reason to change the rule.",
      ],
      hedge: [
        facts.has(IDS.stress) && Number(facts.get(IDS.stress).value) === 1
          ? el(
              "span",
              "",
              "The pre-set switched hedge was on after this signal, at ",
              optional(facts, IDS.hedgeRatio),
              " × NAV. ",
            )
          : null,
        "A hedge would have cushioned this fall. Across the whole test, the switched hedge did worse than a fixed hedge",
        facts.has(IDS.hedge)
          ? el(
              "span",
              "",
              ": its worst five-session outcomes were ",
              fact(facts, IDS.hedge),
              " percentage points deeper",
            )
          : null,
        ".",
      ],
      cut: [
        "Cutting at the open could only have avoided the part of this fall after the open. Across the test, alerts were not reliably followed by more losses than ordinary days",
        facts.has(IDS.shock)
          ? el(
              "span",
              "",
              ": the change in loss probability was ",
              fact(facts, IDS.shock),
              " (",
              fact(facts, IDS.shock, true),
              ")",
              facts.has(IDS.episodes)
                ? el("span", "", " over ", fact(facts, IDS.episodes), " episodes")
                : null,
            )
          : null,
        ". A cut would usually have been a cost without a matching benefit.",
      ],
    };
    const picked = CHOICES.find(({ id }) => id === choice)!;
    const heading = el("h3", "replay-step__title", stepNumber(3), "Recorded outcome");
    heading.tabIndex = -1;
    heading.id = "replay-outcome-title";
    outcome.replaceChildren(
      heading,
      el(
        "p",
        "",
        "Over the five sessions after the signal day the Nifty 500 moved ",
        number(facts, IDS.n500, n500),
        " and the Nifty 50 ",
        number(facts, IDS.n50, last(path.realised_n50)),
        ".",
        lossLine !== null
          ? el(
              "span",
              "",
              " The Nifty 500 " + (crossed(n500) ? "passed" : "stayed above") + " the study’s ",
              fact(facts, IDS.loss),
              " loss line; the Nifty 50 " +
                (crossed(last(path.realised_n50))
                  ? "passed it too."
                  : "finished just above it, before rounding."),
            )
          : null,
      ),
      el(
        "p",
        "",
        "Baseline: after ordinary test days without an alert, the middle five-session outcome was ",
        number(facts, IDS.p50, last(path.baseline_p50)),
        ", and nine in ten fell between ",
        number(facts, IDS.p05, p05),
        " and ",
        number(facts, IDS.p95, p95),
        ". This outcome was " + (inside ? "inside" : "outside") + " that range.",
      ),
      el(
        "p",
        "source",
        "Paths start at the Indian close on the signal day, so they include the overnight move before the next open, which no decision at the open could avoid.",
      ),
      chartData(chart, FILE + "#path"),
      el("h4", "", "Sessions in the outcome window"),
      el("ol", "replay-timeline", ...after.map((row) => timelineRow(facts, row))),
      el(
        "div",
        "replay-verdict",
        el("h4", "", "Your decision against the record"),
        el("p", "", el("strong", "", "You chose: "), picked.label + "."),
        el("p", "", ...feedback[choice]),
        el(
          "p",
          "",
          el("strong", "", "Study recommendation: "),
          "keep the allocation, monitor the rupee and review exposure at the next meeting if an existing alert fires.",
        ),
      ),
      el(
        "p",
        "source",
        "One retrospective episode cannot test a rule. The pre-set tests across all alert episodes are in ",
        Object.assign(el("a", "", "Decision tests"), { href: "#decisions" }),
        ".",
      ),
      el("div", "replay-actions", reset, checkSource({ key: "shock", path: FILE, title: "Decision replay" })),
    );
  }

  reveal.addEventListener("click", () => {
    const choice = radios.find((input) => input.checked)?.value as Choice | undefined;
    if (!choice) return;
    render(choice);
    outcome.hidden = false;
    for (const input of radios) input.disabled = true;
    reveal.disabled = true;
    hint.textContent = "Decision recorded. Reset the replay to choose again.";
    node.dataset.revealed = "true";
    const heading = outcome.querySelector<HTMLElement>("#replay-outcome-title");
    heading?.scrollIntoView?.({ block: "start" });
    heading?.focus({ preventScroll: true });
  });
  reset.addEventListener("click", () => {
    for (const input of radios) {
      input.checked = false;
      input.disabled = false;
    }
    reveal.disabled = true;
    hint.textContent = "Choose one option to continue.";
    outcome.hidden = true;
    outcome.replaceChildren();
    delete node.dataset.revealed;
    title.scrollIntoView?.({ block: "start" });
    title.focus({ preventScroll: true });
  });

  node.append(
    step(
      1,
      "See the signal and what was known",
      eligibility,
      el("ol", "replay-timeline", ...before.map((row) => timelineRow(facts, row))),
      el(
        "details",
        "replay-source-details",
        el("summary", "", "Source availability"),
        sourcesTable(context),
        el(
          "p",
          "source",
          "The study has no timestamped evidence that the Brent print was public before the Indian open. The FBIL fixing for the decision date is published after the open.",
        ),
      ),
    ),
    decisionStep,
    outcome,
  );
  return node;
}
