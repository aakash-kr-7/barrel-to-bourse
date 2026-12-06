import { chartData, disclosure, el, estimate, fact, factPart, table } from "../components/dom";
import { fixedNote, section } from "../components/section";
import { chartValue } from "../format/chart";
import type { Facts } from "../format/facts";
import { renderMarkdown } from "../format/markdown";
import { FX_LABEL, pairLabel } from "../state/selection";
import { source, type Context } from "./context";

function robustnessLabel(label: string): string {
  return label.replace(/\blag_m(\d+)\b/g, "lag −$1").replace(/\blag_p(\d+)\b/g, "lag +$1");
}

function link(href: string, label: string): HTMLAnchorElement {
  const node = el("a", "", label);
  node.href = href;
  return node;
}

// The submission folder holds the dashboard in 1_dashboard/ and the project in 6_code/.
const SUBMITTED: Record<string, string> = {
  "docs/rendered/ai_usage_note.md": "5_ai_usage/AI_usage_note.html",
  "data/interim/validation_report.md": "6_code/data/interim/validation_report.html",
};

function packageLink(path: string, label: string): HTMLAnchorElement {
  if (/\/1_dashboard\//i.test(location.pathname))
    return link("../" + (SUBMITTED[path] ?? "6_code/" + path), label);
  // Otherwise the standalone dashboard sits one level above the local build path.
  const prefix = /\/dashboard\/dist\//i.test(location.pathname) ? "../../" : "../";
  return link(prefix + path, label);
}

function optionalFact(facts: Facts, id: string): HTMLElement {
  return fact(facts, facts.has(id) ? id : null);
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
    "Sources and limits",
    "Trace each series to its publisher and check where the evidence stops.",
    "Source IDs identify the publisher series. Native latest dates can extend beyond the last common date used in the analysis.",
  );
  const meta = data["meta.json"],
    narrative = data["narrative.json"];
  const root = view.body;
  root.append(
    el(
      "div",
      "table-scroll detail-exhibit",
      table(
        "Sources, timestamps and licence notes",
        ["Series", "Publisher", "Source ID", "Time", "Unit", "Licence", "Reference"],
        meta.sources.map((row) => [
          row.series === "usdinr" ? FX_LABEL : row.label,
          chartData(el("span", "", row.publisher), "meta.json#sources"),
          chartData(link(row.url, row.source_id), "meta.json#sources"),
          chartData(el("span", "", row.timestamp_note), "meta.json#sources"),
          row.unit,
          row.licence_note,
          row.r_ids.join(", "),
        ]),
      ),
    ),
    fixedNote(explore),
    el("p", "", link("#dictionary", "Search the data dictionary")),
    el("h3", "", "Latest observations and common cutoff"),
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
  );
  const limits = disclosure("Full study limits");
  // The disclosure already supplies the document title.
  renderMarkdown(limits, narrative.limitations.slice(narrative.limitations[0]?.type === "h" ? 1 : 0), facts);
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
  const methods = disclosure("Methodology summary");
  renderMarkdown(methods, narrative.methodology_summary, facts);
  const license = disclosure(
    "Licence notes",
    el("ul", "", ...meta.licence_notes.map((line) => el("li", "", line))),
  );
  root.append(limits, methods, license, robustnessDetails, controlsDetails);
  return view.node;
}

const calendarReasons: Record<string, string> = {
  AFTER_LATEST: "After a source’s latest observation",
  FBIL_NOT_PUBLISHED: "Indian fixing unavailable",
  NSE_HOLIDAY: "Indian exchange holiday",
  SOURCE_GAP: "Source gap",
  SPECIAL_SESSION: "Special session without all core observations",
  UK_HOLIDAY: "UK holiday",
  US_HOLIDAY: "US holiday",
  WEEKEND: "Weekend",
};

const outlierStatuses: Record<string, string> = {
  derived_components_confirmed: "Confirmed from component series",
  raw_confirmed_single_source: "Confirmed from one publisher",
  real_move_event_anchor: "Source value coincident with a dated event",
  real_move_second_source: "Corroborated by a second series",
  stale_run_raw_confirmed: "Repeated levels confirmed in the source",
};

