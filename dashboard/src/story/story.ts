// Story view (D-134): how the conclusion was reached, step by step, for a reader who
// wants the reasoning without the full analysis. It reads the same facts and result files
// as the detailed dashboard and recomputes nothing. Every number is a registered fact
// rendered through `fact()`, so its text matches facts.json exactly. The overview links each result to its detailed section.
import { el, fact, prose } from "../components/dom";
import { FactLookupError, type Facts } from "../format/facts";
import { verdicts } from "../sections/verdicts";
import type { DataBundle } from "../types/contract";

const SVG = "http://www.w3.org/2000/svg";
type Attrs = Record<string, string | number>;
function svg<K extends keyof SVGElementTagNameMap>(tag: K, attrs: Attrs = {}, ...kids: Node[]) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
  node.append(...kids);
  return node;
}

function statValue(facts: Facts, id: string, className: string): HTMLElement {
  const node = fact(facts, id);
  node.classList.add(className);
  return node;
}

const pct = (value: number, lo: number, hi: number) =>
  Math.max(0, Math.min(100, ((value - lo) / (hi - lo)) * 100));

const tone = (node: HTMLElement, colour: string) => {
  node.style.setProperty("--tone", colour);
  return node;
};

interface Chapter {
  id: string;
  nav: string;
  node: HTMLElement;
}

function chapter(id: string, step: string, nav: string, title: string, ...body: (Node | null)[]): Chapter {
  const node = el(
    "section",
    "pv-chapter",
    el("p", "pv-step", step),
    el(id === "answer" ? "h1" : "h2", "pv-title", title),
    ...body.filter((child): child is Node => child !== null),
  );
  node.id = "story-" + id;
  return { id, nav, node };
}

const text = (...lines: string[]) => el("div", "pv-text", ...lines.map((line) => el("p", "", line)));

/** An interval track: a band from lo to hi, a dot at the estimate, a zero line. */
function track(lo: number, hi: number, value: number, min: number, max: number, colour: string) {
  const bar = el("div", "pv-track");
  const zero = el("span", "pv-track__zero");
  zero.style.left = pct(0, min, max) + "%";
  const band = el("span", "pv-track__ci");
  band.style.left = pct(lo, min, max) + "%";
  band.style.width = pct(hi, min, max) - pct(lo, min, max) + "%";
  const dot = el("span", "pv-track__dot");
  dot.style.left = pct(value, min, max) + "%";
  bar.append(zero, band, dot);
  return tone(bar, colour);
}

function sampleSize(facts: Facts, id: string) {
  const n = el("span", "fact", facts.partDisplay(id, "n"));
  n.dataset.factId = id;
  n.dataset.factPart = "n";
  return n;
}

function rowValue(facts: Facts, id: string, withN = true) {
  const value = el("span", "pv-row__value", statValue(facts, id, "pv-mid"));
  if (facts.get(id).ci_low !== null) {
    const small = el("small", "", fact(facts, id, true));
    if (withN) {
      small.append(" · ", sampleSize(facts, id), " days");
    }
    value.append(small);
  }
  return value;
}

