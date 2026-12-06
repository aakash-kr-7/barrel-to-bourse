import {
  Facts,
  FactLookupError,
  formatCI,
  parseSentinels,
  readingDisplay,
  renderSegments,
} from "../format/facts";
import { labelHeader } from "../format/fx";
import type { Action, Estimate } from "../types/contract";

export type Child = Node | string | null;
export function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className = "",
  ...children: Child[]
): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag);
  if (className) element.className = className;
  // Tables may scroll sideways on narrow screens; a scrolling region must take keyboard
  // focus to be readable without a mouse (axe scrollable-region-focusable, P12 QA).
  if (element.classList.contains("table-scroll")) {
    element.tabIndex = 0;
    element.setAttribute("role", "region");
    element.setAttribute("aria-label", "Table, scrolls sideways on narrow screens");
  }
  element.append(...children.filter((child): child is Node | string => child !== null));
  return element;
}

export function fact(facts: Facts, id: string | null | undefined, interval = false): HTMLElement {
  if (!id) return el("span", "", "—");
  if (!facts.has(id)) throw new FactLookupError("A required number (" + id + ") is missing from facts.json.");
  const entry = facts.get(id);
  const display = interval ? formatCI(entry) : entry.display;
  if (display === null) return el("span", "", "—");
  const node = el("span", "fact", interval ? display : readingDisplay(display));
  node.dataset.factId = id;
  if (interval) {
    node.dataset.factPart = "ci";
    return el("span", "", "likely range ", node);
  }
  return node;
}

export function factPart(facts: Facts, id: string, part: string): HTMLElement {
  const node = el("span", "fact", facts.partDisplay(id, part));
  node.dataset.factId = id;
  node.dataset.factPart = part;
  return node;
}

export function estimate(facts: Facts, entry: Estimate, interval = false): HTMLElement {
  const node = el("span", "", fact(facts, entry.fact_id));
  if (interval && entry.fact_id && formatCI(facts.get(entry.fact_id)))
    node.append(" · ", fact(facts, entry.fact_id, true));
  return node;
}

export function prose(tag: "p" | "h1" | "span" | "li", value: string, facts: Facts): HTMLElement {
  const node = el(tag);
  renderSegments(node, parseSentinels(value, facts));
  return node;
}

export function table(
  caption: string,
  headers: readonly Child[],
  rows: readonly Child[][],
): HTMLTableElement {
  const element = el("table", "data-table", el("caption", "", caption));
  const head = el("tr");
  for (const label of headers) {
    const th = el("th", "", label);
    th.scope = "col";
    labelHeader(th);
    head.append(th);
  }
  element.append(el("thead", "", head));
  const body = el("tbody");
  for (const cells of rows) {
    const tr = el("tr");
    for (const [index, cell] of cells.entries()) {
      if (index === 0) {
        const th = el("th", "", cell);
        th.scope = "row";
        labelHeader(th);
        tr.append(th);
      } else tr.append(el("td", "", cell));
    }
    body.append(tr);
  }
  element.append(body);
  return element;
}

export function disclosure(title: string, ...children: Child[]): HTMLDetailsElement {
  return el("details", "", el("summary", "", title), ...children);
}

export function insufficient(message: string): HTMLElement {
  const node = el("p", "insufficient", message);
  node.dataset.insufficient = "";
  node.setAttribute("aria-live", "polite");
  return node;
}

export function chartData<T extends HTMLElement>(node: T, source: string, explore = false): T {
  node.dataset.chartData = source;
  if (explore) node.dataset.explore = "true";
  return node;
}

const actions: Record<Action, string> = {
  ACT: "▲ Act",
  REVIEW: "◆ Review",
  MONITOR: "● Monitor",
  "NO-ACTION": "○ No action",
  PENDING: "Pending H3 sign-off",
};
export function actionChip(action: Action): HTMLElement {
  const node = el("span", "action-chip", actions[action]);
  node.dataset.action = action;
  return node;
}

export function errorBox(error: unknown): HTMLElement {
  const message = error instanceof Error ? error.message : String(error);
  console.error(error);
  const node = el(
    "p",
    "error-box",
    error instanceof FactLookupError ? message : "This chart could not be rendered.",
  );
  node.setAttribute("role", "alert");
  return node;
}
