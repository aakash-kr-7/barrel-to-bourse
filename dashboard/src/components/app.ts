import { chartOptions, disposeCharts, prepareCharts } from "../charts/base";
import { runParityCase } from "../engine";
import { Facts } from "../format/facts";
import { renderAi, renderAudit, renderCompile, renderDictionary } from "../sections/audit";
import { renderCommentary } from "../sections/commentary";
import type { Context } from "../sections/context";
import { renderDecisions } from "../sections/decisions";
import { renderHeadline } from "../sections/headline";
import { renderHeatmap } from "../sections/heatmap";
import { renderLeadLag } from "../sections/leadlag";
import { renderMetrics } from "../sections/metrics";
import { renderRegimes } from "../sections/regimes";
import { renderReplay } from "../sections/replay";
import { renderRolling } from "../sections/rolling";
import { renderRupees } from "../sections/rupees";
import { renderSpread } from "../sections/spread";
import { story as buildStory } from "../story/story";
import { brentMethods } from "../story/committee";
import { verdicts } from "../sections/verdicts";
import { presetFor, readHash, writeHash, type PresetId } from "../state/hash";
import { defaultFilters, isExplore, type Filters } from "../state/mode";
import { createSelection, FX_LABEL } from "../state/selection";
import type { DataBundle } from "../types/contract";
import { renderBanners } from "./banners";
import { decorate, labelOutput, SCOPE_TEXT, type SectionInputs } from "./chapters";
import { el, errorBox } from "./dom";
import { evidenceDialog } from "./evidence";
import { shell } from "./filters";
import { chapterNav } from "./nav";

// Detailed analysis order follows the assignment's expected output: key metrics, the
// five questions, regimes and decision, commentary, then the data notes.
const sections = [
  { id: "metrics", renderer: renderMetrics, inputs: "filters" },
  { id: "headline", renderer: renderHeadline, inputs: "fixed" },
  { id: "heatmap", renderer: renderHeatmap, inputs: "filters" },
  { id: "rolling", renderer: renderRolling, inputs: "filters" },
  { id: "leadlag", renderer: renderLeadLag, inputs: "filters" },
  { id: "spread", renderer: renderSpread, inputs: "range" },
  { id: "rupees", renderer: renderRupees, inputs: "filters" },
  { id: "regimes", renderer: renderRegimes, inputs: "index" },
  { id: "decisions", renderer: renderDecisions, inputs: "fixed" },
  { id: "commentary", renderer: renderCommentary, inputs: "fixed" },
  { id: "compile", renderer: renderCompile, inputs: "fixed" },
  { id: "ai", renderer: renderAi, inputs: "fixed" },
  { id: "audit", renderer: renderAudit, inputs: "fixed" },
  { id: "dictionary", renderer: renderDictionary, inputs: "fixed" },
] as const;

type View = "overview" | "analysis" | "replay";
const VIEWS: readonly [View, string, string][] = [
  ["overview", "dashboard", "Overview"],
  ["analysis", "analysis", "Detailed analysis"],
  ["replay", "replay", "Run a simulation"],
];

/** The assignment's expected output, where each element lives and whether it follows filters. */
function outputMap() {
  const link = (id: string, label: string) => {
    const node = el("a", "", label);
    node.href = "#" + id;
    return node;
  };
  const scope = (inputs: SectionInputs | "route") => {
    const node = el(
      "span",
      "output-scope",
      inputs === "route" ? "Filter controls" : (inputs === "fixed" ? "▣ " : "↔ ") + SCOPE_TEXT[inputs],
    );
    node.dataset.scope = inputs;
    return node;
  };
  const rows: [string, HTMLElement[], SectionInputs | "route"][] = [
    ["Headline and recommendation", [link("dashboard", "Overview")], "fixed"],
    [
      "Key metrics: latest level and year-to-date change, current 60-session correlations vs their full history",
      [link("metrics", "Market numbers")],
      "filters",
    ],
    ["Key metrics: Nifty betas to crude and " + FX_LABEL, [link("headline", "Full-study betas")], "fixed"],
    ["Correlation heatmap with daily, weekly, monthly and FY toggle", [link("heatmap", "Q1")], "filters"],
    ["Rolling correlation since 2016, events marked", [link("rolling", "Q2")], "filters"],
    ["Lead–lag chart", [link("leadlag", "Q3")], "filters"],
    ["Nifty 500 vs Nifty 50", [link("spread", "Q4")], "range"],
    ["Crude in rupees vs crude in dollars", [link("rupees", "Q5")], "filters"],
    [
      "Drill-down: date range, return frequency, crude in USD or INR, index",
      [link("filters", "Filters")],
      "route",
    ],
    [
      "Commentary and recommendation",
      [link("commentary", "Commentary"), link("decisions", "Decision tests")],
      "fixed",
    ],
    [
      "Data notes: sources, date range, last refresh and known limits",
      [link("audit", "Sources and limits"), link("compile", "Compile"), link("ai", "AI use")],
      "fixed",
    ],
  ];
  const tableNode = el(
    "table",
    "data-table output-map",
    el("caption", "", "Assignment expected output and where to find it"),
    el(
      "thead",
      "",
      el(
        "tr",
        "",
        ...["Expected output", "Section", "Filters"].map((label) => {
          const th = el("th", "", label);
          th.scope = "col";
          return th;
        }),
      ),
    ),
    el(
      "tbody",
      "",
      ...rows.map(([label, links, inputs]) => {
        const th = el("th", "", label);
        th.scope = "row";
        const where = el("td", "output-map__links");
        links.forEach((node, index) => where.append(...(index ? [" · ", node] : [node])));
        return el("tr", "", th, where, el("td", "", scope(inputs)));
      }),
    ),
  );
  return el("div", "table-scroll", tableNode);
}

