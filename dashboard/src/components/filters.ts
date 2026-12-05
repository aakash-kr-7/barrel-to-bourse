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

const crudeSummary = { usd: "Crude in USD", inr: "Crude in INR", both: "Crude in USD and INR" };
const indexSummary = { n50: "Nifty 50", n500: "Nifty 500", both: "Both indices" };

/** The app shell (D-131): a sticky app bar that always states the view and offers the way
 *  back to the signed-off result, and the evidence filter panel placed above the chapters
 *  it changes. Control ids and the explore label are fixed by QA_SPEC.md §2-§3. */
export function shell(
  meta: Meta,
  facts: Facts,
  defaults: Filters,
  initial: Filters,
  update: (f: Filters, preset?: PresetId) => void,
  reset: () => void,
  toggleFilters: () => void,
  toggleTheme: () => void,
) {
  let state = initial;
  const badge = el("span", "mode-badge");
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
  const explore = el("div", "explore-bar", el("span", "", EXPLORE_LABEL), range, resetExplore);
  explore.setAttribute("role", "status");
  explore.dataset.mode = "explore";
  const summary = el("span", "appbar__view");
  const jump = el("button", "button-quiet appbar__jump", "Filters");
  jump.type = "button";
  const theme = el("button", "button-quiet theme-toggle", "Dark");
  theme.type = "button";
  theme.setAttribute("aria-label", "Dark mode");
  theme.addEventListener("click", toggleTheme);

  const lens = el("div", "lens");
  lens.id = "filters";
  lens.hidden = true;
  lens.setAttribute("role", "region");
  lens.setAttribute("aria-labelledby", "filters-title");
  const lensTitle = el("h2", "lens__title", "Evidence filters");
  lensTitle.id = "filters-title";
  const lensState = el("p", "lens__state");
  lens.append(
    el(
      "div",
      "lens__head",
      el(
        "div",
        "",
        lensTitle,
        el(
          "p",
          "lens__hint",
          "Use these filters to explore the charts. The finding and decision tests stay signed-off.",
        ),
      ),
      lensState,
    ),
    el(
      "div",
      "filters",
      el("div", "filter-group filter-group--period", preset.label, start.node, end.node),
      el("div", "filter-group", freq.node),
      el("div", "filter-group", crude.node, index.node),
      el("div", "filter-group filter-group--reset", resetButton),
    ),
  );
  jump.setAttribute("aria-controls", lens.id);
  jump.setAttribute("aria-expanded", "false");
  jump.addEventListener("click", toggleFilters);
  bar.append(
    el(
      "div",
      "appbar__inner",
      el("div", "appbar__brand", title, date),
      el("div", "appbar__state", badge, summary, jump, theme),
    ),
    explore,
    notice,
  );
  return {
    node: bar,
    lens,
    showFilters(open: boolean) {
      lens.hidden = !open;
      jump.setAttribute("aria-expanded", String(open));
    },
    focusFilters() {
      preset.input.focus({ preventScroll: true });
    },
    syncTheme(dark: boolean) {
      theme.setAttribute("aria-pressed", String(dark));
    },
    sync(filters: Filters, period: PresetId, invalid = false) {
      state = filters;
      const active = isExplore(state, defaults);
      badge.dataset.mode = active ? "explore" : "signed-off";
      badge.textContent = active ? "Exploring" : "Signed-off view";
      const periodText =
        period === "custom" || !names[period] ? state.start + " to " + state.end : names[period];
      const parts = [
        periodText,
        frequencyLabels[state.freq],
        crudeSummary[state.crude],
        indexSummary[state.index],
      ];
      summary.textContent = parts.join(" · ");
      range.textContent = state.start + " to " + state.end + " · " + frequencyLabels[state.freq];
      lensState.textContent = active
        ? "Exploring: " + state.start + " to " + state.end + ", " + frequencyLabels[state.freq].toLowerCase()
        : "Showing the signed-off view";
      lensState.dataset.mode = active ? "explore" : "signed-off";
      lens.dataset.mode = active ? "explore" : "signed-off";
      explore.hidden = !active;
      notice.hidden = !invalid;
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
