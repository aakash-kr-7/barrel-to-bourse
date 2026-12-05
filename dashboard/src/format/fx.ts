// D-136: the sticky legend carries the full definition on screen.
export const FX_LABEL = "USD/INR ↑ = rupee weaker";

export function fxLabel(text: string): string {
  return text.replace(/USD\/INR(?! ↑ = rupee weaker)/g, FX_LABEL);
}

export function labelHeader(header: HTMLTableCellElement): void {
  const walker = document.createTreeWalker(header, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    node.textContent = fxLabel(node.textContent ?? "");
  }
}
