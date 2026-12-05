// Fact display rules: the TypeScript twin of crn.facts.FORMATTERS [D-022].
// The signed-off view shows Fact.display verbatim; these formatters exist for
// the parts of a fact that have no display string (its CI bounds) and to prove,
// in tests, that TS and Python format every kind identically.
import type { Fact, FactKind, FactsFile } from "../types/contract";

/** Number.toFixed with Python's round-half-even on exact binary ties. */
export function toFixedPy(x: number, digits: number): string {
  const scaled = x * 10 ** digits;
  const frac = Math.abs(scaled) % 1;
  if (frac === 0.5) {
    const lower = Math.trunc(scaled);
    const even = lower % 2 === 0 ? lower : lower + Math.sign(scaled);
    const s = (Math.abs(even) / 10 ** digits).toFixed(digits);
    return (scaled < 0 ? "-" : "") + s;
  }
  return x.toFixed(digits);
}

function signed(x: number, digits: number): string {
  const s = toFixedPy(x, digits);
  return s.startsWith("-") ? s : `+${s}`;
}

function grouped(s: string): string {
  const neg = s.startsWith("-");
  const body = neg ? s.slice(1) : s;
  const [int, dec] = body.split(".");
  const withSep = int!.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return (neg ? "-" : "") + withSep + (dec !== undefined ? `.${dec}` : "");
}

export function formatValue(kind: FactKind, v: number | string): string {
  if (kind === "date") return String(v);
  const x = Number(v);
  switch (kind) {
    case "correlation":
    case "beta":
      return signed(x, 2);
    case "pvalue":
      return x < 0.001 ? "<0.001" : toFixedPy(x, 3);
    case "probability":
      return `${toFixedPy(x * 100, 1)}%`;
    case "pp_difference":
      return `${signed(x, 1)} pp`;
    case "ratio":
    case "statistic":
      return toFixedPy(x, 2);
    case "level":
      return grouped(toFixedPy(x, 2));
    case "pct_change":
      return `${signed(x, 1)}%`;
    case "count":
      return grouped(String(Math.trunc(x)));
    case "r2":
      return toFixedPy(x, 3);
    case "aic":
      return grouped(toFixedPy(x, 1));
  }
}

/** "[lo, hi]" text for a fact's interval in the fact's own format, or null. */
export function readingDisplay(value: string): string {
  return /^-0\.0+%?$/.test(value) ? value.slice(1) : value;
}

export function roundedBeta(value: number): string {
  const magnitude = Math.floor(Math.abs(value) * 10 + 0.5);
  return (magnitude && value < 0 ? "-" : "") + (magnitude / 10).toFixed(1);
}

export function formatCI(f: Fact): string | null {
  if (f.ci_low === null || f.ci_high === null) return null;
  return `${formatValue(f.kind, f.ci_low)} to ${formatValue(f.kind, f.ci_high)}`;
}

export class FactLookupError extends Error {}

export class Facts {
  constructor(private readonly file: FactsFile) {}

  has(id: string): boolean {
    return Object.prototype.hasOwnProperty.call(this.file.facts, id);
  }

  get(id: string): Fact {
    const f = this.file.facts[id];
    if (!f) throw new FactLookupError(`fact ${id} is not in facts.json`);
    return f;
  }

  display(id: string): string {
    return this.get(id).display;
  }

  /** Display of one fact part, "ci_low", "ci_high" or "n": the twin of
   *  crn.templating.part_display [D-114]. */
  partDisplay(id: string, part: string): string {
    const f = this.get(id);
    if (part === "round1" && f.kind === "beta" && typeof f.value === "number") return roundedBeta(f.value);
    if (part === "n") {
      if (f.n === null || f.n === undefined) throw new FactLookupError(`fact ${id} has no n`);
      return formatValue("count", f.n);
    }
    if (part !== "ci_low" && part !== "ci_high")
      throw new FactLookupError(`fact ${id}: unknown part ${part}`);
    const bound = part === "ci_low" ? f.ci_low : f.ci_high;
    if (bound === null || bound === undefined)
      throw new FactLookupError(`fact ${id} has no confidence interval`);
    return formatValue(f.kind, bound);
  }
}

// ---- fact sentinels in narrative text --------------------------------------------

const SENTINEL_RE = /⟦F:([^⟧]*)⟧(.*?)⟦\/F⟧/gs;

export type Segment = { text: string } | { factId: string; part?: string; text: string };

/** Split narrative text into plain text and fact segments; checks each display. */
export function parseSentinels(text: string, facts: Facts): Segment[] {
  const out: Segment[] = [];
  let last = 0;
  for (const m of text.matchAll(SENTINEL_RE)) {
    const [whole, ref, shown] = m as unknown as [string, string, string];
    if (m.index! > last) out.push({ text: text.slice(last, m.index) });
    // "id#part" marks an interval bound or n of the fact [D-114]
    const [id, part] = ref.split("#") as [string, string | undefined];
    const display = part === undefined ? facts.display(id) : facts.partDisplay(id, part);
    if (display !== shown)
      throw new FactLookupError(`sentinel ${ref} shows "${shown}" but facts.json says "${display}"`);
    out.push(part === undefined ? { factId: id, text: display } : { factId: id, part, text: display });
    last = m.index! + whole.length;
  }
  if (last < text.length) out.push({ text: text.slice(last) });
  return out;
}

/** Render segments into a parent element: facts become <span data-fact-id>. */
export function renderSegments(parent: HTMLElement, segs: Segment[]): void {
  for (const s of segs) {
    if ("factId" in s) {
      const span = document.createElement("span");
      span.className = "fact";
      span.dataset.factId = s.factId;
      if (s.part !== undefined) span.dataset.factPart = s.part;
      span.textContent = readingDisplay(s.text);
      parent.append(span);
    } else {
      parent.append(document.createTextNode(s.text));
    }
  }
}