function dataStep(data: DataBundle, facts: Facts): Chapter {
  const meta = data["meta.json"];
  const start = Date.parse(meta.analysis_start),
    split = Date.parse("2024-01-01"),
    end = Date.parse(meta.analytical_cutoff);
  const dev = el(
    "div",
    "pv-span__part pv-span__part--dev",
    el("b", "", "Development sample"),
    el("span", "", meta.analysis_start + " to 2023-12-31"),
  );
  dev.style.flexGrow = String(split - start);
  const held = el(
    "div",
    "pv-span__part pv-span__part--held",
    el("b", "", "Held out for decision tests"),
    el("span", "", "2024-01-01 to ", fact(facts, meta.cutoff_fact_id)),
  );
  held.style.flexGrow = String(end - split);
  const sources = el(
    "ul",
    "pv-sources",
    ...[
      ["Brent crude", "EIA · USD per barrel", "var(--s-brent-usd)"],
      ["USD/INR", "RBI / FBIL · INR per USD", "var(--s-usdinr)"],
      ["Nifty 50", "NSE · total return index", "var(--s-n50)"],
      ["Nifty 500", "NSE · total return index", "var(--s-n500)"],
    ].map(([name, from, colour]) =>
      tone(el("li", "", el("span", "pv-swatch"), el("b", "", name!), el("span", "", from!)), colour!),
    ),
  );
  return chapter(
    "data",
    "Sample and sources",
    "Data coverage",
    "A common trading calendar for oil, currency and equities",
    sources,
    el("div", "pv-span", dev, held),
    el(
      "p",
      "pv-stat",
      statValue(facts, "data.panel.rows.daily.in_sample", "pv-mid"),
      el("span", "", "aligned daily returns"),
    ),
    text(
      "Returns are measured between successive dates with observations for every series. The decision rules were fixed before the holdout period was examined.",
      meta.fx_sign_phrase,
    ),
  );
}

function firstLook(facts: Facts): Chapter {
  const rows = el("div", "pv-rows");
  for (const [id, label, colour] of [
    ["q1.corr.daily.usdinr__n500_tri.pearson", "Rupee (USD/INR)", "var(--s-usdinr)"],
    ["q1.corr.daily.brent_usd__n500_tri.pearson", "Brent in dollars", "var(--s-brent-usd)"],
    ["q1.corr.daily.brent_inr__n500_tri.pearson", "Brent in rupees", "var(--s-brent-inr)"],
  ] as const) {
    const f = facts.get(id);
    rows.append(
      tone(
        el(
          "div",
          "pv-row",
          el("span", "pv-row__label", el("span", "pv-swatch"), label),
          track(f.ci_low ?? 0, f.ci_high ?? 0, Number(f.value), -0.5, 0.5, colour),
          rowValue(facts, id),
        ),
        colour,
      ),
    );
  }
  return chapter(
    "first",
    "Descriptive evidence",
    "Daily relationships",
    "The Nifty moved against USD/INR more consistently than it moved with Brent.",
    el("p", "pv-axis", el("span", "", "moves against the Nifty 500"), el("span", "", "moves with it")),
    rows,
    text(
      "Each dot is a daily return correlation with the Nifty 500. Correlation is unitless. The band shows its 95% confidence interval (CI).",
    ),
  );
}

