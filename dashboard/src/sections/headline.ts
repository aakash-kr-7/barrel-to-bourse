// Section 1: headline banner (DESIGN_SPEC.md §6.1). Scaffold version: the
// sentence, action chip, confidence line and data-as-of from narrative.json and
// facts.json. P06 adds the interval glyph and the "how to read" tooltip.
import { Facts, formatCI, parseSentinels, renderSegments } from "../format/facts";
import type { Meta, Narrative } from "../types/contract";

const ACTION_TEXT: Record<Narrative["headline"]["action"], string> = {
  ACT: "Act",
  REVIEW: "Review",
  MONITOR: "Monitor",
  "NO-ACTION": "No action",
  PENDING: "Pending",
};

export function renderHeadline(root: HTMLElement, n: Narrative, facts: Facts, meta: Meta): void {
  const sec = document.createElement("section");
  sec.className = "headline";
  sec.id = "headline";
  sec.setAttribute("aria-labelledby", "headline-sentence");

  const h = document.createElement("h1");
  h.className = "headline__sentence";
  h.id = "headline-sentence";
  renderSegments(h, parseSentinels(n.headline.sentence, facts));
  sec.append(h);

  const row = document.createElement("p");
  row.className = "headline__row";
  const chip = document.createElement("span");
  chip.className = "action-chip";
  chip.dataset.action = n.headline.action;
  chip.textContent = `Action: ${ACTION_TEXT[n.headline.action]}`;
  row.append(chip);

  if (n.headline.key_fact_id) {
    const f = facts.get(n.headline.key_fact_id);
    const ci = formatCI(f);
    if (ci) {
      const s = document.createElement("span");
      s.className = "num";
      s.dataset.factId = f.id;
      s.dataset.factPart = "ci";
      s.textContent = `95% CI ${ci}`;
      row.append(s);
    }
  }
  const conf = document.createElement("span");
  renderSegments(conf, parseSentinels(n.headline.confidence_line, facts));
  row.append(conf);
  sec.append(row);

  const act = document.createElement("p");
  renderSegments(act, parseSentinels(n.headline.action_sentence, facts));
  sec.append(act);

  const asof = document.createElement("p");
  asof.className = "headline__row";
  asof.append("Data as of ");
  const d = document.createElement("span");
  d.className = "fact";
  if (meta.cutoff_fact_id) d.dataset.factId = meta.cutoff_fact_id;
  d.textContent = meta.cutoff_fact_id ? facts.display(meta.cutoff_fact_id) : meta.analytical_cutoff;
  asof.append(d, " (last date common to all four series).");
  sec.append(asof);

  root.append(sec);
}
