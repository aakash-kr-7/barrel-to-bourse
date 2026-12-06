import { committeeHeadline, committeeRecommendation } from "../sections/headline";
import { el, fact, factPart, prose } from "../components/dom";
import { checkSource } from "../components/evidence";
import { type Facts } from "../format/facts";
import type { Context } from "../sections/context";
import type { DataBundle } from "../types/contract";
import { committeeAnswer, entryPoints } from "./committee";
import { interval } from "./market";
import { questionBox } from "./questions";

const HOLD = "decision.holdout.";

function answer(data: DataBundle, facts: Facts) {
  const evidence = data["committee.json"];
  if (evidence) return committeeAnswer(evidence, data.brentIncrement, facts);
  const headline = data["narrative.json"].headline;
  if (headline.action === "PENDING")
    return el("div", "pv-hero", el("h1", "", "Headline pending"), el("p", "", headline.action_sentence));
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
  const card = (
    title: string,
    key: "shock" | "hedge" | "model",
    id: string,
    ...body: (Node | string | null)[]
  ) => el("article", "pv-test", el("h3", "", title), ...body, checkSource({ key, title, factIds: [id] }));
  return el(
    "div",
    "pv-stack",
    el(
      "div",
      "pv-tests",
      card(
        "Crude shock and next-week losses",
        "shock",
        shock,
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
        "Switched hedge versus fixed hedge",
        "hedge",
        hedge,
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
        "Next-week loss forecast",
        "model",
        skill,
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
  );
}

function lead(hero: HTMLElement) {
  const chapter = el("section", "pv-chapter", hero);
  if (!hero.querySelector(".entry-points")) hero.append(entryPoints());
  return chapter;
}

export function story({ data, facts }: Context) {
  const link = (id: string, label: string) => {
    const node = el("a", "pv-evidence", label);
    node.href = "#" + id;
    return node;
  };
  const node = el(
    "div",
    "pv",
    el(
      "article",
      "pv-article",
      lead(answer(data, facts)),
      el(
        "details",
        "pv-chapter committee-tests",
        el("summary", "", "What the trading tests found"),
        decisions(data, facts),
        el(
          "div",
          "pv-links",
          link("decisions", "All trading tests"),
          link("commentary", "Monitoring checklist"),
          link("audit", "Data and limits"),
        ),
        questionBox(facts),
      ),
    ),
  );
  node.id = "dashboard";
  return { node };
}