function overTime(data: DataBundle, facts: Facts): Chapter {
  const rolling = data["results/q2_rolling.json"];
  const pairs = [
    ["usdinr__n500", "Rupee", "var(--s-usdinr)"],
    ["brent_usd__n500", "Crude", "var(--s-brent-usd)"],
  ] as const;
  const W = 1000,
    H = 300,
    pad = 8;
  const n = rolling.dates.length;
  const x = (i: number) => pad + (i / (n - 1)) * (W - 2 * pad);
  const y = (v: number) => H / 2 - v * (H / 2 - pad);
  const plot = svg("svg", {
    viewBox: `0 0 ${W} ${H}`,
    class: "pv-line",
    role: "img",
    preserveAspectRatio: "none",
  });
  plot.setAttribute("aria-label", "Sixty-day correlation of the Nifty 500 with the rupee and with crude.");
  for (const v of [-0.5, 0.5])
    plot.append(svg("line", { x1: 0, x2: W, y1: y(v), y2: y(v), class: "pv-line__grid" }));
  plot.append(svg("line", { x1: 0, x2: W, y1: y(0), y2: y(0), class: "pv-line__zero" }));
  const years = el("div", "pv-years");
  let year = "";
  rolling.dates.forEach((date, i) => {
    const yr = date.slice(0, 4);
    if (yr === year) return;
    year = yr;
    if (i > 0) plot.append(svg("line", { x1: x(i), x2: x(i), y1: 0, y2: H, class: "pv-line__year" }));
    const tick = el("span", "", yr);
    tick.style.left = (x(i) / W) * 100 + "%";
    years.append(tick);
  });
  const series: { values: (number | null)[]; label: string }[] = [];
  pairs.forEach(([pair, label, colour], k) => {
    const row = rolling.series.find((entry) => entry.pair === pair && entry.window === 60);
    if (!row) return;
    let d = "",
      pen = false;
    row.rho.forEach((v, i) => {
      if (v === null) return void (pen = false);
      d += (pen ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1);
      pen = true;
    });
    const path = svg("path", { d, class: "pv-line__path" });
    path.style.setProperty("--tone", colour);
    path.style.setProperty("--k", String(k));
    plot.append(path);
    series.push({ values: row.rho, label });
  });
  const marks = el("div", "pv-marks");
  for (const event of data["events.json"].events) {
    const i = rolling.dates.findIndex((date) => date >= event.date);
    if (i < 0) continue;
    const mark = el("button", "pv-mark");
    mark.type = "button";
    mark.style.left = (x(i) / W) * 100 + "%";
    mark.setAttribute("aria-label", event.date + ": " + event.label);
    mark.dataset.tip = event.date + " · " + event.label;
    marks.append(mark);
  }
  const scrub = el("div", "pv-scrub");
  const readout = el("div", "pv-scrub__readout");
  scrub.append(readout);
  scrub.hidden = true;
  const frame = el("div", "pv-chart", plot, marks, scrub);
  frame.addEventListener("pointermove", (event) => {
    const box = frame.getBoundingClientRect();
    const i = Math.round(((event.clientX - box.left) / box.width) * (n - 1));
    if (i < 0 || i >= n) return;
    scrub.hidden = false;
    scrub.style.left = (x(i) / W) * 100 + "%";
    readout.replaceChildren(
      el("b", "", rolling.dates[i]!),
      ...series.map(({ values, label }) =>
        el("span", "", label + " " + (values[i] == null ? "–" : values[i]!.toFixed(2))),
      ),
    );
  });
  frame.addEventListener("pointerleave", () => (scrub.hidden = true));
  const stat = (id: string, label: string, colour: string) =>
    tone(
      el("p", "pv-stat", el("span", "pv-swatch"), statValue(facts, id, "pv-mid"), el("span", "", label)),
      colour,
    );
  return chapter(
    "time",
    "Stability over time",
    "Rolling correlations",
    "The rupee relationship persisted. Oil’s relationship changed direction.",
    el(
      "div",
      "pv-stats",
      stat(
        "kpi.corr60.shareneg.usdinr__n500_tri",
        "of windows had a negative USD/INR correlation",
        "var(--s-usdinr)",
      ),
      stat(
        "kpi.corr60.shareneg.brent_usd__n500_tri",
        "of windows had a negative Brent correlation",
        "var(--s-brent-usd)",
      ),
    ),
    frame,
    years,
    text(
      "Each line is the correlation over the previous sixty trading days. Below the middle line, the two moved in opposite directions. Focus or hover over a tick for the event coincident with that date.",
    ),
  );
}

