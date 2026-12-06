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
import { renderRolling } from "../sections/rolling";
import { renderRupees } from "../sections/rupees";
import { renderSpread } from "../sections/spread";
import { story as buildStory } from "../story/story";
import { verdicts } from "../sections/verdicts";
import { presetFor, readHash, writeHash, type PresetId } from "../state/hash";
import { defaultFilters, isExplore, type Filters } from "../state/mode";
import { createSelection } from "../state/selection";
import type { DataBundle } from "../types/contract";
import { renderBanners } from "./banners";
import { decorate } from "./chapters";
import { el, errorBox } from "./dom";
import { evidenceDialog } from "./evidence";
import { shell } from "./filters";
import { chapterNav } from "./nav";

const sections = [
  { id: "headline", renderer: renderHeadline, inputs: "fixed" },
  { id: "decisions", renderer: renderDecisions, inputs: "fixed" },
  { id: "commentary", renderer: renderCommentary, inputs: "fixed" },
  { id: "metrics", renderer: renderMetrics, inputs: "filters" },
  { id: "heatmap", renderer: renderHeatmap, inputs: "filters" },
  { id: "rolling", renderer: renderRolling, inputs: "filters" },
  { id: "leadlag", renderer: renderLeadLag, inputs: "filters" },
  { id: "spread", renderer: renderSpread, inputs: "range" },
  { id: "rupees", renderer: renderRupees, inputs: "filters" },
  { id: "regimes", renderer: renderRegimes, inputs: "index" },
  { id: "compile", renderer: renderCompile, inputs: "fixed" },
  { id: "ai", renderer: renderAi, inputs: "fixed" },
  { id: "audit", renderer: renderAudit, inputs: "fixed" },
  { id: "dictionary", renderer: renderDictionary, inputs: "fixed" },
] as const;

export function mountApp(root: HTMLElement, data: DataBundle, initialHash = location.hash) {
  const t0 = performance.now(),
    meta = data["meta.json"],
    facts = new Facts(data["facts.json"]);
  const defaults = defaultFilters(meta.analysis_start, meta.analytical_cutoff);
  const destinations = new Set([
    "dashboard",
    "analysis",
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
  const jumps = el("nav", "report-jumps");
  jumps.setAttribute("aria-label", "Jump to report area");
  for (const [id, label] of [
    ["dashboard", "Overview"],
    ["analysis", "Five study questions"],
    ["metrics", "Market numbers"],
    ["filters", "Filters"],
    ["audit", "Data and sources"],
  ] as const) {
    const link = el("a", "", label);
    link.href = "#" + id;
    jumps.append(link);
  }
  const analysisTitle = el("h2", "report-analysis-title", "Five study questions");
  analysisTitle.id = "analysis";
  const questionLinks = el(
    "nav",
    "study-questions",
    ...(
      [
        ["heatmap", "How closely did returns move?"],
        ["rolling", "How did the link change?"],
        ["leadlag", "Which market moved first?"],
        ["spread", "Did the two Nifty indices differ?"],
        ["rupees", "Did pricing Brent in rupees help?"],
      ] as const
    ).map(([id, label]) => {
      const link = el("a", "", label);
      link.href = "#" + id;
      return link;
    }),
  );
  questionLinks.setAttribute("aria-label", "Five assignment questions");
  const nodes = sections.map(({ id }) => {
    const slot = el("div", "section-slot");
    slot.dataset.slot = id;
    return slot;
  });
  const byId = new Map(sections.map((section, i) => [section.id, nodes[i]!]));
  const first = ["heatmap", "rolling", "leadlag", "spread", "rupees", "metrics"] as const;
  const detail = el("div", "report-detail", ...new Set([...first.map((id) => byId.get(id)!), ...nodes]));
  main.append(
    storyView.node,
    bar.evidenceBar,
    jumps,
    analysisTitle,
    questionLinks,
    el("div", "layout", nav.node, detail),
  );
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

  function focusView(id: string) {
    const target = document.getElementById(id);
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
    const current = sectionFor(id) ?? ({ id: "dashboard", inputs: "fixed" } as const);
    bar.syncSection(current);
    syncLinks(bar.evidenceBar);
    nav.mark(current.id, (key) => viewHash(key, true), updatedSections());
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
      style.setProperty("--jumps-h", jumps.offsetHeight + "px");
      style.setProperty("--header-h", brand + filtersHeight + "px");
    });
    observer.observe(bar.node);
    observer.observe(bar.evidenceBar);
    observer.observe(jumps);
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
