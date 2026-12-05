import { chartData, disclosure, el, estimate, fact, table } from "../components/dom";
import { fixedNote, section } from "../components/section";
import { chartValue } from "../format/chart";
import { renderMarkdown } from "../format/markdown";
import { FX_LABEL, pairLabel } from "../state/selection";
import { source, type Context } from "./context";

function robustnessLabel(label: string): string {
  return label.replace(/\blag_m(\d+)\b/g, "lag −$1").replace(/\blag_p(\d+)\b/g, "lag +$1");
}

export function provenance(context: Context): HTMLElement {
  const meta = context.data["meta.json"];
  const build = el("span", "num", meta.build_time_ist);
  const commit = el("span", "num", meta.git_commit ?? "Unavailable");
  const checksum = el("span", "num", meta.facts_sha256);
  build.dataset.provenance = "build_time_ist";
  commit.dataset.provenance = "git_commit";
  checksum.dataset.provenance = "facts_sha256";
  return el(
    "span",
    "provenance",
    "Facts checksum ",
    checksum,
    " · Build time (IST) ",
    build,
    " · Commit ",
    commit,
  );
}

export function renderAudit(context: Context): HTMLElement {
  const { data, facts, explore } = context;
  const view = section(
    "audit",
    "Sources and methods",
    "Where the data came from, which dates it covers, and what the study can tell us.",
    "Open the audit tables to trace a value back to its source and method.",
  );
  const meta = data["meta.json"],
    n = data["narrative.json"],
    audit = data["results/data_audit.json"];
  const root = view.body,
    path = "results/data_audit.json";
  root.append(
    fixedNote(explore) ?? el("span"),
    el(
      "div",
      "table-scroll",
      table(
        "Sources, timestamps and licence notes",
        ["Series", "Publisher", "Source ID", "Time", "Unit", "Licence", "Reference"],
        meta.sources.map((row) => [
          row.series === "usdinr" ? FX_LABEL : row.label,
          chartData(el("span", "", row.publisher), "meta.json#sources"),
          chartData(el("span", "", row.source_id + " · " + row.url), "meta.json#sources"),
          chartData(el("span", "", row.timestamp_note), "meta.json#sources"),
          row.unit,
          row.licence_note,
          row.r_ids.join(", "),
        ]),
      ),
    ),
    el("h3", "", "Native latest dates vs the analytical cutoff"),
    el("p", "", "Analytical cutoff ", fact(facts, meta.cutoff_fact_id)),
    el(
      "div",
      "table-scroll",
      table(
        "Native latest dates",
        ["Series", "Latest date"],
        meta.native_latest.map((row) => [row.label.replace("USD/INR", FX_LABEL), fact(facts, row.fact_id)]),
      ),
    ),
    el("p", "source", provenance(context), " · ", meta.frozen ? "Frozen" : "Unfrozen"),
    el("h3", "", "Limitations"),
  );
  // Skip the document title, which repeats the "Limitations" heading above (P12 QA).
  renderMarkdown(root, n.limitations.slice(n.limitations[0]?.type === "h" ? 1 : 0), facts);
  const calendar = disclosure(
    "Calendar audit",
    el(
      "div",
      "table-scroll calendar-totals",
      table(
        "Daily alignment totals",
        ["Union", "Aligned", "Aligned in sample", "Excluded"],
        [
          ["union", "aligned", "aligned_in_sample", "excluded"].map((key) => {
            const id = `data.calendar.rows.daily.${key}`;
            return fact(facts, facts.has(id) ? id : null);
          }),
        ],
      ),
    ),
    el(
      "div",
      "table-scroll",
      table(
        "Exclusion reasons",
        ["Reason", "Count"],
        audit.exclusion_reasons.map((row) => [row.code, estimate(facts, row.count)]),
      ),
    ),
  );
  const outliers = disclosure(
    "Outliers",
    el(
      "p",
      "",
      "Outliers ",
      estimate(facts, audit.outliers.n_rows),
      " · Excluded ",
      estimate(facts, audit.outliers.n_excluded),
      " · no value was excluded",
    ),
    chartData(
      el(
        "div",
        "table-scroll",
        table(
          "Outlier status",
          ["Status", "Count"],
          audit.outliers.by_status.map((row) => [row.status, chartValue("count", row.count)]),
        ),
      ),
      path + "#outliers.by_status",
    ),
  );
  const gaps = disclosure(
    "Source gap explanations",
    el(
      "p",
      "",
      "Explained gaps ",
      estimate(facts, audit.source_gaps.n_explained),
      " · Candidate gaps ",
      chartData(el("span", "", chartValue("count", audit.source_gaps.n_candidate)), path + "#source_gaps"),
    ),
  );
  for (const drawer of [calendar, outliers, gaps]) drawer.classList.add("print-audit");
  const identity = disclosure(
    "Brent–rupee return identity",
    el("p", "", "Maximum absolute residual ", estimate(facts, audit.identity_max_abs)),
  );
  const robustness = data["results/robustness.json"];
  const robustnessDetails = disclosure(
    "Robustness battery",
    el(
      "div",
      "table-scroll",
      table(
        "Robustness summary",
        ["Statistic", "Variants", "Same sign"],
        robustness.summary.map((row) => [
          robustnessLabel(row.label),
          estimate(facts, row.n_variants),
          estimate(facts, row.n_same_sign),
        ]),
      ),
    ),
    chartData(
      el(
        "div",
        "table-scroll",
        table(
          "Robustness variants",
          ["Statistic", "Variant", "Base", "Value", "Difference", "Same sign", "Within interval"],
          robustness.rows.map((row) => [
            robustnessLabel(row.label),
            row.variant,
            chartValue("statistic", row.base),
            chartValue("statistic", row.value),
            chartValue("statistic", row.delta),
            row.same_sign === null ? "—" : row.same_sign ? "Yes" : "No",
            row.within_ci === null ? "—" : row.within_ci ? "Yes" : "No",
          ]),
        ),
      ),
      "results/robustness.json#rows",
    ),
  );
  const controls = data["results/controls.json"];
  const controlsDetails = disclosure(
    "Global controls",
    el(
      "div",
      "table-scroll",
      table(
        "Control comparison",
        ["Pair", "Controls", "Raw", "Partial", "Raw beta", "Controlled beta", "Survival ratio"],
        controls.rows.map((row) => [
          pairLabel(row.pair),
          chartData(el("span", "", row.controls.join(", ")), "results/controls.json#rows"),
          ...[row.raw, row.partial, row.beta_raw, row.beta_controlled, row.survival_ratio].map((e) =>
            estimate(facts, e, true),
          ),
        ]),
      ),
    ),
    el("p", "source", source(context, "results/controls.json#rows", true)),
  );
  const events = disclosure("Event log"),
    methods = disclosure("Methodology summary"),
    ai = disclosure("AI usage note");
  if (n.event_log.header.length) renderMarkdown(events, [{ type: "table", ...n.event_log }], facts);
  renderMarkdown(methods, n.methodology_summary, facts);
  renderMarkdown(ai, n.ai_usage, facts);
  const license = disclosure(
    "Licence notes",
    el("ul", "", ...meta.licence_notes.map((line) => el("li", "", line))),
  );
  root.append(
    el("h3", "", "Audit drawer"),
    calendar,
    outliers,
    gaps,
    identity,
    robustnessDetails,
    controlsDetails,
    events,
    methods,
    ai,
    license,
  );
  return view.node;
}

