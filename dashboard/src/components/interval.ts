import { el } from "./dom";

export function interval(
  low: number,
  high: number,
  value: number,
  scale?: { min: number; max: number },
): HTMLElement {
  const node = el("span", "interval-glyph");
  node.setAttribute("aria-hidden", "true");
  const bound = Math.max(Math.abs(low), Math.abs(high), Math.abs(value)) * 1.2 || 1;
  const min = scale?.min ?? -bound,
    max = scale?.max ?? bound;
  const pct = (x: number) => ((x - min) / (max - min || 1)) * 100 + "%";
  node.style.setProperty("--interval-start", pct(low));
  node.style.setProperty("--interval-end", pct(high));
  node.style.setProperty("--interval-estimate", pct(value));
  node.style.setProperty("--interval-zero", pct(0));
  node.append(el("span", "interval-zero"), el("span", "interval-ci"), el("span", "interval-point"));
  return node;
}

export function historyGlyph(
  min: number,
  max: number,
  p10: number,
  p90: number,
  mean: number,
  current: number,
): HTMLElement {
  const glyph = interval(p10, p90, current, { min, max });
  glyph.classList.add("interval-range");
  glyph.style.setProperty("--interval-zero", ((mean - min) / (max - min || 1)) * 100 + "%");
  return glyph;
}
