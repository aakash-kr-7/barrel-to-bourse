// Chapter navigation (D-131): a sticky rail on wide screens and a scrolling strip on
// narrow ones. The same <nav> serves both; CSS decides the shape. The active chapter
// is tracked as the reader scrolls and marked with aria-current.
import { CHAPTERS } from "./chapters";
import { el } from "./dom";

const prefersMotion = () =>
  typeof matchMedia === "function" && !matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Jump to an element in the page: smooth for short hops, instant for long ones (a long
 *  smooth scroll is slow and disorienting), then move focus there and flash it briefly.
 *  The URL hash is left alone because it carries the filter state. */
export function jumpTo(target: HTMLElement): void {
  const distance = Math.abs(target.getBoundingClientRect().top);
  const smooth = prefersMotion() && distance < 2.5 * innerHeight;
  target.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "start" });
  const focusable = target.matches("section") ? target.querySelector<HTMLElement>("h2, h1") : target;
  if (focusable) {
    if (!focusable.hasAttribute("tabindex")) focusable.tabIndex = -1;
    focusable.focus({ preventScroll: true });
  }
  if (prefersMotion()) {
    target.classList.remove("is-target");
    void target.offsetWidth;
    target.classList.add("is-target");
  }
}

/** In-page links (#id, never the #p= filter hash) all go through jumpTo. */
export function handleInPageLinks(root: HTMLElement): void {
  root.addEventListener("click", (event) => {
    const link = (event.target as HTMLElement | null)?.closest<HTMLAnchorElement>("a[href^='#']");
    const id = link?.getAttribute("href")?.slice(1);
    if (!link || !id || id.startsWith("p=") || link.classList.contains("rail__link")) return;
    const target = document.getElementById(id);
    if (!target) return;
    event.preventDefault();
    jumpTo(target);
  });
}

export function chapterNav(): { node: HTMLElement; watch: (slots: HTMLElement[]) => void } {
  const node = el("nav", "rail");
  node.setAttribute("aria-label", "Chapters");
  const list = el("ol", "rail__list");
  const links = new Map<string, HTMLAnchorElement>();
  let group = "";
  for (const entry of CHAPTERS) {
    if (entry.group !== group) {
      group = entry.group;
      list.append(el("li", "rail__group", el("span", "", group)));
    }
    const link = el("a", "rail__link", entry.nav);
    link.href = "#" + entry.id;
    link.dataset.target = entry.id;
    link.addEventListener("click", (event) => {
      const target = document.getElementById(entry.id);
      if (!target) return;
      event.preventDefault();
      jumpTo(target);
      mark(entry.id);
    });
    links.set(entry.id, link);
    list.append(el("li", "rail__item", link));
  }
  node.append(list);

  function mark(id: string) {
    for (const [key, link] of links) {
      if (key === id) link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    }
    const active = links.get(id);
    // Keep the active chip visible in the narrow, sideways-scrolling strip.
    if (active && list.scrollWidth > list.clientWidth + 1) {
      const left = active.offsetLeft - list.clientWidth / 2 + active.clientWidth / 2;
      list.scrollTo({ left, behavior: prefersMotion() ? "smooth" : "auto" });
    }
  }

  function watch(slots: HTMLElement[]) {
    if (typeof IntersectionObserver === "undefined") return;
    const visible = new Map<string, number>();
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries)
          visible.set(entry.target.id, entry.isIntersecting ? entry.intersectionRatio : 0);
        // The chapter nearest the top of the reading area wins.
        let best: string | null = null;
        let top = Infinity;
        for (const id of links.keys()) {
          if (!visible.get(id)) continue;
          const box = document.getElementById(id)?.getBoundingClientRect();
          if (box && Math.abs(box.top) < top) {
            top = Math.abs(box.top);
            best = id;
          }
        }
        if (best) mark(best);
      },
      { rootMargin: "-20% 0px -55% 0px", threshold: [0, 0.01] },
    );
    const observeAll = () => {
      for (const slot of slots) {
        const section = slot.querySelector<HTMLElement>(":scope > section");
        if (section && links.has(section.id) && !section.dataset.watched) {
          section.dataset.watched = "";
          observer.observe(section);
        }
      }
    };
    observeAll();
    // Sections render on idle and re-render on filter changes: observe each new node.
    const mutations = new MutationObserver(observeAll);
    for (const slot of slots) mutations.observe(slot, { childList: true });
    mark(CHAPTERS[0]!.id);
  }

  return { node, watch };
}
