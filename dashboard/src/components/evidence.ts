import records from "../data/evidence-records.json";
import type { Context } from "../sections/context";
import type { CommitteeSample } from "../types/contract";
import { chartData, disclosure, el, fact, factPart, table, type Child } from "./dom";

type RecordKey = keyof typeof records;
interface Source {
  key?: RecordKey | undefined;
  path?: string;
  title?: string;
  factIds?: string[];
  headers?: string[] | undefined;
  rows?: (() => Child[][]) | undefined;
  filtered?: boolean | undefined;
  sample?: string | undefined;
  event?: { title: string; date: string; url: string };
}

const requests = new WeakMap<HTMLElement, Source>();
const factNames: Record<string, string> = {
  "decision.holdout.shock_rd.n500.primary": "Change in next-week loss probability",
  "decision.holdout.hedge_cvar_c_minus_s.n500_tri.base": "Extra loss in the worst five-session outcomes",
  "decision.holdout.downside_bss_vs_vol_pct.n500.holdout":
    "Forecast improvement over recent volatility alone",
};

export function checkSource(source: Source): HTMLButtonElement {
  const button = el("button", "check-source", "Check source");
  button.type = "button";
  button.setAttribute("aria-haspopup", "dialog");
  if (source.title) button.setAttribute("aria-label", "Check source: " + source.title);
  requests.set(button, source);
  return button;
}

function keyFor(path: string, section: string | undefined): RecordKey {
  if (path.includes("decision_shock")) return "shock";
  if (path.includes("decision_hedge")) return "hedge";
  if (path.includes("decision_model")) return "model";
  if (path.includes("q2_kpi")) return "rolling";
  if (path.includes("q1_corr")) return "heatmap";
  if (path.includes("q2_rolling") || path.includes("anomalies")) return "rolling";
  if (path.includes("q3_")) return "leadlag";
  if (path.includes("q4_")) return "spread";
  if (path.includes("q5_")) return "rupees";
  if (path.includes("regimes")) return "regimes";
  if (path.includes("events")) return "events";
  if (section && Object.hasOwn(records, section)) return section as RecordKey;
  return "audit";
}

const fmt = (value: number) => value.toFixed(2).replace("-", "−");
const count = (value: number) => value.toLocaleString("en-US");
const sourceLink = (url: string, label: string) => {
  const link = el("a", "", label);
  link.href = url;
  return link;
};
const textOf = (value: Child | undefined) => (typeof value === "string" ? value : (value?.textContent ?? ""));

function committeeRows(samples: [string, CommitteeSample][], pair: string) {
  return samples.flatMap(([title, sample]) => {
    const value = sample.pairs[pair];
    return value
      ? [
          [
            el(
              "div",
              "",
              title,
              el("small", "source-period-dates", sample.first, el("br"), "to " + sample.last),
            ),
            count(sample.n),
            el(
              "div",
              "",
              el("strong", "", fmt(value.r)),
              el("small", "source-period-dates", fmt(value.lo) + " to " + fmt(value.hi)),
            ),
          ],
        ]
      : [];
  });
}