function separate(data: DataBundle, facts: Facts): Chapter {
  const model = data["results/q5_models.json"].models.find(
    (row) => row.freq === "daily" && row.y === "n500" && row.spec === "two_factor",
  );
  const rows = el("div", "pv-rows");
  for (const term of ["usdinr", "brent_usd"] as const) {
    const coef = model?.coefs.find((row) => row.term === term);
    if (!coef?.fact_id) throw new FactLookupError("missing two-factor coefficient");
    const colour = term === "usdinr" ? "var(--s-usdinr)" : "var(--s-brent-usd)";
    const [lo, hi] = [-1.6, 0.4];
    const bar = el("div", "pv-bar");
    const zero = pct(0, lo, hi),
      at = pct(coef.beta, lo, hi);
    const fill = el("span", "pv-bar__fill");
    fill.style.left = Math.min(zero, at) + "%";
    fill.style.width = Math.abs(at - zero) + "%";
    const ci = el("span", "pv-bar__ci");
    ci.style.left = pct(coef.ci_lo, lo, hi) + "%";
    ci.style.width = pct(coef.ci_hi, lo, hi) - pct(coef.ci_lo, lo, hi) + "%";
    const axis = el("span", "pv-bar__zero");
    axis.style.left = zero + "%";
    bar.append(axis, fill, ci);
    rows.append(
      tone(
        el(
          "div",
          "pv-row",
          el(
            "span",
            "pv-row__label",
            el("span", "pv-swatch"),
            term === "usdinr" ? "Rupee weakens 1%" : "Brent rises 1%",
          ),
          tone(bar, colour),
          rowValue(facts, coef.fact_id),
        ),
        colour,
      ),
    );
  }
  const shares = el("div", "pv-shares");
  const parts = [
    ["Rupee on its own", "q5.r2.daily.n500_tri.usdinr_only", "var(--s-usdinr)"],
    ["Crude on its own", "q5.r2.daily.n500_tri.brent_usd_only", "var(--s-brent-usd)"],
  ] as const;
  for (const [label, id, colour] of parts) {
    const fill = el("span", "pv-share__fill");
    fill.style.setProperty("--w", Number(facts.get(id).value) * 100 + "%");
    shares.append(
      tone(
        el("div", "pv-share", el("span", "", label), el("span", "pv-share__track", fill), fact(facts, id)),
        colour,
      ),
    );
  }
  return chapter(
    "separate",
    "Two-factor model",
    "Oil and currency exposure",
    "Currency exposure remains visible after accounting for oil.",
    text(
      "Each bar estimates the change in Nifty 500 return (%) for a 1% move in one input, holding the other fixed. Whiskers show the 95% confidence interval.",
    ),
    rows,
    el("h3", "pv-sub", "Share of daily return variance explained (R², fraction of total)"),
    shares,
  );
}

function whereCrude(facts: Facts): Chapter {
  const rows = el("div", "pv-rows");
  for (const [id, label, colour] of [
    ["h3.corr.daily.brent_usd__n500_tri.demand", "Brent and VIX moved opposite ways", "var(--s-n50)"],
    ["h3.corr.daily.brent_usd__n500_tri.supply", "Brent and VIX moved together", "var(--bad)"],
  ] as const) {
    const f = facts.get(id);
    rows.append(
      tone(
        el(
          "div",
          "pv-row",
          el("span", "pv-row__label", el("span", "pv-swatch"), label),
          track(f.ci_low ?? 0, f.ci_high ?? 0, Number(f.value), -0.3, 0.3, colour),
          rowValue(facts, id, true),
        ),
        colour,
      ),
    );
  }
  const vol = el("div", "pv-shares");
  for (const [id, label] of [
    ["q5.beta.daily.n500_tri.usdinr_two_factor__vol_0", "Calm markets"],
    ["q5.beta.daily.n500_tri.usdinr_two_factor__vol_1", "Volatile markets"],
  ] as const) {
    const fill = el("span", "pv-share__fill");
    fill.style.setProperty("--w", (Math.abs(Number(facts.get(id).value)) / 1.6) * 100 + "%");
    vol.append(
      tone(
        el("div", "pv-row", el("span", "", label), el("span", "pv-share__track", fill), rowValue(facts, id)),
        "var(--s-usdinr)",
      ),
    );
  }
  return chapter(
    "crude",
    "Market conditions",
    "Volatility and oil shocks",
    "Oil’s relationship changes sign across market conditions.",
    text(
      "The rows show the correlation between Brent and Nifty 500 returns, grouped by the direction of Brent and US equity volatility (VIX). The US close comes after the Indian close, so these groups can only be identified retrospectively.",
    ),
    rows,
    el("h3", "pv-sub", "Nifty 500 return (%) per 1% rise in USD/INR, holding Brent fixed"),
    vol,
  );
}

