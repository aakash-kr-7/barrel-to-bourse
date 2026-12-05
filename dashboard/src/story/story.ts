import { provenance } from "../sections/audit";
import { committeeHeadline, COMMITTEE_ACTION } from "../sections/headline";
import { disclosure, el, fact, factPart, prose, table } from "../components/dom";
import { FactLookupError, type Facts } from "../format/facts";
import type { Context } from "../sections/context";
import { FX_LABEL, seriesLabels } from "../state/selection";
import type { DataBundle } from "../types/contract";
import { estimateDisclosure, frequencyTile, interval, publishers, snapshot } from "./market";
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
      "95% confidence interval ",
      factPart(facts, id, "ci_low"),
      "% to ",
      factPart(facts, id, "ci_high"),
      "% · descriptive estimate, conditional on the model",
    ),
    el("p", "pv-action", COMMITTEE_ACTION),
  );
}

function spread(data: DataBundle, facts: Facts) {
  const rows = data["results/q4_spread.json"].diff_boot.filter((r) => r.freq === "daily");
  return el(
    "div",
    "pv-stack",
    el(
      "p",
      "",
      "The estimated sensitivities were very similar for the Nifty 500 and Nifty 50. Both confidence intervals for the difference include zero.",
    ),
    table(
      "Nifty 500 sensitivity minus Nifty 50",
      ["Daily sensitivity gap", "Estimate", "Confidence interval"],
      rows.map((row) => [
        seriesLabels[row.factor],
        fact(facts, row.diff.fact_id),
        interval(facts, row.diff.fact_id),
      ]),
    ),
    el("p", "pv-muted", "The gap is the Nifty 500 estimate minus the Nifty 50 estimate."),
    publishers(),
  );
}

function crudeInRupees(data: DataBundle, facts: Facts) {
  const share = data["results/q5_variance.json"].share_oil.fact_id;
  const labels = {
    brent_usd_only: "Brent (USD) only",
    brent_inr_only: "Brent (INR) only",
    usdinr_only: FX_LABEL + " only",
    two_factor: "Brent (USD) and " + FX_LABEL,
  };
  const rows = data["results/q5_models.json"].models.filter((r) => r.freq === "daily" && r.y === "n500");
  return el(
    "div",
    "pv-stack",
    el(
      "p",
      "",
      "Oil accounted for ",
      fact(facts, share),
      " of the variation in rupee-priced Brent. Converting to rupees still left a measure dominated by oil.",
    ),
    table(
      "Daily Nifty 500 model fits",
      ["Model inputs", "Share of equity variation explained (R²)"],
      rows.map((row) => [labels[row.spec], fact(facts, row.r2.fact_id)]),
    ),
    el(
      "p",
      "",
      "The rupee on its own explained more of the Nifty 500’s daily variation than either oil measure. Rupee-priced Brent combines the same two inputs, so it adds no separate information when both are already in the model.",
    ),
    publishers(),
  );
}

function regimes(data: DataBundle, facts: Facts) {
  const regime = data["results/regimes.json"];
  const pair = "usdinr__n500";
  const label = {
    vol: "High versus low volatility",
    fx_trend: "Rupee weakening versus strengthening",
    oil_trend: "Brent rising versus falling",
  };
  const rows = regime.splits
    .flatMap((split) => {
      const name = split.split;
      if (name === "shock_type") return [];
      const strong = split.rows.find((r) => r.pair === pair && r.state === 1);
      const weak = split.rows.find((r) => r.pair === pair && r.state !== 1);
      const diff = split.diff_tests.find((r) => r.pair === pair && r.stat === "beta")?.diff;
      return strong && weak && diff
        ? [{ label: label[name], strong: strong.beta, weak: weak.beta, diff }]
        : [];
    })
    .sort((a, b) => Math.abs(b.diff.value ?? 0) - Math.abs(a.diff.value ?? 0));
  const h3 = regime.h3;
  const oil = table(
    "Brent and Nifty 500 daily correlation",
    ["Brent and US VIX", "Correlation", "Confidence interval"],
    [
      ["Moved in opposite directions", h3.rho_demand],
      ["Moved in the same direction", h3.rho_supply],
    ].map(([label, result]) => {
      const id = typeof result === "string" ? null : (result?.fact_id ?? null);
      return [
        String(label),
        fact(facts, id),
        el(
          "span",
          "",
          interval(facts, id),
          id && facts.get(id).n ? el("small", "", "n = ", factPart(facts, id, "n")) : null,
        ),
      ];
    }),
  );
  const highVol = rows.find((row) => row.label === label.vol);
  return el(
    "div",
    "pv-stack",
    el(
      "p",
      "",
      "The rupee link remained negative across these conditions. The largest gap was between volatile and calm markets.",
      highVol?.strong.fact_id && highVol.weak.fact_id
        ? el(
            "span",
            "",
            " The estimated sensitivity was about ",
            factPart(facts, highVol.strong.fact_id, "round1"),
            " in volatile markets and ",
            factPart(facts, highVol.weak.fact_id, "round1"),
            " in calm markets.",
          )
        : null,
    ),
    el("h3", "", "Nifty 500 sensitivity to " + FX_LABEL),
    table(
      "Nifty 500 sensitivity to " + FX_LABEL,
      ["Market comparison", "First state", "Second state", "Gap and interval"],
      rows.map((row) => [
        row.label,
        estimateDisclosure(facts, row.strong.fact_id),
        estimateDisclosure(facts, row.weak.fact_id),
        el("span", "", fact(facts, row.diff.fact_id), el("small", "", interval(facts, row.diff.fact_id))),
      ]),
    ),
    el("h3", "", "Oil’s link to the Nifty 500 flipped across Brent–VIX conditions"),
    oil,
    el(
      "p",
      "pv-muted",
      "The volatility grouping uses the US close and can only be identified retrospectively.",
    ),
    el("p", "pv-source", "Sources: EIA, RBI, FBIL, NSE Indices, Cboe"),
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
          " versus ordinary days. The interval includes both higher and lower risk.",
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
          "Forecast skill versus that benchmark: ",
          fact(facts, skill),
          " · ",
          interval(facts, skill),
        ),
      ),
    ),
    el(
      "p",
      "pv-muted",
      "The rules were fixed before testing on unseen dates. In the shock estimate, pp means percentage points.",
    ),
    publishers(),
  );
}

