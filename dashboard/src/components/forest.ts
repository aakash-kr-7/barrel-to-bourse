// A compact dot-and-interval chart drawn in HTML (D-131), used where every value is a
// registered fact that should stay readable text: the summary's "why" chart. Each row
// is a labelled track on one shared scale with a zero line; the value and its interval
// are printed beside the track, so nothing is encoded by position or colour alone.
import { el, type Child } from "./dom";
import { checkSource } from "./evidence";

export interface ForestRow {
  label: string;
  group: string;
  value: number;
  lo: number;
  hi: number;
  colour: string;
  dashed?: boolean;
  emphasis?: boolean;
  reading: Child[];
}

function ticks(min: number, max: number): number[] {
  const span = max - min;
  const step = span > 2 ? 1 : span > 1 ? 0.5 : span > 0.4 ? 0.25 : 0.1;
  const out: number[] = [];
  for (let t = Math.ceil(min / step) * step; t <= max + 1e-9; t += step) out.push(Math.round(t * 100) / 100);
  return out;
}

export function forest(rows: ForestRow[], axisLabel: string, source: string): HTMLElement {
  const low = Math.min(0, ...rows.map((row) => row.lo));
  const high = Math.max(0, ...rows.map((row) => row.hi));
  const pad = (high - low) * 0.08 || 0.1;
  const min = low - pad,
    max = high + pad;
  const pct = (x: number) => ((x - min) / (max - min)) * 100 + "%";
  const figure = el("div", "forest");
  figure.setAttribute("role", "group");
  let group = "";
  for (const row of rows) {
    if (row.group !== group) {
      group = row.group;
      figure.append(el("p", "forest__group", group));
    }
    const track = el("span", "forest__track");
    track.setAttribute("aria-hidden", "true");
    track.style.setProperty("--lo", pct(row.lo));
    track.style.setProperty("--hi", pct(row.hi));
    track.style.setProperty("--at", pct(row.value));
    track.style.setProperty("--zero", pct(0));
    track.style.setProperty("--series", row.colour);
    track.append(
      el("i", "forest__zero"),
      el("i", "forest__ci" + (row.dashed ? " forest__ci--dashed" : "")),
      el("i", "forest__dot"),
    );
    const line = el(
      "div",
      "forest__row" + (row.emphasis ? " forest__row--emphasis" : ""),
      el("span", "forest__label", row.label, row.emphasis ? el("span", "forest__flag", "headline") : null),
      track,
      el("span", "forest__reading", ...row.reading),
    );
    figure.append(line);
  }
  const axis = el("div", "forest__axis");
  axis.setAttribute("aria-hidden", "true");
  const scale = el("span", "forest__scale");
  for (const t of ticks(min, max)) {
    const tick = el(
      "span",
      t === 0 ? "forest__tick forest__tick--zero" : "forest__tick",
      // One decimal is enough for an axis whose steps are a half or more.
      t === 0 ? "0" : (t > 0 ? "+" : "−") + Math.abs(t).toFixed(Number.isInteger(t * 2) ? 1 : 2),
    );
    tick.style.left = pct(t);
    scale.append(tick);
  }
  axis.append(el("span"), scale, el("span"));
  figure.append(axis, el("p", "forest__axis-label", axisLabel));
  figure.append(
    checkSource({
      key: "sensitivity",
      path: source,
      title: "Same-date equity sensitivities",
      factIds: [
        ...new Set(
          Array.from(figure.querySelectorAll<HTMLElement>("[data-fact-id]"), (node) => node.dataset.factId!),
        ),
      ],
    }),
  );
  figure.dataset.chartData = source;
  return figure;
}
