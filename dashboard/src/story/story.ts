// Story view (D-134): how the conclusion was reached, step by step, for a reader who
// wants the reasoning without the full analysis. It reads the same facts and result files
// as the detailed dashboard and recomputes nothing. Every number is a registered fact
// rendered through `fact()`, so its text matches facts.json exactly. Motion is decoration:
// it replays when a chapter re-enters the screen and is off under reduced motion.
import { el, fact } from "../components/dom";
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

/** A fact whose characters roll into place; textContent stays identical to the display. */
function roll(facts: Facts, id: string, className = ""): HTMLElement {
  const node = fact(facts, id);
  if (className) node.classList.add(...className.split(" "));
  const text = node.textContent ?? "";
  node.replaceChildren(
    ...[...text].map((char, index) => {
      const span = el("span", "pv-char", char);
      span.style.setProperty("--c", String(index));
      return span;
    }),
  );
  node.setAttribute("aria-label", text);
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
    el("h2", "pv-title", title),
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

function rowValue(facts: Facts, id: string, withN = false) {
  const value = el("span", "pv-row__value", roll(facts, id, "pv-mid"));
  if (facts.get(id).ci_low !== null) {
    const small = el("small", "", fact(facts, id, true));
    if (withN) {
      const n = el("span", "fact", facts.partDisplay(id, "n"));
      n.dataset.factId = id;
      n.dataset.factPart = "n";
      small.append(" · ", n, " days");
    }
    value.append(small);
  }
  return value;
}

function opening(): Chapter {
  const s = chapter(
    "question",
    "The question",
    "The question",
    "When crude oil or the rupee moves sharply, should an Indian equity committee do something about it?",
    text("This page walks through how I answered that, one step at a time. The answer is at the end."),
    el("p", "pv-scroll", "Scroll"),
  );
  s.node.classList.add("pv-chapter--open");
  return s;
}

function dataStep(data: DataBundle, facts: Facts): Chapter {
  const meta = data["meta.json"];
  const start = Date.parse(meta.analysis_start),
    split = Date.parse("2024-01-01"),
    end = Date.parse(meta.analytical_cutoff);
  const dev = el(
    "div",
    "pv-span__part pv-span__part--dev",
    el("b", "", "Used to build the method"),
    el("span", "", meta.analysis_start + " to 2023-12-31"),
  );
  dev.style.flexGrow = String(split - start);
  const held = el(
    "div",
    "pv-span__part pv-span__part--held",
    el("b", "", "Sealed until the tests were fixed"),
    el("span", "", "2024-01-01 to ", fact(facts, meta.cutoff_fact_id)),
  );
  held.style.flexGrow = String(end - split);
  const sources = el(
    "ul",
    "pv-sources",
    ...[
      ["Brent crude", "EIA, in dollars", "var(--s-brent-usd)"],
      ["Rupee per dollar", "RBI, then FBIL", "var(--s-usdinr)"],
      ["Nifty 50", "NSE", "var(--s-n50)"],
      ["Nifty 500", "NSE", "var(--s-n500)"],
    ].map(([name, from, colour]) =>
      tone(el("li", "", el("span", "pv-swatch"), el("b", "", name!), el("span", "", from!)), colour!),
    ),
  );
  return chapter(
    "data",
    "Step 1",
    "The data",
    "Four public series, lined up day by day.",
    sources,
    el("div", "pv-span", dev, held),
    el(
      "p",
      "pv-stat",
      roll(facts, "data.panel.rows.daily.in_sample", "pv-mid"),
      el("span", "", "trading days on which every market was open"),
    ),
    text(
      "I kept only days on which all four markets traded, so nothing is filled in. The last two years were locked away so they could be used once, as a fair test.",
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
    "Step 2",
    "First look",
    "On an ordinary day, a weaker rupee went with a falling market. Crude barely registered.",
    el("p", "pv-axis", el("span", "", "moves against the Nifty 500"), el("span", "", "moves with it")),
    rows,
    text("Daily correlation with the Nifty 500 over the whole sample. The band is the 95% interval."),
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
      el("p", "pv-stat", el("span", "pv-swatch"), roll(facts, id, "pv-mid"), el("span", "", label)),
      colour,
    );
  return chapter(
    "time",
    "Step 3",
    "Over time",
    "That was not one lucky stretch. The rupee link held for ten years; crude's kept switching sides.",
    el(
      "div",
      "pv-stats",
      stat(
        "kpi.corr60.shareneg.usdinr__n500_tri",
        "of sixty-day windows had a negative rupee link",
        "var(--s-usdinr)",
      ),
      stat("kpi.corr60.shareneg.brent_usd__n500_tri", "did for crude", "var(--s-brent-usd)"),
    ),
    frame,
    years,
    text(
      "Each line is the correlation over the previous sixty trading days. Below the middle line, the two moved in opposite directions. Ticks are verified market events: hover to read them.",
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
  const top = Math.max(...parts.map(([, id]) => Number(facts.get(id).value)));
  for (const [label, id, colour] of parts) {
    const fill = el("span", "pv-share__fill");
    fill.style.setProperty("--w", (Number(facts.get(id).value) / top) * 100 + "%");
    shares.append(
      tone(
        el("div", "pv-share", el("span", "", label), el("span", "pv-share__track", fill), fact(facts, id)),
        colour,
      ),
    );
  }
  return chapter(
    "separate",
    "Step 4",
    "Separating the two",
    "Put both in one model and the rupee carries the link. Crude's own effect is close to zero.",
    text(
      "Crude priced in rupees mixes the oil price with the exchange rate, so I used dollar crude and the rupee side by side. Each bar is the Nifty 500's average same-day move, holding the other one fixed.",
    ),
    rows,
    el("h3", "pv-sub", "Share of daily Nifty 500 movement each one explains (R²)"),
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
        el("div", "pv-share", el("span", "", label), el("span", "pv-share__track", fill), fact(facts, id)),
        "var(--s-usdinr)",
      ),
    );
  }
  return chapter(
    "crude",
    "Step 5",
    "Where crude matters",
    "Crude's average hides two opposite patterns. The rupee's link gets stronger when markets are stressed.",
    text(
      "I split days by whether Brent and the US VIX (a gauge of market fear) moved in the same or opposite directions. The VIX closes in New York, after Indian markets, so this explains past days; it cannot be used to trade.",
    ),
    rows,
    el("h3", "pv-sub", "Nifty 500 move for a 1% weaker rupee"),
    vol,
  );
}

function tests(data: DataBundle, facts: Facts): Chapter {
  const H = "decision.holdout.";
  const numbers: Record<string, [string, string]> = {
    shock: [H + "shock_rd.n500.primary", "change in the chance of a bad week after a crude shock"],
    hedge: [H + "hedge_cvar_c_minus_s.n500_tri.base", "pp worse in the worst weeks than a fixed hedge"],
    model: [H + "downside_bss_vs_vol_pct.n500.holdout", "improvement over using recent volatility alone"],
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
      el("div", "pv-card__num", roll(facts, id, "pv-mid")),
      el("p", "pv-card__cap", caption),
      el("p", "pv-card__ci", fact(facts, id, true)),
    );
    card.dataset.kind = verdict.kind;
    card.style.setProperty("--i", String(index));
    cards.append(card);
  });
  return chapter(
    "tests",
    "Step 6",
    "The tests",
    "A pattern is not a trading rule, so I tested it on the two sealed years.",
    text(
      "Before opening 2024–26, I wrote down three tests and the result each needed to pass, froze them, and ran each one once. None passed.",
    ),
    cards,
    el(
      "p",
      "pv-note",
      "There were few crude shocks to learn from: the first test had a ",
      fact(facts, "decision.dev.power_at_min_rd.n500.primary"),
      " chance of detecting the effect it was looking for. So this is “not proven”, not “harmless”.",
    ),
  );
}