function playbook(data: DataBundle, facts: Facts) {
  const headline = data["narrative.json"].headline;
  const rows = data["narrative.json"].playbook.rows;
  const entries =
    headline.action === "NO-ACTION" && facts.has("protocol.threshold.daily.brent_inr.q95")
      ? [
          [
            "Brent in rupees jumps",
            el(
              "span",
              "",
              "At ",
              fact(facts, "protocol.threshold.daily.brent_inr.q95"),
              "% or more in a day, monitor and stress-test exposure.",
            ),
          ],
          [
            "The rupee-stress rule trips",
            "Review portfolio exposure at the next committee meeting. Keep the allocation in place.",
          ],
          [
            "The loss model flags risk on its own",
            "Continue normal monitoring. The flag adds no review trigger.",
          ],
        ]
      : rows.map((row) => [prose("span", row[0]!, facts), prose("span", row[2]!, facts)]);
  return el(
    "div",
    "pv-stack",
    table("Committee playbook", ["When this happens", "Do this"], entries),
    el(
      "p",
      "pv-muted",
      "AI-assisted commentary checked against the frozen facts and decision rules. Owner sign-off is tracked separately.",
    ),
  );
}

function audit(context: Context) {
  const { data, facts } = context;
  const dataset = data["results/data_audit.json"];
  const funnel = [
    ["Calendar rows in", "data.calendar.rows.daily.union"],
    ["Common trading days", "data.calendar.rows.daily.aligned"],
    ["Calendar rows excluded", "data.calendar.rows.daily.excluded"],
  ];
  const reasonLabels: Record<string, string> = {
    WEEKEND: "Weekends",
    NSE_HOLIDAY: "NSE holidays",
    UK_HOLIDAY: "UK holidays",
    US_HOLIDAY: "US holidays",
    FBIL_NOT_PUBLISHED: "FBIL rate unavailable",
    SPECIAL_SESSION: "Special sessions",
    SOURCE_GAP: "Source gaps",
    AFTER_LATEST: "After cutoff",
  };
  const events = data["events.json"].events;
  const grades = [...new Set(events.map((event) => event.source_grade))].sort();
  const eventPipeline = ["proposed", "accepted", "rejected", "displayed"].filter((id) =>
    facts.has("ai.events." + id),
  );
  const counters = (items: string[][]) =>
    el(
      "dl",
      "pv-counters",
      ...items.map(([label, id]) => el("div", "", el("dt", "", label!), el("dd", "", fact(facts, id)))),
    );
  return el(
    "div",
    "pv-stack",
    el("h3", "", "Aligning the market calendars"),
    counters(funnel),
    el(
      "p",
      "",
      "The alignment includes warm-up days for rolling calculations. The analytical sample starts after the warm-up.",
    ),
    el(
      "ul",
      "pv-exclusions",
      ...dataset.exclusion_reasons.map(({ code, count }) =>
        el(
          "li",
          "",
          reasonLabels[code] ?? reasonLabels[code.toUpperCase()] ?? code.replaceAll("_", " "),
          " ",
          fact(facts, count.fact_id),
        ),
      ),
    ),
    el(
      "p",
      "",
      "The FX series stitches the RBI rate to FBIL in July 2018. Nifty total returns include dividends in the analysis. The latest-level cards use price indices.",
    ),
    el("h3", "", "Verifying the AI event suggestions"),
    counters(eventPipeline.map((id) => [id[0]!.toUpperCase() + id.slice(1), "ai.events." + id])),
    el(
      "p",
      "",
      "Each accepted suggestion was checked against the source for date and claim. Displayed pins use source grade ",
      grades.join(" / ") || "unavailable",
      grades.length === 1 && grades[0] === "A" ? " (official primary publishers)." : ".",
    ),
    el("h3", "", "Limits for the committee"),
    el(
      "ul",
      "pv-limits",
      el("li", "", "Same-day co-movement and different market clocks limit trading interpretations."),
      el("li", "", "Few shocks on unseen dates leave a wide range of plausible loss outcomes."),
      el(
        "li",
        "",
        "The equity hedge was tested with an index proxy. Live futures basis, carry and margin were outside the test.",
      ),
    ),
    disclosure(
      "Method and sources",
      el(
        "ul",
        "",
        ...data["meta.json"].sources.map((source) =>
          el("li", "", (source.series === "usdinr" ? FX_LABEL : source.label) + " · " + source.publisher),
        ),
      ),
      el(
        "p",
        "",
        "Follow the Sources and alignment link for the source files, timestamps and licence notes.",
      ),
      provenance(context),
    ),
    el("a", "pv-evidence", "Open the data dictionary →"),
  );
}

