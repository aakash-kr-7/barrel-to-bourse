import { chartOptions, disposeCharts, prepareCharts } from "../charts/base";
import { runParityCase } from "../engine";
import { Facts } from "../format/facts";
import { provenance, renderAudit } from "../sections/audit";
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
import { presetFor, readHash, writeHash, type PresetId } from "../state/hash";
import { defaultFilters, isExplore, type Filters } from "../state/mode";
import { createSelection } from "../state/selection";
import type { DataBundle } from "../types/contract";
import { renderBanners } from "./banners";
import { decorate, SCOPE_TEXT, type Scope } from "./chapters";
import { el, errorBox } from "./dom";
import { shell } from "./filters";
import { chapterNav, handleInPageLinks } from "./nav";

const sections = [
  { id: "headline", renderer: renderHeadline, inputs: "fixed" },
  { id: "metrics", renderer: renderMetrics, inputs: "filters" },
  { id: "heatmap", renderer: renderHeatmap, inputs: "filters" },
  { id: "rolling", renderer: renderRolling, inputs: "filters" },
  { id: "leadlag", renderer: renderLeadLag, inputs: "filters" },
  { id: "spread", renderer: renderSpread, inputs: "range" },
  { id: "rupees", renderer: renderRupees, inputs: "filters" },
  { id: "regimes", renderer: renderRegimes, inputs: "index" },
  { id: "decisions", renderer: renderDecisions, inputs: "fixed" },
  { id: "commentary", renderer: renderCommentary, inputs: "fixed" },
  { id: "audit", renderer: renderAudit, inputs: "fixed" },
] as const;

export function mountApp(root: HTMLElement, data: DataBundle, initialHash = location.hash) {
  const t0 = performance.now(),
    meta = data["meta.json"],
    facts = new Facts(data["facts.json"]);
  const defaults = defaultFilters(meta.analysis_start, meta.analytical_cutoff);
  const initial = readHash(initialHash, defaults);
  let filters = initial.filters,
    preset = initial.preset;
  let explore = isExplore(filters, defaults);
  let selection = createSelection(data, filters);
  let printState: { filters: Filters; preset: PresetId } | undefined;
  const context = (): Context => ({ data, facts, filters, explore, selection });
  document.querySelector(".skip-link")?.addEventListener("click", (event) => {
    event.preventDefault();
    main.focus();
  });
  renderBanners(root, meta);
  const bar = shell(
    meta,
    facts,
    defaults,
    filters,
    (next, period) => apply(next, period),
    () => apply(defaults, "full"),
  );
  bar.sync(filters, preset, initial.invalid);
  const notice = el("p", "print-notice", "Printed in explore mode — not the signed-off result");
  notice.hidden = true;
  const main = el("main");
  main.id = "main";
  main.tabIndex = -1;
  const nav = chapterNav();
  const layout = el("div", "layout", nav.node, main);
  root.append(bar.node, notice, layout, el("footer", "footer", provenance(context())));
  const nodes = sections.map((entry) => {
    const slot = el("div", "section-slot");
    slot.dataset.slot = entry.id;
    return slot;
  });
  // The answer first; then the filter panel directly above the chapters it changes.
  const evidence = el("div", "evidence");
  main.append(nodes[0]!, bar.lens, evidence);
  evidence.append(...nodes.slice(1));
  const rendered = new Set<number>();
  const motion = () =>
    typeof matchMedia !== "function" || !matchMedia("(prefers-reduced-motion: reduce)").matches;

  function render(index: number, refreshed = false) {
    const target = nodes[index]!,
      descriptor = sections[index]!;
    disposeCharts(target);
    try {
      const node = descriptor.renderer(context());
      decorate(node, context());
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

  function syncScopes() {
    for (const tag of main.querySelectorAll<HTMLElement>(".scope-tag")) {
      const scope = tag.dataset.scope as Scope;
      tag.textContent = explore ? SCOPE_TEXT[scope].explore : SCOPE_TEXT[scope].signed;
      if (explore) tag.dataset.mode = "explore";
      else delete tag.dataset.mode;
    }
    for (const label of main.querySelectorAll<HTMLElement>(".takeaway__label")) {
      const scope = label.closest<HTMLElement>(".chapter")?.dataset.scope;
      label.textContent = explore && scope !== "fixed" ? "In short · signed-off reading" : "In short";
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
    bar.sync(filters, preset, invalid);
    if (write) {
      const url = new URL(location.href);
      url.hash =
        !explore && filters.crude === defaults.crude && filters.index === defaults.index && preset === "full"
          ? ""
          : writeHash(filters, preset);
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
    if (oldMode !== explore) syncScopes();
  }
  function prepare(allCharts = false) {
    for (const [index] of sections.entries()) if (!rendered.has(index)) render(index);
    if (allCharts) prepareCharts(main);
  }
  render(0);
  render(1);
  nav.watch(nodes);
  handleInPageLinks(root);
  // The sticky header grows when the explore band shows; the rail and the scroll offset
  // follow its real height so nothing hides underneath it.
  if (typeof ResizeObserver !== "undefined")
    new ResizeObserver(() =>
      document.documentElement.style.setProperty("--header-h", bar.node.offsetHeight + "px"),
    ).observe(bar.node);
  const renderMs = performance.now() - t0;
  const onIdle = (callback: () => void) =>
    typeof requestIdleCallback === "function"
      ? requestIdleCallback(callback, { timeout: 200 })
      : setTimeout(callback, 0);
  let pending = 2;
  function renderIdle() {
    if (!rendered.has(pending)) render(pending);
    if (++pending < sections.length) onIdle(renderIdle);
  }
  onIdle(renderIdle);
  const restore = () => {
    if (location.hash && !location.hash.startsWith("#p=")) return;
    const input = readHash(location.hash, defaults);
    apply(input.filters, input.preset, false, input.invalid);
  };
  window.addEventListener("hashchange", restore);
  window.addEventListener("beforeprint", () => {
    if (explore) {
      printState = { filters, preset };
      apply(defaults, "full", false);
      notice.hidden = false;
    }
    prepare(true);
    for (const drawer of main.querySelectorAll<HTMLDetailsElement>(".print-audit:not([open])")) {
      drawer.dataset.printOpened = "";
      drawer.open = true;
    }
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
