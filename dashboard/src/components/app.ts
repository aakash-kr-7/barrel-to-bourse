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
import { story as buildStory, type Story } from "../story/story";
import { verdicts } from "../sections/verdicts";
import { presetFor, readHash, writeHash, type PresetId } from "../state/hash";
import { defaultFilters, isExplore, type Filters } from "../state/mode";
import { createSelection } from "../state/selection";
import type { DataBundle } from "../types/contract";
import { renderBanners } from "./banners";
import { decorate } from "./chapters";
import { el, errorBox } from "./dom";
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
  const destinations = new Map<string, number>(sections.map(({ id }, index) => [id, index]));
  const decisionIndex = sections.findIndex(({ id }) => id === "decisions");
  for (const { anchor } of verdicts(data)) destinations.set(anchor, decisionIndex);
  function viewId(raw: string) {
    return raw.startsWith("p=") ? (new URLSearchParams(raw).get("v") ?? "headline") : raw;
  }
  function route(hash: string) {
    const raw = hash.slice(1);
    const id = viewId(raw);
    return {
      id: destinations.has(id) ? id : "headline",
      ...readHash(destinations.has(raw) || ["story", "dashboard"].includes(raw) ? "" : hash, defaults),
    };
  }
  const initial = route(initialHash);
  const isOverviewHash = (hash: string) => ["story", "dashboard"].includes(viewId(hash.slice(1)));
  let filters = initial.filters,
    preset = initial.preset;
  let explore = isExplore(filters, defaults);
  let selection = createSelection(data, filters);
  let printState: { filters: Filters; preset: PresetId } | undefined;
  let active = 0;
  let activeId = "headline";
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
    const opening = storyOn && storyView?.node.querySelector<HTMLElement>("h1");
    if (opening) {
      opening.tabIndex = -1;
      opening.focus();
    } else focusView(sections[active]!.id);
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
  const layout = el("div", "layout", nav.node, main);
  bar.node.append(el("p", "fx-legend", meta.fx_sign_phrase));
  root.append(bar.node, bar.evidenceBar, notice, layout);
  const nodes = sections.map((entry) => {
    const slot = el("div", "section-slot");
    slot.dataset.slot = entry.id;
    slot.hidden = true;
    return slot;
  });
  main.append(...nodes);

  // Build the committee overview on first use. Both views use the same filter state.
  let storyView: Story | undefined;
  let storyOn = false;
  const switchDetailed = el("button", "", "Detailed analysis");
  const switchStory = el("button", "", "Dashboard");
  for (const button of [switchDetailed, switchStory]) button.type = "button";
  const viewSwitch = el("div", "view-switch", switchStory, switchDetailed);
  viewSwitch.setAttribute("role", "group");
  viewSwitch.setAttribute("aria-label", "Dashboard view");
  bar.node.querySelector(".appbar__state")?.prepend(viewSwitch);
  function setView(next: boolean, write = true) {
    // Capture overview scroll before switching the layout above it.
    if (!next) storyView?.deactivate();
    storyOn = next;
    switchStory.setAttribute("aria-pressed", String(next));
    switchDetailed.setAttribute("aria-pressed", String(!next));
    document.documentElement.dataset.view = next ? "story" : "detailed";
    if (next) {
      if (!storyView) {
        storyView = buildStory(context(), (id) => {
          setView(false, false);
          navigate(id);
        });
        root.append(storyView.node);
      }
      storyView.activate();
      bar.syncSection({ id: "dashboard", inputs: "filters" });
      syncLinks(bar.evidenceBar);
    } else {
      show(activeId);
      if (write) scrollTo({ top: 0 });
    }
    if (write) {
      try {
        localStorage.setItem("crn-view", next ? "story" : "detailed");
      } catch {
        /* The current page still switches. */
      }
      const url = new URL(location.href);
      url.hash = viewHash(next ? "dashboard" : activeId, true);
      if (url.href !== location.href) history.replaceState(null, "", url.href);
      (next ? switchStory : switchDetailed).focus({ preventScroll: true });
    }
  }
  switchStory.addEventListener("click", () => setView(true));
  switchDetailed.addEventListener("click", () => setView(false));
  const rendered = new Set<number>();
  const motion = () =>
    typeof matchMedia !== "function" || !matchMedia("(prefers-reduced-motion: reduce)").matches;

  function viewHash(id: string, link = false) {
    const filtered =
      explore || filters.crude !== defaults.crude || filters.index !== defaults.index || preset !== "full";
    if (!filtered) return id === "headline" && !link ? "" : "#" + id;
    const hash = writeHash(filters, preset);
    return id === "headline" ? hash : hash + "&v=" + id;
  }

  function syncLinks(root: HTMLElement) {
    for (const link of root.querySelectorAll<HTMLAnchorElement>('a[href^="#"]')) {
      const id = viewId(link.hash.slice(1));
      if (destinations.has(id)) link.href = viewHash(id, true);
    }
  }

  function focusView(id: string) {
    const target = document.getElementById(id) ?? nodes[active]!.firstElementChild;
    if (target) {
      for (let parent = target.parentElement; parent && parent !== main; parent = parent.parentElement)
        if (parent instanceof HTMLDetailsElement) parent.open = true;
    }
    const heading = target?.querySelector<HTMLElement>(":scope > .section-heading > h2, :scope > h3");
    (target ?? main).scrollIntoView?.({ block: "start" });
    const focus = heading ?? main;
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
    active = destinations.get(id) ?? 0;
    if (!rendered.has(active)) render(active);
    for (const [index, slot] of nodes.entries()) slot.hidden = index !== active;
    const current = sections[active]!;
    bar.syncSection({ id: current.id, inputs: current.inputs });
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
    for (const index of rendered) {
      if (nodes[index]!.querySelector(".plot, .forest")) render(index);
    }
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
    rendered.add(index);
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
    if (rangeChanged || freqChanged || indexChanged || crudeChanged)
      selection = createSelection(data, filters);
    const current = sections[active]!;
    bar.sync(
      filters,
      preset,
      invalid,
      storyOn ? { id: "dashboard", inputs: "filters" } : { id: current.id, inputs: current.inputs },
    );
    nav.mark(current.id, (key) => viewHash(key, true), updatedSections());
    syncLinks(bar.evidenceBar);
    syncLinks(main);
    if (rangeChanged || freqChanged || indexChanged || crudeChanged) storyView?.sync(context());
    if (write) {
      const url = new URL(location.href);
      url.hash = viewHash(storyOn ? "dashboard" : activeId);
      if (url.href !== location.href) history.replaceState(null, "", url.href);
    }
    if (oldMode !== explore)
      for (const note of main.querySelectorAll<HTMLElement>("[data-frozen-note]")) note.hidden = !explore;
    for (const index of rendered) {
      const kind = sections[index]!.inputs;
      if (
        (kind === "filters" && (freqChanged || rangeChanged || indexChanged || crudeChanged)) ||
        (kind === "range" && (rangeChanged || oldMode !== explore)) ||
        (kind === "index" && (indexChanged || oldMode !== explore))
      )
        render(index, true);
    }
  }
  function prepare(allCharts = false) {
    for (const [index] of sections.entries()) if (!rendered.has(index)) render(index);
    if (allCharts) for (const slot of nodes) if (!slot.hidden) prepareCharts(slot);
  }
  updateTheme();
  show(initial.id, initial.id !== "headline");
  let preferOverview = true;
  try {
    preferOverview = localStorage.getItem("crn-view") !== "detailed";
  } catch {
    /* No stored preference. */
  }
  setView(isOverviewHash(initialHash) || (!initialHash && preferOverview), false);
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
    if (storyOn) setView(false, false);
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
    if (isOverviewHash(location.hash) || (!location.hash && preferOverview)) {
      if (!storyOn) setView(true, false);
      const input = route(location.hash);
      apply(input.filters, input.preset, false, input.invalid);
      return;
    }
    if (storyOn) setView(false, false);
    const input = route(location.hash);
    const newView = input.id !== activeId;
    apply(input.filters, input.preset, false, input.invalid);
    if (newView) show(input.id, true);
  };
  window.addEventListener("hashchange", restore);
  let printOverview = false;
  window.addEventListener("beforeprint", () => {
    printOverview = storyOn;
    if (storyOn) setView(false, false);
    printing = true;
    if (explore) {
      printState = { filters, preset };
      apply(defaults, "full", false);
      notice.hidden = false;
    }
    for (const slot of nodes) {
      if (slot.dataset.slot !== "dictionary") slot.hidden = false;
    }
    if (dark) updateTheme();
    prepare();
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
    if (printOverview) setView(true, false);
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
    headlineText: () => document.getElementById("headline")?.textContent ?? "",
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
