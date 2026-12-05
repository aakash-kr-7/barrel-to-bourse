import { el } from "./dom";

export const FIXED = "Signed-off result (full sample); not recomputed for the selected period.";

export function section(id: string, question: string, subtitle: string, how: string) {
  const node = el("section", "section");
  node.id = id;
  const heading = el("h2", "", question);
  heading.id = id + "-title";
  node.setAttribute("aria-labelledby", heading.id);
  const trigger = el("button", "read-button", "ⓘ How to read");
  trigger.type = "button";
  const help = el("p", "read-panel", how);
  help.id = id + "-help";
  help.hidden = true;
  trigger.setAttribute("aria-expanded", "false");
  trigger.setAttribute("aria-controls", help.id);
  const toggle = (open: boolean) => {
    help.hidden = !open;
    trigger.setAttribute("aria-expanded", String(open));
  };
  trigger.addEventListener("click", () => toggle(Boolean(help.hidden)));
  node.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !help.hidden) {
      toggle(false);
      trigger.focus();
    }
  });
  const body = el("div", "section-body");
  node.append(el("div", "section-heading", heading, trigger), el("p", "subtitle", subtitle), help, body);
  return { node, body, help };
}

export function fixedNote(explore: boolean): HTMLElement {
  const note = el("p", "source", FIXED);
  note.dataset.frozenNote = "";
  note.hidden = !explore;
  return note;
}