function tests(data: DataBundle, facts: Facts): Chapter {
  const H = "decision.holdout.";
  const numbers: Record<string, [string, string]> = {
    shock: [
      H + "shock_rd.n500.primary",
      "difference in loss probability after a shock, in percentage points (pp)",
    ],
    hedge: [
      H + "hedge_cvar_c_minus_s.n500_tri.base",
      "percentage points more five-day tail loss than the fixed hedge, after costs",
    ],
    model: [
      H + "downside_bss_vs_vol_pct.n500.holdout",
      "Brier skill score versus recent volatility alone. A positive value favours the model.",
    ],
  };
  const cards = el("div", "pv-cards");
  verdicts(data).forEach((verdict, index) => {
    const [id, caption] = numbers[verdict.id]!;
    const card = el(
      "article",
      "pv-card",
      el(
        "p",
        "pv-card__status",
        verdict.kind === "pass" ? "✓ " : verdict.kind === "fail" ? "✗ " : "",
        verdict.word,
      ),
      el("h3", "pv-card__title", verdict.title),
      el("p", "pv-card__q", verdict.question),
      el("div", "pv-card__num", statValue(facts, id, "pv-mid")),
      el("p", "pv-card__cap", caption),
      el("p", "pv-card__ci", fact(facts, id, true)),
    );
    card.dataset.kind = verdict.kind;
    card.style.setProperty("--i", String(index));
    cards.append(card);
  });
  return chapter(
    "tests",
    "Confirmatory evidence",
    "Decision tests",
    "Did the relationship help a portfolio decision?",
    text(
      "Each test had a benchmark and a threshold for action before the 2024–26 holdout was opened. None cleared its threshold.",
    ),
    cards,
    el(
      "p",
      "pv-note",
      "Crude shocks were infrequent. The shock study had a ",
      fact(facts, "decision.dev.power_at_min_rd.n500.primary"),
      " chance of detecting the minimum effect required for action. Smaller or infrequent risks remain plausible.",
    ),
  );
}

function briefing(data: DataBundle, facts: Facts): Chapter {
  const headline = data["narrative.json"].headline;
  const id = headline.key_fact_id ?? "q5.beta.daily.n500_tri.usdinr_two_factor";
  const active = headline.action === "NO-ACTION" || headline.action === "MONITOR";
  if (!active || id !== "q5.beta.daily.n500_tri.usdinr_two_factor") {
    return chapter(
      "answer",
      "Investment committee briefing",
      "Committee decision",
      "Committee assessment",
      prose("p", headline.sentence, facts),
      prose("p", headline.action_sentence, facts),
    );
  }
  const panel = chapter(
    "answer",
    "Investment committee briefing",
    "Committee decision",
    "Monitor rupee stress. Keep the equity allocation in place.",
    text(
      "A weaker rupee tended to coincide with lower Indian equity returns. The holdout tests gave the committee no basis for switching on a hedge or rebalancing after a sharp move.",
    ),
    el(
      "div",
      "pv-hero",
      el("h2", "pv-sub", "Nifty 500 sensitivity to the rupee"),
      el("div", "pv-hero__number", statValue(facts, id, "pv-big"), el("span", "pv-hero__unit", "%")),
      el(
        "p",
        "pv-hero__caption",
        "Estimated change in the daily Nifty 500 total return for a 1% rise in USD/INR, holding the dollar price of Brent fixed.",
      ),
      el(
        "p",
        "pv-meta",
        fact(facts, id, true),
        "% · ",
        sampleSize(facts, id),
        " daily returns · descriptive estimate",
      ),
    ),
  );
  panel.node.classList.add("pv-chapter--answer");
  return panel;
}

export interface Story {
  node: HTMLElement;
  activate(): void;
  deactivate(): void;
}