export function renderDictionary({ data }: Context): HTMLElement {
  const view = section(
    "dictionary",
    "Data dictionary",
    "Look up a column’s source, unit, or calculation.",
    "Search for a field name or a term within its definition.",
  );
  const search = el("input");
  search.type = "search";
  search.id = "dictionary-query";
  const rows = data["results/data_audit.json"].dictionary;
  const grid = chartData(el("div", "table-scroll dictionary-grid"), "results/data_audit.json#dictionary");
  grid.tabIndex = 0;
  grid.setAttribute("role", "region");
  grid.setAttribute("aria-label", "Dictionary results");
  const empty = el("p", "dictionary-empty", "No matching columns.");
  empty.setAttribute("role", "status");
  const entries = table(
    "Data dictionary",
    ["Column", "File", "Unit", "Source", "Derivation", "Timestamp"],
    rows.map((row) => [
      row.column,
      row.file,
      row.unit ?? "—",
      row.source?.replace(data["meta.json"].fx_sign_phrase, FX_LABEL) ?? "—",
      row.derivation?.replace(data["meta.json"].fx_sign_phrase, FX_LABEL) ?? "—",
      row.timestamp ?? "—",
    ]),
  );
  const tableRows = Array.from(entries.querySelectorAll<HTMLTableRowElement>("tbody tr"));
  const keys = rows.map((row) => Object.values(row).join(" ").toLowerCase());
  search.addEventListener("input", () => {
    const query = search.value.trim().toLowerCase();
    let found = false;
    for (const [index, row] of tableRows.entries()) {
      row.hidden = !keys[index]!.includes(query);
      found ||= !row.hidden;
    }
    grid.hidden = !found;
    empty.hidden = found;
    grid.scrollTop = 0;
  });
  grid.append(entries);
  empty.hidden = true;
  view.body.append(el("label", "control dictionary-search", "Search columns", search), empty, grid);
  return view.node;
}
