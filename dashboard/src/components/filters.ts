import { el, fact } from "./dom";
import type { Facts } from "../format/facts";
import type { Meta } from "../types/contract";
import { PRESETS, resolvePreset } from "../state/presets";
import { EXPLORE_LABEL, isExplore, type Filters } from "../state/mode";
import type { PresetId } from "../state/hash";
import { FY_NEEDS_FULL_RANGE } from "../state/selection";

export const frequencyLabels = {
  daily: "Daily",
  weekly: "Weekly",
  monthly: "Monthly",
  annual_fy: "FY",
  annual_cy: "Calendar year",
};
const frequencies = ["daily", "weekly", "monthly", "annual_fy"] as const;
export const crudeLabels = { usd: "USD", inr: "INR", both: "Both" };
export const indexLabels = { n50: "Nifty 50", n500: "Nifty 500", both: "Both" };

export function choose<T extends string>(
  id: string,
  label: string,
  options: readonly T[],
  names: Record<T, string>,
  selected: T,
  onChange: (value: T) => void,
) {
  const input = el("select");
  input.id = id;
  for (const value of options) {
    const option = el("option", "", names[value]);
    option.value = value;
    input.append(option);
  }
  input.value = selected;
  input.addEventListener("change", () => onChange(input.value as T));
  return { input, label: el("label", "control", label, input) };
}

export function segments<T extends string>(
  id: string,
  label: string,
  options: readonly T[],
  names: Record<T, string>,
  onChange: (value: T) => void,
) {
  const group = el("div", "segments");
  group.id = id;
  group.setAttribute("role", "radiogroup");
  group.setAttribute("aria-label", label);
  const radios = options.map((value) => {
    const button = el("button", "", names[value]);
    button.type = "button";
    button.setAttribute("role", "radio");
    button.dataset.value = value;
    button.addEventListener("click", () => onChange(value));
    group.append(button);
    return button;
  });
  group.addEventListener("keydown", (event) => {
    const directions: Record<string, number> = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };
    const step = directions[event.key];
    if (!step) return;
    const active = radios.filter((button) => !button.disabled);
    const index = active.indexOf(event.target as HTMLButtonElement);
    if (index < 0) return;
    event.preventDefault();
    const next = active[(index + step + active.length) % active.length]!;
    next.click();
    next.focus();
  });
  return {
    node: el("div", "control segments-control", el("span", "", label), group),
    update(value: T, unavailable?: T) {
      const selectedIsEnabled = value !== unavailable;
      const fallback = radios.findIndex((button) => button.dataset.value !== unavailable);
      for (const [index, button] of radios.entries()) {
        const selected = button.dataset.value === value;
        button.setAttribute("aria-checked", String(selected));
        button.disabled = button.dataset.value === unavailable;
        button.tabIndex = (selectedIsEnabled ? selected : index === fallback) ? 0 : -1;
        if (button.disabled) button.title = FY_NEEDS_FULL_RANGE;
      }
    },
  };
}

/** The app shell (D-131): a sticky app bar that always states the view and offers the way
 *  back to the signed-off result, and the evidence filter panel placed above the chapters
 *  it changes. Control ids and the explore label are fixed by QA_SPEC.md §2-§3. */
export interface SectionStatus {
  id: string;
  inputs: "fixed" | "filters" | "range" | "index";
}

const PERIOD_TARGETS = [
  { id: "heatmap", label: "Q1", title: "Correlation by frequency", rangeOnly: false },
  { id: "rolling", label: "Q2", title: "Change over time and anomalies", rangeOnly: false },
  { id: "leadlag", label: "Q3", title: "Lead-lag", rangeOnly: false },
  { id: "spread", label: "Q4", title: "Nifty 500 vs Nifty 50", rangeOnly: true },
  { id: "rupees", label: "Q5", title: "Crude in rupees vs dollars", rangeOnly: false },
  { id: "metrics", label: "Market snapshot", title: "Market snapshot", rangeOnly: false },
] as const;