export function story(data: DataBundle, facts: Facts, toDetailed: (id: string) => void): Story {
  const builders = [
    () => briefing(data, facts),
    () => firstLook(facts),
    () => overTime(data, facts),
    () => separate(data, facts),
    () => whereCrude(facts),
    () => tests(data, facts),
    () => dataStep(data, facts),
  ];
  const chapters: Chapter[] = [];
  for (const build of builders) {
    try {
      const entry = build();
      const target: Record<string, [string, string]> = {
        answer: ["commentary", "Open monitoring playbook"],
        data: ["audit", "Inspect sources and alignment"],
        first: ["heatmap", "Compare correlations by frequency"],
        time: ["rolling", "Explore rolling windows and events"],
        separate: ["rupees", "Compare model estimates"],
        crude: ["regimes", "Inspect market conditions"],
        tests: ["decisions", "Review benchmarks and decision thresholds"],
      };
      const [id, label] = target[entry.id]!;
      const link = el("a", "pv-evidence", label + " →");
      link.href = "#" + id;
      link.addEventListener("click", (event) => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        toDetailed(id);
      });
      if (entry.id !== "data" && entry.id !== "tests") {
        entry.node.append(el("p", "pv-note", data["meta.json"].fx_sign_phrase));
      }
      entry.node.append(link);
      chapters.push(entry);
    } catch (error) {
      if (!(error instanceof FactLookupError)) throw error;
    }
  }
  const progress = el("div", "pv-progress", el("span", "pv-progress__bar"));
  const picker = el("select");
  picker.setAttribute("aria-label", "Jump to an overview section");
  for (const entry of chapters) {
    const option = el("option", "", entry.nav);
    option.value = entry.id;
    picker.append(option);
  }
  picker.addEventListener("change", () => {
    const entry = chapters.find((item) => item.id === picker.value);
    entry?.node.scrollIntoView({ block: "start" });
  });
  const mobile = el("label", "pv-picker", "Jump to", picker);
  const rail = el("nav", "pv-rail");
  rail.setAttribute("aria-label", "Dashboard sections in this overview");
  const links = chapters.map((entry) => {
    const link = el("a", "", entry.nav);
    link.href = "#story-" + entry.id;
    link.addEventListener("click", (event) => {
      event.preventDefault();
      entry.node.scrollIntoView({ behavior: motion() ? "smooth" : "auto", block: "start" });
    });
    rail.append(link);
    return link;
  });
  const node = el(
    "div",
    "pv",
    progress,
    mobile,
    el("div", "pv-layout", rail, el("article", "pv-article", ...chapters.map((entry) => entry.node))),
  );
  node.setAttribute("role", "main");
  node.hidden = true;
  const motion = () =>
    typeof matchMedia !== "function" || !matchMedia("(prefers-reduced-motion: reduce)").matches;
  const current =
    typeof IntersectionObserver === "undefined"
      ? null
      : new IntersectionObserver(
          (entries) => {
            for (const entry of entries) {
              if (!entry.isIntersecting) continue;
              const index = chapters.findIndex((c) => c.node === entry.target);
              picker.value = chapters[index]!.id;
              links.forEach((link, i) => {
                if (i === index) link.setAttribute("aria-current", "location");
                else link.removeAttribute("aria-current");
              });
            }
          },
          { rootMargin: "-45% 0px -50% 0px" },
        );
  function onScroll() {
    const max = document.documentElement.scrollHeight - innerHeight;
    progress.style.setProperty("--p", String(max > 0 ? scrollY / max : 0));
  }
  return {
    node,
    activate() {
      node.hidden = false;
      for (const entry of chapters) {
        current?.observe(entry.node);
      }
      addEventListener("scroll", onScroll, { passive: true });
      if (scrollY) scrollTo({ top: 0 });
      onScroll();
    },
    deactivate() {
      node.hidden = true;
      current?.disconnect();
      removeEventListener("scroll", onScroll);
    },
  };
}