function conclusion(data: DataBundle, facts: Facts, toDetailed: () => void): Chapter {
  const key = data["narrative.json"].headline.key_fact_id ?? "q5.beta.daily.n500_tri.usdinr_two_factor";
  const entry = facts.get(key);
  const action = data["narrative.json"].headline.action;
  const more = el("button", "pv-cta", "See the full analysis →");
  more.type = "button";
  more.addEventListener("click", toDetailed);
  const s = chapter(
    "answer",
    "The answer",
    "The answer",
    "It is the rupee, not crude.",
    el(
      "div",
      "pv-hero",
      el("div", "pv-hero__number", roll(facts, key, "pv-big"), el("span", "pv-hero__unit", "%")),
      el(
        "p",
        "pv-hero__caption",
        "the Nifty 500's average move on a day the rupee weakens by 1%, with crude held fixed",
      ),
      track(entry.ci_low ?? 0, entry.ci_high ?? 0, Number(entry.value), -2, 0.5, "var(--s-usdinr)"),
      el(
        "p",
        "pv-meta",
        fact(facts, key, true),
        " · ",
        fact(facts, "data.panel.rows.daily.in_sample"),
        " trading days · an association, not a cause",
      ),
    ),
    el(
      "p",
      "pv-pill",
      el("span", "pv-pill__dot"),
      action === "NO-ACTION" || action === "MONITOR"
        ? "Recommendation: no action. Keep watching rupee-led stress."
        : action === "PENDING"
          ? "Recommendation pending sign-off"
          : "Recommendation: review the decision tests",
    ),
    text(
      "The link is real and has lasted. But none of the tests found a trade that would have helped, so the committee should watch the rupee rather than act on it.",
    ),
    more,
  );
  s.node.classList.add("pv-chapter--answer");
  return s;
}

