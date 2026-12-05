import { CHAPTERS } from "./chapters";
import { el } from "./dom";

// A desktop rail and a compact section picker reach the same views (D-132).
export function chapterNav(open: (id: string) => void) {
  const node = el("nav", "rail");
  node.setAttribute("aria-label", "Dashboard sections");
  const list = el("ul", "rail__list");
  const picker = el("select");
  picker.addEventListener("change", () => open(picker.value));
  const links = new Map<string, HTMLAnchorElement>();
  for (const entry of CHAPTERS) {
    if (entry.supporting) continue;
    const option = el("option", "", entry.nav);
    option.value = entry.id;
    picker.append(option);
    const link = el("a", "rail__link", entry.nav);
    link.href = "#" + entry.id;
    link.dataset.target = entry.id;
    links.set(entry.id, link);
    list.append(el("li", "rail__item", link));
  }

  node.append(list, el("label", "rail__picker", el("span", "", "Section"), picker));
  return {
    node,
    mark(id: string, href: (id: string) => string, updated: ReadonlySet<string> = new Set()) {
      const selected = id === "metrics" ? "headline" : id === "dictionary" ? "audit" : id;
      picker.value = selected;
      if (updated.size) node.dataset.explore = "true";
      else delete node.dataset.explore;
      for (const [key, link] of links) {
        link.href = href(key);
        if (updated.has(key)) link.dataset.updated = "true";
        else delete link.dataset.updated;
        if (key === selected) link.setAttribute("aria-current", "page");
        else link.removeAttribute("aria-current");
      }
    },
  };
}