export function shell(
  meta: Meta,
  facts: Facts,
  defaults: Filters,
  initial: Filters,
  update: (f: Filters, preset?: PresetId) => void,
  reset: () => void,
  toggleTheme: () => void,
) {
  let state = initial;
  const bar = el("header", "topbar appbar");
  const title = el("p", "appbar__title", meta.title);
  const date = el("span", "appbar__asof", "Data as of ", fact(facts, meta.cutoff_fact_id));
  const allPresets = [...PRESETS.map((p) => p.id), "custom" as const];
  const names = Object.fromEntries([...PRESETS.map((p) => [p.id, p.label]), ["custom", "Custom"]]) as Record<
    PresetId,
    string
  >;
  const preset = choose("preset", "Period", allPresets, names, "full", (id) => {
    const selection = PRESETS.find((entry) => entry.id === id);
    if (selection) update({ ...state, ...resolvePreset(selection, defaults.end) }, id);
    else update(state, id);
  });
  const dates = (key: "start" | "end", label: string) => {
    const input = el("input");
    input.type = "date";
    input.id = key;
    input.min = defaults.start;
    input.max = defaults.end;
    input.required = true;
    input.addEventListener("change", () => {
      if (!input.validity.valid || !input.value) return;
      const start = key === "start" ? input.value : state.start;
      const end = key === "end" ? input.value : state.end;
      if (start > end) {
        input.value = state[key];
        return;
      }
      update({ ...state, start, end }, "custom");
    });
    return { input, node: el("label", "control", label, input) };
  };
  const start = dates("start", "From"),
    end = dates("end", "To");
  const freq = segments("frequency", "Return frequency", frequencies, frequencyLabels, (value) =>
    update({ ...state, freq: value }),
  );
  const crude = segments("crude", "Crude priced in", ["usd", "inr", "both"], crudeLabels, (value) =>
    update({ ...state, crude: value }),
  );
  const index = segments("index", "Index", ["n50", "n500", "both"], indexLabels, (value) =>
    update({ ...state, index: value }),
  );
  const resetButton = el("button", "button-quiet", "Reset filters");
  resetButton.id = "reset";
  resetButton.type = "button";
  resetButton.addEventListener("click", reset);
  const resetExplore = el("button", "button-solid", "Reset to signed-off");
  resetExplore.type = "button";
  resetExplore.addEventListener("click", reset);
  const notice = el("div", "invalid-hash", "The shared filter view is invalid. Showing the default view.");
  notice.setAttribute("role", "status");
  notice.hidden = true;
  const range = el("span", "explore-bar__range");
  const affected = el("div", "explore-bar__affected");
  const infoLens = el("button", "info-pill", "i");
  const infoExplore = el("button", "info-pill info-pill--explore", "i");
  const closeInfo = el("button", "button-quiet mode-info__close", "Close");
  for (const btn of [infoLens, infoExplore]) {
    btn.type = "button";
    btn.setAttribute("aria-label", "What is signed-off mode?");
    btn.setAttribute("aria-expanded", "false");
    btn.setAttribute("aria-controls", "mode-info-panel");
  }
  closeInfo.type = "button";
  const modeInfo = el(
    "div",
    "mode-info",
    el("div", "mode-info__head", el("strong", "", "Signed-off mode vs. Explore mode"), closeInfo),
    el(
      "p",
      "",
      el("strong", "", "Signed-off mode (default): "),
      "Shows the official, frozen committee results across the full study window. The headline recommendation, commentary, and decision tests come from locked data so every number is reproducible.",
    ),
    el(
      "p",
      "",
      el("strong", "", "Explore mode: "),
      "Starts when you change Period, From/To dates, or Return frequency. Charts and tables in Q1–Q5 and Market snapshot recompute for your selection, while the headline, decision tests, and audit views stay fixed on the signed-off study. Click Reset to signed-off anytime to return.",
    ),
  );
  modeInfo.id = "mode-info-panel";
  modeInfo.setAttribute("role", "region");
  modeInfo.setAttribute("aria-label", "About signed-off mode and explore mode");
  modeInfo.hidden = true;
  let infoOpen = false;
  let lastTrigger: HTMLButtonElement | undefined;
  const setInfoOpen = (open: boolean, trigger?: HTMLButtonElement) => {
    infoOpen = open;
    modeInfo.hidden = !open;
    infoLens.setAttribute("aria-expanded", String(open));
    infoExplore.setAttribute("aria-expanded", String(open));
    if (open) lastTrigger = trigger;
    else if (trigger === closeInfo && lastTrigger) lastTrigger.focus();
  };
  infoLens.addEventListener("click", () => setInfoOpen(!infoOpen, infoLens));
  infoExplore.addEventListener("click", () => setInfoOpen(!infoOpen, infoExplore));
  closeInfo.addEventListener("click", () => setInfoOpen(false, closeInfo));
  modeInfo.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.stopPropagation();
      setInfoOpen(false, closeInfo);
    }
  });
  const modeBadge = el("span", "mode-badge", "Signed-off mode");
  modeBadge.dataset.mode = "signed-off";
  const exploreActions = el("div", "explore-bar__actions", infoExplore, resetExplore);
  const explore = el("div", "explore-bar", el("span", "", EXPLORE_LABEL), range, affected, exploreActions);
  explore.setAttribute("role", "status");
  explore.dataset.mode = "explore";
  const theme = el("button", "button-quiet theme-toggle", "Dark");
  theme.type = "button";
  theme.setAttribute("aria-label", "Dark mode");
  theme.addEventListener("click", toggleTheme);

  const lens = el("div", "lens");
  lens.id = "filters";
  lens.setAttribute("role", "region");
  lens.setAttribute("aria-labelledby", "filters-title");
  const lensTitle = el("h2", "lens__title", "Evidence filters");
  lensTitle.id = "filters-title";
  lens.append(
    lensTitle,
    el(
      "div",
      "lens__key",
      el("span", "lens__mode", modeBadge, infoLens),
      el("span", "", "▣ Fixed result"),
      el("span", "", "↔ Follows filters"),
    ),
    modeInfo,
    el(
      "div",
      "filters",
      el("div", "filter-group filter-group--period", preset.label, start.node, end.node),
      el("div", "filter-group", freq.node),
      el("div", "filter-group", crude.node, index.node),
      el("div", "filter-group filter-group--reset", resetButton),
    ),
  );
  bar.append(
    el("div", "appbar__inner", el("div", "appbar__brand", title, date), el("div", "appbar__state", theme)),
  );
  const evidenceBar = el("div", "topbar appbar evidence-bar", explore, notice, lens);
  let lastSection: SectionStatus = { id: "headline", inputs: "fixed" };
  function syncSectionNote(section: SectionStatus) {
    lastSection = section;
    const active = isExplore(state, defaults);
    if (!active) {
      affected.replaceChildren();
      return;
    }
    const customRange = state.start !== defaults.start || state.end !== defaults.end;
    const currentUpdated = section.inputs === "filters" || (section.inputs === "range" && customRange);
    const statusText =
      section.id === "dashboard"
        ? "The overview matrix and detailed evidence follow these filters."
        : section.inputs === "fixed"
          ? "This page stays fixed on the signed-off study."
          : section.inputs === "index"
            ? "This page follows Index only."
            : section.inputs === "range" && !customRange
              ? "Q4 responds to date range, not frequency."
              : "This page updated below.";
    const jumps = PERIOD_TARGETS.filter((item) => !item.rangeOnly || customRange).map((item) => {
      const link = el("a", "explore-bar__jump", item.label);
      link.href = "#" + item.id;
      link.title = item.title;
      if (section.id === item.id) link.setAttribute("aria-current", "page");
      return link;
    });
    affected.replaceChildren(
      el("span", "explore-bar__status", statusText + " "),
      el("span", "explore-bar__prompt", currentUpdated ? "Also updated: " : "Updated for your review: "),
      ...jumps,
    );
  }
  return {
    node: bar,
    evidenceBar,
    syncTheme(dark: boolean) {
      theme.setAttribute("aria-pressed", String(dark));
    },
    syncSection(section: SectionStatus) {
      syncSectionNote(section);
    },
    sync(filters: Filters, period: PresetId, invalid = false, section: SectionStatus = lastSection) {
      state = filters;
      const active = isExplore(state, defaults);
      range.textContent = state.start + " to " + state.end + " · " + frequencyLabels[state.freq];
      lens.dataset.mode = active ? "explore" : "signed-off";
      modeBadge.dataset.mode = active ? "explore" : "signed-off";
      modeBadge.textContent = active ? "Explore mode" : "Signed-off mode";
      explore.hidden = !active;
      notice.hidden = !invalid;
      syncSectionNote(section);
      preset.input.value = period;
      const anchor = PRESETS.find((entry) => entry.id === period)?.anchor;
      preset.input.title = anchor
        ? "Anchored on " + anchor.date + ": " + anchor.what + " (" + anchor.ref + ")"
        : "";
      start.input.value = state.start;
      end.input.value = state.end;
      const customRange = state.start !== defaults.start || state.end !== defaults.end;
      freq.update(state.freq, customRange && state.freq !== "annual_fy" ? "annual_fy" : undefined);
      crude.update(state.crude);
      index.update(state.index);
      resetButton.disabled =
        !active && state.crude === defaults.crude && state.index === defaults.index && period === "full";
    },
  };
}
