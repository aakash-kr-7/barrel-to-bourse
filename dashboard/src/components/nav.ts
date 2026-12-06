import { el } from "./dom";

// The one navigation rail of the Detailed analysis route. Groups follow the assignment's
// expected output (headline and key metrics, the five questions, decision, data notes);
// the compact picker reaches the same destinations on narrow screens (D-132, D-142).
export const RAIL: readonly { group: string; items: readonly (readonly [string, string])[] }[] = [
  {
    group: "Start",
    items: [
      ["analysis", "Output map"],
      ["filters", "Filters (drill-down)"],
    ],
  },
  {
    group: "Key metrics",
    items: [
      ["metrics", "Latest, YTD, 60-session and betas"],
      ["headline", "Full-study betas"],
    ],
  },
  {
    group: "Five study answers",
    items: [
      ["heatmap", "Q1 · Correlation heatmap"],
      ["rolling", "Q2 · Rolling and events"],
      ["leadlag", "Q3 · Lead–lag"],
      ["spread", "Q4 · Nifty 500 vs Nifty 50"],
      ["rupees", "Q5 · Brent in rupees vs dollars"],
    ],
  },
  {
    group: "Decision",
    items: [
      ["regimes", "When it breaks (regimes)"],
      ["decisions", "Decision tests (2024–26)"],
      ["commentary", "Commentary and playbook"],
    ],
  },
  {
    group: "Data notes",
    items: [
      ["compile", "Compile and clean"],
      ["ai", "AI use and checks"],
      ["audit", "Sources, dictionary and limits"],
    ],
  },
];

export function chapterNav(open: (id: string) => void) {
  const node = el("nav", "rail");
  node.setAttribute("aria-label", "Detailed analysis sections");
  const list = el("ul", "rail__list");
  const picker = el("select");
  picker.addEventListener("change", () => open(picker.value));
  const links = new Map<string, HTMLAnchorElement>();
  for (const { group, items } of RAIL) {
    const options = el("optgroup");
    options.label = group;
    const groupList = el("ul", "rail__list");
    for (const [id, label] of items) {
      const option = el("option", "", label);
      option.value = id;
      options.append(option);
      const link = el("a", "rail__link", label);
      link.href = "#" + id;
      link.dataset.target = id;
      links.set(id, link);
      groupList.append(el("li", "rail__item", link));
    }
    picker.append(options);
    list.append(el("li", "rail__section", el("p", "rail__group", group), groupList));
  }

  node.append(list, el("label", "rail__picker", el("span", "", "Section"), picker));
  return {
    node,
    mark(id: string, href: (id: string) => string, updated: ReadonlySet<string> = new Set()) {
      const selected = id === "dictionary" ? "audit" : links.has(id) ? id : "analysis";
      picker.value = selected;
      if (updated.size) node.dataset.explore = "true";
      else delete node.dataset.explore;
      for (const [key, link] of links) {
        link.href = href(key);
        if (updated.has(key)) link.dataset.updated = "true";
        else delete link.dataset.updated;
        if (key === selected) link.setAttribute("aria-current", "location");
        else link.removeAttribute("aria-current");
      }
    },
  };
}