export function mountApp(root: HTMLElement, data: DataBundle, initialHash = location.hash) {
  const t0 = performance.now(),
    meta = data["meta.json"],
    facts = new Facts(data["facts.json"]);
  const defaults = defaultFilters(meta.analysis_start, meta.analytical_cutoff);
  const destinations = new Set([
    "dashboard",
    "analysis",
    "replay",
    "filters",
    ...sections.map(({ id }) => id),
    ...verdicts(data).map(({ anchor }) => anchor),
  ]);
  const sectionFor = (id: string) =>
    sections.find((entry) => entry.id === id || (entry.id === "decisions" && id.startsWith("decision-")));
  function viewId(raw: string) {
    const id = raw.startsWith("p=") ? new URLSearchParams(raw).get("v") : raw;
    return id === "story" ? "dashboard" : (id ?? "dashboard");
  }
  function route(hash: string) {
    const raw = hash.slice(1);
    const id = viewId(raw);
    return {
      id: destinations.has(id) ? id : "dashboard",
      ...readHash(raw.startsWith("p=") ? hash : "", defaults),
    };
  }
  const initial = route(initialHash);
  let filters = initial.filters,
    preset = initial.preset;
  let explore = isExplore(filters, defaults);
  let selection = createSelection(data, filters);
  let printState: { filters: Filters; preset: PresetId } | undefined;
  let activeId = initial.id;
  let printing = false;
  let dark = false;
  // Local-file storage can be disabled by the browser.
  try {
    dark = localStorage.getItem("crn-theme") === "dark";
  } catch {
    /* Use the default theme. */
  }
  const context = (): Context => ({ data, facts, filters, explore, selection });
  document.querySelector(".skip-link")?.addEventListener("click", (event) => {
    event.preventDefault();
    focusView("dashboard");
  });
  renderBanners(root, meta);
  const bar = shell(
    meta,
    facts,
    defaults,
    filters,
    (next, period) => apply(next, period),
    () => apply(defaults, "full"),
    toggleTheme,
  );
  bar.sync(filters, preset, initial.invalid);
  const notice = el("p", "print-notice", "Printed in explore mode — not the signed-off result");
  notice.hidden = true;
  const main = el("main");
  main.id = "main";
  main.tabIndex = -1;
  const nav = chapterNav(navigate);
  const storyView = buildStory(context());
  const routes = el("nav", "route-nav");
  routes.setAttribute("aria-label", "Views");
  const routeLinks = new Map<View, HTMLAnchorElement>();
  for (const [view, id, label] of VIEWS) {
    const link = el("a", "route-nav__link", label);
    link.href = "#" + id;
    link.dataset.view = view;
    routeLinks.set(view, link);
    routes.append(link);
  }
  bar.node.querySelector(".appbar__inner")?.insertBefore(routes, bar.node.querySelector(".appbar__state"));
  const analysisTitle = el("h1", "analysis-title", "Detailed analysis");
  analysisTitle.id = "analysis-title";
  const analysisIntro = el(
    "section",
    "analysis-intro",
    analysisTitle,
    el(
      "p",
      "",
      "Each section is labelled with the assignment output it delivers. ",
      el("strong", "", "↔ Follows filters"),
      " marks exhibits that recompute for your date range, frequency, crude currency or index. ",
      el("strong", "", "▣ Fixed result"),
      " marks registered study results that do not change.",
    ),
    ...(data.brentIncrement ? [brentMethods(data.brentIncrement)] : []),
    outputMap(),
  );
  analysisIntro.id = "analysis";
  const nodes = sections.map(({ id }) => {
    const slot = el("div", "section-slot");
    slot.dataset.slot = id;
    return slot;
  });
  const detail = el("div", "report-detail", analysisIntro, bar.evidenceBar, ...nodes);
  const replayView = renderReplay(context());
  const views: Record<View, HTMLElement> = {
    overview: el("div", "view view--overview", storyView.node),
    analysis: el("div", "view view--analysis layout", nav.node, detail),
    replay: el("div", "view view--replay", replayView),
  };
  for (const [view, node] of Object.entries(views)) node.dataset.view = view;
  main.append(views.overview, views.analysis, views.replay);
  bar.node.append(el("p", "fx-legend", meta.fx_sign_phrase));
  root.append(bar.node, notice, main);
  evidenceDialog(root, context);
  const motion = () =>
    typeof matchMedia !== "function" || !matchMedia("(prefers-reduced-motion: reduce)").matches;

  function viewHash(id: string, link = false) {
    const filtered =
      explore || filters.crude !== defaults.crude || filters.index !== defaults.index || preset !== "full";
    if (!filtered) return id === "dashboard" && !link ? "" : "#" + id;
    const hash = writeHash(filters, preset);
    return hash + "&v=" + id;
  }

  function syncLinks(root: HTMLElement) {
    for (const link of root.querySelectorAll<HTMLAnchorElement>('a[href^="#"]')) {
      const id = viewId(link.hash.slice(1));
      if (destinations.has(id)) link.href = viewHash(id, true);
    }
  }

  const viewOf = (id: string): View =>
    id === "dashboard" ? "overview" : id === "replay" ? "replay" : "analysis";
  let activeView: View | undefined;
  function showView(view: View) {
    if (view === activeView) return;
    activeView = view;
    for (const [key, node] of Object.entries(views)) node.hidden = key !== view;
    for (const [key, link] of routeLinks) {
      if (key === view) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    document.title = (VIEWS.find(([key]) => key === view)?.[2] ?? "") + " · " + meta.title;
  }

  function focusView(id: string) {
    const target =
      id === "analysis"
        ? document.getElementById("analysis-title")
        : id === "replay"
          ? document.getElementById("replay-title")
          : document.getElementById(id);
    if (target) {
      for (let parent = target.parentElement; parent && parent !== main; parent = parent.parentElement)
        if (parent instanceof HTMLDetailsElement) parent.open = true;
    }
    const heading = target?.querySelector<HTMLElement>(
      id === "filters" ? "#preset" : ".section-heading > h2, h1, h3",
    );
    (target ?? main).scrollIntoView?.({ block: "start" });
    const focus = heading ?? target ?? main;
    focus.tabIndex = -1;
    focus.focus({ preventScroll: true });
  }

  function updatedSections() {
    if (!explore) return new Set<string>();
    const customRange = filters.start !== defaults.start || filters.end !== defaults.end;
    const ids = new Set<string>();
    for (const entry of sections) {
      if (entry.inputs === "filters" || (entry.inputs === "range" && customRange)) ids.add(entry.id);
    }
    return ids;
  }

  function show(id: string, focus = false) {
    activeId = id;
    showView(viewOf(id));
    const current = sectionFor(id) ?? ({ id: "dashboard", inputs: "fixed" } as const);
    bar.syncSection(current);
    syncLinks(bar.evidenceBar);
    nav.mark(
      ["analysis", "filters"].includes(id) ? id : current.id,
      (key) => viewHash(key, true),
      updatedSections(),
    );
    if (focus) focusView(id);
  }

  function navigate(id: string) {
    const hash = viewHash(id, true);
    if (location.hash !== hash) {
      const url = new URL(location.href);
      url.hash = hash;
      history.pushState(null, "", url.href);
    }
    show(id, true);
  }

  function updateTheme() {
    const darkMode = dark && !printing;
    document.documentElement.dataset.theme = darkMode ? "dark" : "light";
    bar.syncTheme(darkMode);
    // ECharts resolves the token colours into SVG paint when the sections render.
    nodes.forEach((slot, index) => {
      if (slot.querySelector(".plot, .forest")) render(index);
    });
  }

  function toggleTheme() {
    dark = !dark;
    try {
      localStorage.setItem("crn-theme", dark ? "dark" : "light");
    } catch {
      /* The current view can still change theme. */
    }
    updateTheme();
  }

  function render(index: number, refreshed = false) {
    const target = nodes[index]!,
      descriptor = sections[index]!;
    disposeCharts(target);
    try {
      const node = descriptor.renderer(context());
      decorate(node, context());
      labelOutput(node, descriptor.inputs);
      syncLinks(node);
      target.replaceChildren(node);
    } catch (error) {
      target.replaceChildren(errorBox(error));
    }
    // A short fade on the chapters a filter change recomputed, so the eye can follow
    // what moved (D-131). Skipped entirely under prefers-reduced-motion.
    if (refreshed && motion()) {
      delete target.dataset.refreshed;
      void target.offsetWidth;
      target.dataset.refreshed = "";
    }
  }

  function apply(next: Filters, period?: PresetId, write = true, invalid = false) {
    const old = filters,
      oldMode = explore;
    filters = { ...next };
    preset = period ?? presetFor(filters, defaults);
    explore = isExplore(filters, defaults);
    const rangeChanged = old.start !== filters.start || old.end !== filters.end;
    const freqChanged = old.freq !== filters.freq;
    const indexChanged = old.index !== filters.index;
    const crudeChanged = old.crude !== filters.crude;
    const changed = rangeChanged || freqChanged || indexChanged || crudeChanged;
    if (changed) {
      selection = createSelection(data, filters);
    }
    bar.sync(filters, preset, invalid);
    show(activeId);
    syncLinks(main);
    if (write) {
      const url = new URL(location.href);
      url.hash = viewHash(activeId);
      if (url.href !== location.href) history.replaceState(null, "", url.href);
    }
    if (oldMode !== explore)
      for (const note of main.querySelectorAll<HTMLElement>("[data-frozen-note]")) note.hidden = !explore;
    for (const [index, { inputs: kind }] of sections.entries()) {
      if (
        (kind === "filters" && changed) ||
        (kind === "range" && (rangeChanged || oldMode !== explore)) ||
        (kind === "index" && (indexChanged || oldMode !== explore))
      )
        render(index, true);
    }
  }
  function prepare(allCharts = false) {
    if (allCharts) prepareCharts(main);
  }
  updateTheme();
  sections.forEach((_, index) => render(index));
  syncLinks(main);
  show(initial.id);
  if (initialHash) focusView(initial.id);
  root.addEventListener("click", (event) => {
    if (
      event.defaultPrevented ||
      event.button ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    )
      return;
    const link = (event.target as Element).closest<HTMLAnchorElement>('a[href^="#"]');
    const id = viewId(link?.hash.slice(1) ?? "");
    if (!destinations.has(id)) return;
    event.preventDefault();
    navigate(id);
  });
  // The sticky header grows when the explore band shows; the rail and the scroll offset
  // follow its real height so nothing hides underneath it.
  if (typeof ResizeObserver !== "undefined") {
    const observer = new ResizeObserver(() => {
      const brand = bar.node.offsetHeight;
      const filtersHeight =
        getComputedStyle(bar.evidenceBar).position === "sticky" ? bar.evidenceBar.offsetHeight : 0;
      const style = document.documentElement.style;
      style.setProperty("--brand-h", brand + "px");
      style.setProperty("--header-h", brand + filtersHeight + "px");
    });
    observer.observe(bar.node);
    observer.observe(bar.evidenceBar);
  }
  const renderMs = performance.now() - t0;
  const restore = () => {
    const input = route(location.hash);
    const newView = input.id !== activeId;
    apply(input.filters, input.preset, false, input.invalid);
    if (newView) show(input.id, true);
  };
  window.addEventListener("hashchange", restore);
  window.addEventListener("beforeprint", () => {
    printing = true;
    // Print the whole report, whichever view is on screen.
    for (const node of Object.values(views)) node.hidden = false;
    if (explore) {
      printState = { filters, preset };
      apply(defaults, "full", false);
      notice.hidden = false;
    }
    if (dark) updateTheme();
    for (const drawer of main.querySelectorAll<HTMLDetailsElement>(
      ".detail-fold:not([open]), .print-audit:not([open])",
    )) {
      drawer.dataset.printOpened = "";
      drawer.open = true;
    }
    prepare(true);
  });
  window.addEventListener("afterprint", () => {
    for (const drawer of main.querySelectorAll<HTMLDetailsElement>("[data-print-opened]")) {
      drawer.open = false;
      delete drawer.dataset.printOpened;
    }
    if (printState) {
      apply(printState.filters, printState.preset, false);
      printState = undefined;
    }
    printing = false;
    if (dark) updateTheme();
    activeView = undefined;
    show(activeId);
    notice.hidden = true;
  });

  return {
    ready: true,
    mode: (): "explore" | "signed-off" => (explore ? "explore" : "signed-off"),
    factsSha256: meta.facts_sha256,
    parity: () =>
      data["parity_cases.json"].cases.map((entry) =>
        runParityCase(
          entry,
          data["returns_daily.json"],
          data["levels_daily.json"],
          meta.analytical_cutoff,
          data["parity_cases.json"].tolerance,
        ),
      ),
    renderMs,
    setFilters: async (next: Partial<Filters>) => {
      apply({ ...filters, ...next });
    },
    headlineText: () => document.querySelector("#dashboard h1")?.textContent ?? "",
    exploreSample: () => selection.sample(),
    prepare,
    measureFullDailyExplore: () => {
      const start = performance.now();
      const full = createSelection(data, defaults);
      full.sample();
      full.roll("brent_usd__n500", 180);
      return performance.now() - start;
    },
    chartOptions: () => chartOptions(main),
  };
}
