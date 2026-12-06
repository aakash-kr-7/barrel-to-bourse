import { committeeHeadline, committeeRecommendation } from "../sections/headline";
import { disclosure, el, fact, factPart, prose } from "../components/dom";
import { horizonChart } from "../components/horizons";
import { FactLookupError, type Facts } from "../format/facts";
import type { Context } from "../sections/context";
import type { DataBundle } from "../types/contract";
import { frequencyTile, interval, publishers, snapshot } from "./market";
import { questionBox } from "./questions";
import { rollingTile, timingTile } from "./timing";

const HOLD = "decision.holdout.";

function answer(data: DataBundle, facts: Facts) {
  const headline = data["narrative.json"].headline;
  const title = committeeHeadline(headline, facts);
  const id = headline.key_fact_id;
  if (!title || !id)
    return el(
      "div",
      "pv-hero",
      prose("h1", headline.sentence, facts),
      prose("p", headline.action_sentence, facts),
      prose("p", headline.confidence_line, facts),
    );

  return el(
    "div",
    "pv-hero",
    title,
    el(
      "p",
      "pv-confidence",
      "Likely range (95% confidence interval) ",
      factPart(facts, id, "ci_low"),
      "% to ",
      factPart(facts, id, "ci_high"),
      "% · descriptive estimate",
    ),
    committeeRecommendation(facts, "pv-action"),
  );
}

function decisions(data: DataBundle, facts: Facts) {
  const shock = HOLD + "shock_rd.n500.primary";
  const hedge = HOLD + "hedge_cvar_c_minus_s.n500_tri.base";
  const skill = HOLD + "downside_bss_vs_vol_pct.n500.holdout";
  if (
    ![shock, hedge, skill].every((id) => facts.has(id)) ||
    data["results/decision_shock.json"].status !== "complete" ||
    data["results/decision_hedge.json"].status !== "complete" ||
    data["results/decision_model.json"].status !== "complete"
  )
    return el("p", "", "The decision-test results are pending.");
  const card = (title: string, ...body: (Node | string | null)[]) =>
    el("article", "pv-test", el("h3", "", title), ...body);
  return el(
    "div",
    "pv-stack",
    el(
      "div",
      "pv-tests",
      card(
        "The shock alone gave no reliable warning of next-week losses",
        el(
          "p",
          "",
          "Next-week loss probability changed by ",
          fact(facts, shock),
          " (in percentage points) versus ordinary days. The likely range includes both higher and lower risk.",
        ),
        el("small", "", interval(facts, shock)),
      ),
      card(
        "Switching the hedge cost more and worsened tail losses",
        el(
          "p",
          "",
          "The switched hedge had ",
          fact(facts, hedge),
          " percentage points more loss in the worst five-day outcomes than a fixed hedge.",
        ),
        el("small", "", interval(facts, hedge)),
        el(
          "p",
          "",
          "Annual cost: ",
          fact(facts, HOLD + "hedge_cost_drag.n500_tri.c"),
          "% switched vs ",
          fact(facts, HOLD + "hedge_cost_drag.n500_tri.s"),
          "% fixed.",
        ),
      ),
      card(
        "The simpler risk forecast held up",
        el(
          "p",
          "",
          "Adding Brent and the rupee did not improve next-week loss forecasts over using recent market volatility.",
        ),
        el(
          "small",
          "",
          "Comparison against that simple baseline: ",
          fact(facts, skill),
          " · ",
          interval(facts, skill),
        ),
      ),
    ),
    el("p", "pv-muted", "We set three trading tests in advance on 2024–26 data we had not looked at."),
    publishers(),
  );
}

export interface Story {
  node: HTMLElement;
  activate(): void;
  deactivate(): void;
  sync(context: Context): void;
}