function forwardFill(facts: Facts): HTMLDetailsElement | null {
  if (!facts.has("data.ffill_exhibit.lag0.brent_n50.inner")) return null;
  const cell = (pair: string, variant: string) => {
    const id = `data.ffill_exhibit.lag0.${pair}.${variant}`;
    return el(
      "span",
      "",
      fact(facts, id),
      el("small", "", " · ", fact(facts, id, true), " · n = ", factPart(facts, id, "n")),
    );
  };
  return disclosure(
    "Forward-fill bias demonstration",
    el(
      "p",
      "",
      "Carrying an old level onto a closed date creates an artificial zero return. The next observation then absorbs the move. This descriptive comparison uses the same study period and two calendars. The analytical panel uses common dates.",
    ),
    el(
      "div",
      "table-scroll",
      table(
        "Same-day correlations with the Nifty 50 total return index",
        ["Series", "Common dates", "Forward-filled dates"],
        [
          ["Brent (USD)", cell("brent_n50", "inner"), cell("brent_n50", "ffill")],
          [FX_LABEL, cell("usdinr_n50", "inner"), cell("usdinr_n50", "ffill")],
        ],
      ),
    ),
    el(
      "div",
      "table-scroll",
      table(
        "Artificial zero returns introduced by forward-fill",
        ["Series", "Artificial zero returns"],
        [
          ["Brent (USD)", "brent_usd"],
          [FX_LABEL, "usdinr"],
          ["Nifty 50 TRI", "n50_tri"],
          ["Nifty 500 TRI", "n500_tri"],
        ].map(([label, key]) => [label!, fact(facts, `data.ffill_exhibit.zeros.${key}.artificial`)]),
      ),
    ),
    el("p", "", "The crude correlation rises and the rupee correlation moves closer to zero."),
  );
}

export function renderCompile({ data, facts }: Context): HTMLElement {
  const view = section(
    "compile",
    "Compile and clean",
    "Match native observations across markets before calculating returns.",
    "The calendar starts at the download window. The common-date panel includes warm-up observations for rolling calculations, and the analytical sample begins after warm-up.",
  );
  const audit = data["results/data_audit.json"];
  const exclusions = el(
    "div",
    "table-scroll",
    table(
      "Why dates were left out",
      ["Primary reason", "Dates"],
      audit.exclusion_reasons.map(({ code, count }) => [
        calendarReasons[code] ?? code.replaceAll("_", " "),
        estimate(facts, count),
      ]),
    ),
  );
  const outliers = disclosure(
    "Outlier and unit checks",
    el(
      "p",
      "",
      "The build checked units, plausible ranges, duplicate dates and consistency across open, high, low and close prices. The outlier audit checked ",
      estimate(facts, audit.outliers.n_rows),
      " flags against the source rows and used corroborating series or dated events when available. All flagged observations were retained, including repeated Brent levels confirmed in EIA’s source.",
    ),
    el(
      "div",
      "table-scroll",
      table(
        "Outlier review outcomes",
        ["Outcome", "Flags"],
        audit.outliers.by_status.map(({ status }) => [
          outlierStatuses[status] ?? status.replaceAll("_", " "),
          optionalFact(facts, `data.outliers.status.daily.${status}`),
        ]),
      ),
    ),
    el(
      "p",
      "",
      "Brent’s INR log return equals the sum of its USD log return and the exchange-rate log return. Maximum absolute residual, rounded ",
      estimate(facts, audit.identity_max_abs),
      ".",
    ),
    el("p", "", packageLink("data/interim/validation_report.md", "Open the data validation report")),
  );
  outliers.classList.add("print-audit");
  const fxSplice = disclosure(
    "RBI to FBIL handover",
    el(
      "p",
      "",
      "The series uses the Reserve Bank of India fixing through 2018-07-09 and the Financial Benchmarks India fixing from 2018-07-10. The archives overlap on ",
      optionalFact(facts, "data.fx_splice.overlap.n_dates"),
      " date, with ",
      optionalFact(facts, "data.fx_splice.overlap.n_mismatch"),
      " differences at published precision. The checks also compared both handover fixings with the Federal Reserve’s New York noon quote.",
    ),
  );
  view.body.append(
    el(
      "div",
      "detail-exhibit",
      el(
        "div",
        "table-scroll calendar-totals",
        table(
          "From the full calendar to the study sample",
          ["Stage", "Dates"],
          [
            ["Calendar dates considered", "union"],
            ["Dates excluded", "excluded"],
            ["Dates with all core observations", "aligned"],
            ["Common dates in the study sample", "aligned_in_sample"],
          ].map(([label, key]) => [label!, optionalFact(facts, `data.calendar.rows.daily.${key}`)]),
        ),
      ),
      exclusions,
      el(
        "p",
        "",
        "A common date has a Brent spot price, an exchange-rate fixing and both Nifty total return indices. Calculating log returns after alignment gives every series the same interval. The audit assigns one primary reason per excluded date.",
      ),
      forwardFill(facts),
    ),
    el(
      "p",
      "",
      "The audit logged explanations for ",
      estimate(facts, audit.source_gaps.n_explained),
      " missing observations across individual series, including validation series and controls. Some explanations still await primary notices.",
    ),
    outliers,
    fxSplice,
    disclosure(
      "Why total returns for equities",
      el(
        "p",
        "",
        "The total return index (TRI) includes reinvested dividends and represents the committee’s equity exposure. The price return index (PRI) supplies market levels and the open and close prices needed to study overnight moves. The robustness checks compare the two index bases.",
      ),
    ),
  );
  return view.node;
}

