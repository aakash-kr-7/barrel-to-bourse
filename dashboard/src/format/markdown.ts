import { el, table } from "../components/dom";
import type { Block } from "../types/contract";
import { Facts, parseSentinels, renderSegments } from "./facts";

export function renderMarkdown(root: HTMLElement, blocks: readonly Block[], facts: Facts): void {
  function text(value: string, node: HTMLElement): HTMLElement {
    const online = value.replace(
      /USD\/INR is INR per (?:1|⟦F:context\.fx_quote\.daily\.usdinr\.unit⟧1⟦\/F⟧) USD; a positive return means the rupee weakens\./g,
      "",
    );
    renderSegments(node, parseSentinels(online, facts));
    return node;
  }
  for (const block of blocks) {
    switch (block.type) {
      case "p": {
        const paragraph = text(block.text, el("p"));
        if (paragraph.textContent?.trim()) root.append(paragraph);
        break;
      }
      case "h":
        root.append(text(block.text, el(block.level === 2 ? "h2" : "h3")));
        break;
      case "ul":
      case "ol":
        root.append(el(block.type, "", ...block.items.map((item) => text(item, el("li")))));
        break;
      case "table":
        root.append(
          table(
            "Evidence",
            block.header.map((cell) => text(cell, el("span"))),
            block.rows.map((row) => row.map((cell) => text(cell, el("span")))),
          ),
        );
        break;
    }
  }
}
