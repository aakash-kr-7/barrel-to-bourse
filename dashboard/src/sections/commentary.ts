import { el } from "../components/dom";
import { section } from "../components/section";
import { renderMarkdown } from "../format/markdown";
import type { Context } from "./context";

export function renderCommentary({ data, facts }: Context): HTMLElement {
  const view = section(
    "commentary",
    "Monitoring playbook",
    "What to watch and how the committee can respond.",
    "The playbook pairs each signal state with evidence and an action. The analysis pages show the checks relevant to each assignment question.",
  );
  const n = data["narrative.json"];
  if (n.playbook.header.length) {
    const p = el("div", "table-scroll detail-exhibit");
    renderMarkdown(p, [{ type: "table", ...n.playbook }], facts);
    view.body.append(p);
  }
  // Bring the committee's responses into view before the full research commentary.
  renderMarkdown(view.body, n.commentary.slice(n.commentary[0]?.type === "h" ? 1 : 0), facts);
  view.body.append(
    el(
      "p",
      "source",
      "Drafted with AI assistance from fact placeholders only. An automated gate checked every number against facts.json; each change from the checked draft is listed in docs/ai/commentary_edit_diff.md.",
    ),
  );
  return view.node;
}