export interface Story {
  node: HTMLElement;
  activate(): void;
  deactivate(): void;
}

export function story(context: Context, toDetailed: (id: string) => void): Story {
  const { data, facts } = context;
  const meta = data["meta.json"];
  const header = el(
    "p",
    "pv-context",
    "Sample begins ",
    meta.analysis_start,
    facts.has("data.panel.rows.daily.in_sample")
      ? el("span", "", " · ", fact(facts, "data.panel.rows.daily.in_sample"), " aligned trading sessions")
      : null,
  );
  const monitor = data["narrative.json"].headline.action;
  const cards = [
    ["answer", "Committee decision", "", "headline", "Open headline evidence", () => answer(data, facts)],
    [
      "now",
      "Market snapshot",
      "Brent is up this year, and its equity link is unusually low.",
      "metrics",
      "Inspect market metrics",
      () =>
        el(
          "div",
          "pv-stack",
          monitor === "NO-ACTION"
            ? el(
                "p",
                "pv-monitor",
                el("strong", "", "Monitor state · on"),
                "Brent in rupees had recently crossed its trigger. The rupee move was below its trigger.",
              )
            : null,
          snapshot(data, facts),
        ),
    ],
    [
      "frequency",
      "Correlation by frequency",
      "The rupee had the stronger equity link from daily to monthly.",
      "heatmap",
      "Explore the correlation matrix",
      () => frequencyTile(data, facts),
    ],
    [
      "time",
      "Change over time",
      "Oil’s equity link changed direction more often than the rupee’s.",
      "rolling",
      "Inspect rolling windows and events",
      () => rollingTile(data, facts),
    ],
    [
      "timing",
      "Timing",
      "Rupee weakness coincided with weaker equities on the same date.",
      "leadlag",
      "Inspect the timing tests",
      () => timingTile(data, facts),
    ],
    [
      "indices",
      "Broad market and large caps",
      "The broad market and large caps reacted similarly.",
      "spread",
      "Compare the two indices",
      () => spread(data, facts),
    ],
    [
      "currency",
      "Crude priced in rupees",
      "In the daily model, rupee-priced crude had a weaker equity link than dollar-priced crude.",
      "rupees",
      "Compare the model estimates",
      () => crudeInRupees(data, facts),
    ],
    [
      "regimes",
      "Market conditions",
      "The rupee link strengthened in volatile markets.",
      "regimes",
      "Inspect the market regimes",
      () => regimes(data, facts),
    ],
    [
      "tests",
      "Three ways to act",
      "The tests favoured keeping the existing approach.",
      "decisions",
      "Review benchmarks and decision tests",
      () => decisions(data, facts),
    ],
    [
      "playbook",
      "Monitoring playbook",
      "Use a shock to review exposure and keep the allocation in place.",
      "commentary",
      "Open monitoring playbook",
      () => playbook(data, facts),
    ],
    [
      "data",
      "Data and verification",
      "Common trading days and verified sources underpin the result.",
      "audit",
      "Inspect the sources and alignment",
      () => audit(context),
    ],
  ] as const;
  function drill(link: HTMLAnchorElement, id: string) {
    link.href = "#" + id;
    link.addEventListener("click", (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      toDetailed(id);
    });
  }
  const chapters = cards.map(([id, name, takeaway, destination, linkText, content]) => {
    let body: HTMLElement;
    try {
      body = content();
    } catch (error) {
      if (!(error instanceof FactLookupError) || meta.data_source !== "fixture") throw error;
      body = el("p", "", "This exhibit is unavailable in the synthetic fixture.");
    }
    const link = el("a", "pv-evidence", linkText + " →");
    drill(link, destination);
    const node = el(
      "section",
      "pv-chapter",
      id === "answer" ? header : el("p", "pv-step", name),
      takeaway ? el("h2", "pv-title", takeaway) : null,
      body,
      link,
    );
    node.id = "story-" + id;
    const dictionary = id === "data" ? body.querySelector<HTMLAnchorElement>("a.pv-evidence") : null;
    if (dictionary) drill(dictionary, "dictionary");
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