export function story(context: Context, toDetailed: (id: string) => void): Story {
  const { data, facts } = context;
  const meta = data["meta.json"];
  const header = el(
    "p",
    "pv-context",
    "Study window begins ",
    meta.analysis_start,
    facts.has("data.panel.rows.daily.in_sample")
      ? el("span", "", " · ", fact(facts, "data.panel.rows.daily.in_sample"), " aligned trading sessions")
      : null,
  );
  const detail = (id: string, label: string) => {
    const link = el("a", "pv-evidence", label + " →");
    link.href = "#" + id;
    link.addEventListener("click", (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      toDetailed(id);
    });
    return link;
  };
  const exhibit = (render: () => HTMLElement | null) => {
    try {
      return render();
    } catch (error) {
      if (!(error instanceof FactLookupError) || meta.data_source !== "fixture") throw error;
      return el("p", "", "This exhibit is unavailable in the synthetic fixture.");
    }
  };
  const matrix = el("div");
  const matrixDrawer = disclosure(
    "Explore the correlation matrix",
    matrix,
    detail("heatmap", "Open correlation analysis"),
  );
  const refreshMatrix = () => {
    if (matrixDrawer.open) matrix.replaceChildren(exhibit(() => frequencyTile(context)) ?? el("div"));
  };
  matrixDrawer.addEventListener("toggle", refreshMatrix);
  const evidence = el(
    "div",
    "pv-stack pv-evidence-sections",
    horizonChart(facts, meta.annual_caveat),
    matrixDrawer,
    el("h3", "", "How oil and the rupee moved with equities through time"),
    exhibit(() => rollingTile(data, facts)),
    detail("rolling", "Inspect rolling windows and events"),
    el("h3", "", "Same day and the next trading day"),
    exhibit(() => timingTile(data, facts)),
    detail("leadlag", "Inspect every lead and lag"),
    disclosure(
      "Market snapshot and other exposure comparisons",
      exhibit(() => snapshot(data, facts)),
      el(
        "div",
        "pv-links",
        detail("metrics", "Explore market metrics"),
        detail("spread", "Compare Nifty 50 and Nifty 500"),
        detail("rupees", "Compare crude in dollars and rupees"),
        detail("regimes", "Read stress and volatility estimates"),
      ),
    ),
  );
  const cards = [
    [
      "answer",
      "Answer",
      "Committee decision",
      el(
        "div",
        "",
        header,
        exhibit(() => answer(data, facts)),
        detail("headline", "Open headline evidence"),
      ),
    ],
    ["evidence", "Evidence", "When the relationships matter", evidence],
    [
      "act",
      "Act",
      "Keep the equity allocation in place",
      el(
        "div",
        "pv-stack",
        exhibit(() => decisions(data, facts)),
        el(
          "div",
          "pv-links",
          detail("decisions", "Review the decision tests"),
          detail("commentary", "Open the monitoring playbook"),
          detail("audit", "Verify the data and sources"),
          detail("ai", "Review the AI checks"),
        ),
        questionBox(facts),
      ),
    ],
  ] as const;
  const chapters = cards.map(([id, name, title, body]) => {
    const node = el(
      "section",
      "pv-chapter",
      el("p", "pv-step", name),
      id === "answer" ? null : el("h2", "pv-title", title),
      body,
    );
    node.id = "story-" + id;
    return node;
  });
  const rail = el("nav", "pv-rail");
  rail.setAttribute("aria-label", "Dashboard sections");
  const picker = el("select");
  picker.setAttribute("aria-label", "Jump to an overview section");
  const links = cards.map(([id, name], i) => {
    const link = el("a", "", name);
    link.href = "#story-" + id;
    link.addEventListener("click", (event) => {
      event.preventDefault();
      chapters[i]!.scrollIntoView({ block: "start" });
      const title = chapters[i]!.querySelector<HTMLElement>("h1,h2");
      if (title) {
        title.tabIndex = -1;
        title.focus({ preventScroll: true });
      }
    });
    rail.append(link);
    const option = el("option", "", name);
    option.value = id;
    picker.append(option);
    return link;
  });
  picker.addEventListener("change", () =>
    chapters[cards.findIndex((card) => card[0] === picker.value)]?.scrollIntoView(),
  );
  const node = el(
    "div",
    "pv",
    el("label", "pv-picker", "Jump to", picker),
    el("div", "pv-layout", rail, el("article", "pv-article", ...chapters)),
  );
  node.setAttribute("role", "main");
  node.hidden = true;
  const current =
    typeof IntersectionObserver === "undefined"
      ? null
      : new IntersectionObserver(
          (entries) => {
            for (const entry of entries) {
              if (!entry.isIntersecting) continue;
              const index = chapters.indexOf(entry.target as HTMLElement);
              picker.value = cards[index]![0];
              links.forEach((link, i) => {
                if (i === index) link.setAttribute("aria-current", "location");
                else link.removeAttribute("aria-current");
              });
            }
          },
          { rootMargin: "-35% 0px -48% 0px" },
        );
  let overviewScroll = 0;
  return {
    node,
    sync(next) {
      context = next;
      refreshMatrix();
    },
    activate() {
      node.hidden = false;
      chapters.forEach((chapter) => current?.observe(chapter));
      if (scrollY !== overviewScroll) scrollTo({ top: overviewScroll });
    },
    deactivate() {
      if (!node.hidden) overviewScroll = scrollY;
      node.hidden = true;
      current?.disconnect();
    },
  };
}