export interface Story {
  node: HTMLElement;
  activate(): void;
  deactivate(): void;
}

export function story(data: DataBundle, facts: Facts, toDetailed: () => void): Story {
  const builders = [
    () => opening(),
    () => dataStep(data, facts),
    () => firstLook(facts),
    () => overTime(data, facts),
    () => separate(data, facts),
    () => whereCrude(facts),
    () => tests(data, facts),
    () => conclusion(data, facts, toDetailed),
  ];
  const chapters: Chapter[] = [];
  for (const build of builders) {
    try {
      chapters.push(build());
    } catch (error) {
      if (!(error instanceof FactLookupError)) throw error;
    }
  }
  const progress = el("div", "pv-progress", el("span", "pv-progress__bar"));
  const rail = el("nav", "pv-rail");
  rail.setAttribute("aria-label", "Story steps");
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
    el("div", "pv-layout", rail, el("article", "pv-article", ...chapters.map((entry) => entry.node))),
  );
  node.hidden = true;
  const motion = () =>
    typeof matchMedia !== "function" || !matchMedia("(prefers-reduced-motion: reduce)").matches;
  // Chapters animate in when they enter and reset when they leave, so the motion replays
  // whichever way the reader scrolls.
  const watch =
    typeof IntersectionObserver === "undefined"
      ? null
      : new IntersectionObserver(
          (entries) => {
            for (const entry of entries) entry.target.classList.toggle("is-in", entry.isIntersecting);
          },
          { threshold: 0.15 },
        );
  const current =
    typeof IntersectionObserver === "undefined"
      ? null
      : new IntersectionObserver(
          (entries) => {
            for (const entry of entries) {
              if (!entry.isIntersecting) continue;
              const index = chapters.findIndex((c) => c.node === entry.target);
              links.forEach((link, i) => link.toggleAttribute("aria-current", i === index));
            }
          },
          { rootMargin: "-45% 0px -50% 0px" },
        );
  if (!watch) for (const entry of chapters) entry.node.classList.add("is-in");
  function onScroll() {
    const max = document.documentElement.scrollHeight - innerHeight;
    progress.style.setProperty("--p", String(max > 0 ? scrollY / max : 0));
  }
  return {
    node,
    activate() {
      node.hidden = false;
      for (const entry of chapters) {
        watch?.observe(entry.node);
        current?.observe(entry.node);
      }
      addEventListener("scroll", onScroll, { passive: true });
      scrollTo({ top: 0 });
      onScroll();
    },
    deactivate() {
      node.hidden = true;
      watch?.disconnect();
      current?.disconnect();
      removeEventListener("scroll", onScroll);
    },
  };
}