export function evidenceDialog(root: HTMLElement, context: () => Context): void {
  const heading = el("h2");
  heading.id = "source-heading";
  const close = el("button", "button-quiet", "Close");
  close.type = "button";
  const body = el("div", "source-body");
  const dialog = el("dialog", "source-dialog", el("header", "source-header", heading, close), body);
  dialog.setAttribute("aria-labelledby", heading.id);
  root.append(dialog);
  let opener: HTMLElement | undefined;
  close.addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => opener?.focus());
  root.addEventListener("click", (event) => {
    const button = (event.target as Element).closest<HTMLElement>(".check-source");
    const request = button && requests.get(button);
    if (!button || !request) return;
    const section = button.closest(".section")?.id;
    const key = request.key ?? keyFor(request.path ?? "", section);
    const record = records[key];
    const { data, facts, filters, selection } = context();
    const meta = data["meta.json"];
    const committee = data["committee.json"];
    const fixed = !request.filtered;
    const trading = ["decisions", "shock", "hedge", "model"].includes(key);
    const dates = selection.frame?.dates ?? [];
    const first = fixed ? (trading ? meta.holdout_start : data["returns_daily.json"].dates[0]) : dates[0];
    const last = fixed ? meta.analytical_cutoff : dates.at(-1);
    const rows = request.rows?.() ?? [];
    const nIndex =
      request.headers?.findIndex((label) => /^(?:n\b|observations|sessions|windows|count)/i.test(label)) ??
      -1;
    const counts = nIndex < 0 ? [] : [...new Set(rows.map((row) => textOf(row[nIndex])).filter(Boolean))];
    const field = (label: string, value: string) => [el("dt", "", label), el("dd", "", value)] as const;
    const sampleNote =
      counts.length === 1
        ? counts[0]!
        : counts.length > 1
          ? "Varies by row. See the observations in the table below."
          : "";
    const factIds = request.factIds ?? [];
    const details: Child[] = [];
    if (request.event) {
      const { date, title, url } = request.event;
      heading.textContent = title;
      details.push(el("dl", "", ...field("Date", date), ...field("Records", "1 verified event")));
      details.push(
        el("p", "", new URL(url).hostname + " · ", sourceLink(url, "Open the cited event source online")),
      );
    } else if (committee && (key === "committee" || key === "volatility")) {
      heading.textContent = request.title ?? record.title;
      const v = committee.volatility;
      const d = committee.daily;
      const samples: [string, CommitteeSample][] =
        key === "committee"
          ? [
              ["2026 through cutoff", d["2026"]],
              ["2024–25", d["2024_25"]],
              ["2024–26 through cutoff", d.recent],
              ["Full study", d.full],
            ]
          : [
              ["Full study", v.full],
              ["2024–26 through cutoff", v.recent],
              ["Excluding windows touching 2020", v.ex_2020],
            ];
      details.push(el("p", "", key === "committee" ? committee.headline : committee.volatility_note));
      details.push(
        el(
          "div",
          "table-scroll source-periods",
          table(
            key === "committee" ? "USD/INR and Nifty 500" : "Brent USD and Nifty 500",
            [
              "Period and usable dates",
              key === "committee" ? "Sessions" : "Windows",
              "Correlation and 95% range",
            ],
            committeeRows(samples, key === "committee" ? "fx_n500" : "oil_n500"),
          ),
        ),
      );
    } else {
      heading.textContent = request.title ?? record.title;
      const basisCount = !fixed ? dates.length : data["returns_daily.json"].dates.length;
      const dateText = first && last ? first + " to " + last : filters.start + " to " + filters.end;
      details.push(
        el(
          "dl",
          "",
          ...field(
            key === "metrics" ? "Study cutoff for reference" : "Dates",
            key === "metrics" ? meta.analytical_cutoff : dateText,
          ),
          ...field(
            "Observations",
            request.sample ||
              sampleNote ||
              (key === "metrics"
                ? "One latest close per series. Dates shown below."
                : key === "ai"
                  ? "See reviewed and accepted event counts below."
                  : trading
                    ? "Counts vary by test and outcome. See registered results below."
                    : basisCount
                      ? count(basisCount) +
                        (fixed
                          ? " aligned daily returns in the study. Individual estimates can use fewer."
                          : " selected return periods before pair-specific exclusions.")
                      : "No estimate for these filters."),
          ),
          ...field(
            "View",
            key === "brent"
              ? "Exploratory study with fixed inputs"
              : fixed
                ? "Fixed study evidence"
                : "Exploratory selection",
          ),
        ),
      );
    }
    const factsRows = factIds
      .filter((id) => facts.has(id))
      .map((id) => {
        const entry = facts.get(id);
        const label = factNames[id] ?? (factIds.length === 1 ? (request.title ?? record.title) : id);
        return [
          label,
          fact(facts, id),
          entry.ci_low === null ? "—" : fact(facts, id, true),
          entry.n === null ? "—" : factPart(facts, id, "n"),
        ];
      });
    if (factsRows.length)
      details.push(
        el(
          "div",
          "table-scroll",
          table("Registered evidence", ["Measure", "Value", "Range", "Observations"], factsRows),
        ),
      );
    if (rows.length && rows.length <= 75 && request.headers)
      details.push(
        disclosure(
          "See the values behind this chart",
          el("div", "table-scroll", table(record.title, request.headers, rows)),
        ),
      );
    details.push(
      el("h3", "", "How it was calculated"),
      el("p", "", record.method),
      el("h3", "", "What to keep in mind"),
      el("p", "", record.limits),
    );
    const series: string[] = record.series;
    const publishers = meta.sources.filter((publisher) => series.includes(publisher.series));
    if (publishers.length)
      details.push(
        el("h3", "", "Publishers and data access"),
        el(
          "p",
          "",
          "The evidence shown here is included in this evaluator file. Publisher links need an internet connection. The underlying source files are subject to publisher terms.",
        ),
        el(
          "ul",
          "source-publishers",
          ...publishers.map((item) => {
            const latest = meta.native_latest.find((row) => row.series === item.series);
            return el(
              "li",
              "",
              el("strong", "", item.label + " · " + item.publisher),
              el(
                "p",
                "",
                item.source_id + " · " + item.unit,
                latest?.fact_id && facts.has(latest.fact_id)
                  ? el("span", "", " · Latest ", fact(facts, latest.fact_id))
                  : null,
              ),
              el("p", "", item.timestamp_note),
              el("p", "", item.licence_note),
              item.series === "brent_inr" ? null : sourceLink(item.url, "Official source"),
              item.series === "usdinr"
                ? el("span", "", " · ", sourceLink("https://www.rbi.org.in/", "RBI archive"))
                : null,
            );
          }),
        ),
      );
    details.push(el("p", "source", "Evidence record ", request.path ?? record.record));
    if (factIds.length)
      details.push(
        disclosure(
          "Exact fact references",
          el(
            "ul",
            "",
            ...factIds
              .filter((id) => facts.has(id))
              .map((id) => el("li", "", el("code", "", id), " · " + facts.get(id).source_table)),
          ),
        ),
      );
    body.replaceChildren(chartData(el("div", "", ...details), request.path ?? record.record, !fixed));
    opener = button;
    dialog.showModal();
    close.focus();
  });
}