export function renderAi({ data, facts }: Context): HTMLElement {
  const view = section(
    "ai",
    "AI use and checks",
    "AI proposed events and drafted commentary. Source review and code checked both.",
    "Acceptance means a primary record supported a dated, relevant claim. Pins are selected from verified events and describe what coincided with a move.",
  );
  const narrative = data["narrative.json"];
  const accepted = data["events.json"].events.find(({ event_id }) => event_id === "EV006");
  const examples = accepted
    ? el(
        "div",
        "table-scroll",
        table(
          "Examples from the event review",
          ["Candidate", "Decision", "Source and reason"],
          [
            [
              `${accepted.label} · ${accepted.date} · ${accepted.event_id}`,
              "Accepted",
              el(
                "span",
                "",
                link(accepted.source_url, "Federal Reserve statement"),
                ` (grade ${accepted.source_grade}). The dated statement confirms the policy rate increase.`,
              ),
            ],
            [
              "US presidential inauguration · 2017-01-20 · EV001",
              "Rejected",
              el(
                "span",
                "",
                // EV001 is omitted from the dashboard event data. Its review is recorded in docs/event_log.csv (R-056).
                link(
                  "https://www.inaugural.senate.gov/58th-inaugural-ceremonies/",
                  "US congressional record",
                ),
                " (grade A). The record confirms the ceremony date. The proposal identified no dated policy action or specific link to the tracked markets.",
              ),
            ],
          ],
        ),
      )
    : null;
  const aiNote = disclosure("Read the AI usage note here");
  renderMarkdown(aiNote, narrative.ai_usage, facts);
  view.body.append(
    el(
      "div",
      "detail-exhibit",
      el(
        "div",
        "table-scroll",
        table(
          "Event proposals and reviews",
          ["Proposed", "Accepted", "Rejected", "Shown as pins"],
          [
            ["proposed", "accepted", "rejected", "displayed"].map((key) =>
              optionalFact(facts, "ai.events." + key),
            ),
          ],
        ),
      ),
      examples,
      el(
        "p",
        "",
        packageLink("docs/rendered/ai_usage_note.md", "Open the AI usage note in the evaluator package"),
      ),
    ),
    el(
      "p",
      "",
      "The commentary check requires fact tokens for numbers, valid references, the action selected by the decision rules, and language that follows the study rules. The rendered text then passes the number check. The edited draft passes the same checks.",
    ),
    el(
      "p",
      "",
      "The source review distinguishes link access, corroboration and invention. A separate reviewer rechecked a sample against the primary sources.",
    ),
    el(
      "p",
      "",
      packageLink("docs/event_log.csv", "Event review records"),
      " · ",
      packageLink("docs/ai/commentary_edit_diff.md", "Commentary edit record"),
    ),
    aiNote,
  );
  if (narrative.event_log.header.length) {
    const eventTable = el("div", "table-scroll");
    renderMarkdown(eventTable, [{ type: "table", ...narrative.event_log }], facts);
    view.body.append(disclosure("Review log for accepted events", eventTable));
  }
  return view.node;
}

export function renderDictionary({ data }: Context): HTMLElement {
  const view = section(
    "dictionary",
    "Data dictionary",
    "Look up a column’s source, units, calculation or timestamp.",
    "Search by column name or any term in its definition.",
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
  view.body.append(
    el(
      "div",
      "detail-exhibit",
      el("label", "control dictionary-search", "Search columns", search),
      empty,
      grid,
    ),
  );
  return view.node;
}
