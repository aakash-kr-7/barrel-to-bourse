import type { CustomSeriesOption } from "echarts/charts";
import { renderChart } from "../charts/base";
import { seriesColour, token } from "../charts/theme";
import { actionChip, chartData, disclosure, el, estimate, fact, table, type Child } from "../components/dom";
import type { Facts } from "../format/facts";
import type { Estimate } from "../types/contract";
import { fixedNote, section } from "../components/section";
import { chartValue } from "../format/chart";
import { seriesLabels } from "../state/selection";
import { source, type Context } from "./context";
import { curves, whiskers } from "./result-charts";
import { verdicts, verdictText, type Verdict } from "./verdicts";

/** A heading row for one test: anchor target for the summary links, with its verdict. */
function testHead(verdict: Verdict, number: string): HTMLElement {
  const status = el("span", "verdict__status", verdictText(verdict));
  status.dataset.kind = verdict.kind;
  const head = el(
    "div",
    "test-head",
    el("p", "test-head__kicker", "Test " + number),
    el("h3", "test-head__title", verdict.title, " ", status),
    el("p", "test-head__question", verdict.question),
  );
  head.id = verdict.anchor;
  return head;
}

// Reader names for the frozen strategy codes [D-063] (P12 QA: the letters were unexplained).
const STRATEGY: Record<string, string> = {
  U: "Unhedged (U)",
  S: "Static (S)",
  B: "Full beta (B)",
  C: "Stress-switched (C)",
};
const SHORT: Record<string, string> = { U: "Unhedged", S: "Static", B: "Full beta", C: "Switched" };
const METRIC: Record<string, string> = {
  cvar5: "Tail loss",
  ann_vol: "Volatility",
};
const COMPARISON: Record<string, string> = {
  "C-S": "vs static",
  "C-U": "vs unhedged",
};

const REPLAY_VALUE: Record<string, string> = {
  brent_close: "Trigger size, Brent in rupees:",
  nse_open: "Modelled next-week loss probability:",
};

type HedgeKey = "ann_vol" | "cvar5" | "max_dd" | "cost_drag" | "turnover" | "avg_notional";
const HEDGE_COLUMNS: [HedgeKey, string][] = [
  ["ann_vol", "Annualised volatility, % a year"],
  ["cvar5", "Average loss on the worst five-session outcomes (% of portfolio value)"],
  ["max_dd", "Maximum drawdown"],
  ["cost_drag", "Cost drag, % of NAV a year"],
  ["turnover", "Turnover, times a year"],
  ["avg_notional", "Average notional, × NAV"],
];

function hedgeColumns(
  rows: readonly ({ strategy: string } & Record<HedgeKey, Estimate>)[],
  facts: Facts,
): [string[], Child[][]] {
  const keep = HEDGE_COLUMNS.filter(([key]) => rows.some((row) => row[key].fact_id));
  return [
    ["Strategy", ...keep.map(([, label]) => label)],
    rows.map((row) => [
      STRATEGY[row.strategy] ?? row.strategy,
      ...keep.map(([key]) => estimate(facts, row[key])),
    ]),
  ];
}

function pending(root: HTMLElement, title: string, message: string | null): void {
  root.append(
    el(
      "article",
      "result-table",
      el("h3", "", title),
      el("p", "source", message ?? "This test on 2024–26 data we had not looked at is pending."),
    ),
  );
}

export function renderDecisions(context: Context): HTMLElement {
  const { data, facts, explore } = context;
  const view = section(
    "decisions",
    "Decision tests",
    "Would the three rules set in advance have helped on 2024–26 data we had not looked at?",
    "Each test shows the result against its baseline and the threshold for acting.",
  );
  const exhibit = el("div", "detail-exhibit shock-exhibit", fixedNote(explore));
  const overview = el("div", "small-grid decision-grid");
  view.body.append(exhibit, overview);
  const [shockVerdict, hedgeVerdict, modelVerdict] = verdicts(data);
  const shock = data["results/decision_shock.json"],
    shockPath = "results/decision_shock.json";
  if (shock.status === "pending") pending(exhibit, "Shock study", shock._meta.notes);
  else {
    exhibit.append(testHead(shockVerdict!, "one"));
    const selected = shock.summary.filter(
      (row) => row.trigger === "primary" && row.index !== "n500_minus_n50",
    );
    const marks = selected.flatMap((row) => {
      const index = row.index === "n50" ? "n50" : "n500";
      return [
        { label: seriesLabels[index] + "\nBaseline", group: "Baseline", entry: row.p_loss_baseline },
        { label: seriesLabels[index] + "\nAfter trigger", group: "After trigger", entry: row.p_loss_trigger },
      ];
    });
    const intervals: CustomSeriesOption = {
      type: "custom",
      silent: true,
      encode: { x: 0, y: [1, 2] },
      data: marks.map(({ entry }, i) => [i, entry.ci_lo, entry.ci_hi]),
      renderItem: (params, api) => {
        const entry = marks[params.dataIndex]?.entry;
        if (!entry || entry.ci_lo === null || entry.ci_hi === null) return;
        const [x, lo] = api.coord([api.value(0), entry.ci_lo]);
        const [, hi] = api.coord([api.value(0), entry.ci_hi]);
        const style = { stroke: token("ink"), lineWidth: 1 };
        return {
          type: "group",
          children: [
            { type: "line", shape: { x1: x!, x2: x!, y1: lo!, y2: hi! }, style },
            { type: "line", shape: { x1: x! - 4, x2: x! + 4, y1: lo!, y2: lo! }, style },
            { type: "line", shape: { x1: x! - 4, x2: x! + 4, y1: hi!, y2: hi! }, style },
          ],
        };
      },
    };
    const episodes = selected.find((row) => row.index === "n500");
    if (episodes) {
      const { p_loss_trigger: trigger, p_loss_baseline: baseline, rd_pp: difference } = episodes;
      exhibit.append(
        el(
          "div",
          "shock-findings",
          el(
            "article",
            "shock-finding shock-finding--baseline",
            el("h4", "", "Nifty 500 baseline"),
            el("p", "shock-finding__value", estimate(facts, baseline)),
            el("p", "", "Eligible days without a trigger."),
          ),
          el(
            "article",
            "shock-finding shock-finding--trigger",
            el("h4", "", "Nifty 500 after a trigger"),
            el("p", "shock-finding__value", estimate(facts, trigger)),
            el("p", "", "Days with a sharp move in Brent priced in rupees."),
          ),
          el(
            "article",
            "shock-finding shock-finding--action",
            el("h4", "", "Crude trigger decision"),
            el("p", "shock-finding__value", actionChip(shock.gate_status.value)),
            shock.gate_status.value === "NO-ACTION"
              ? el("p", "", "Keep the equity allocation in place when this trigger fires on its own.")
              : null,
          ),
        ),
        el(
          "p",
          "shock-uncertainty",
          difference.value !== null && difference.value < 0
            ? "Losses were less frequent after a trigger in this sample. "
            : "",
          "Estimated change versus baseline ",
          estimate(facts, difference, true),
          ".",
          difference.ci_lo !== null &&
            difference.ci_hi !== null &&
            difference.ci_lo < 0 &&
            difference.ci_hi > 0
            ? " The interval allows for both lower and higher loss risk."
            : "",
        ),
      );
    }
    renderChart(exhibit, {
      id: "loss-probability",
      title: "Frequency of a loss of at least two percent over five sessions",
      source: shockPath + "#summary",
      caption: source(context, shockPath, true),
      options: {
        grid: { left: 58, right: 20, top: 32, bottom: 60 },
        xAxis: {
          type: "category",
          data: marks.map((row) => row.label),
          axisLabel: { interval: 0, width: 74, overflow: "break" },
        },
        yAxis: {
          type: "value",
          min: 0,
          axisLabel: { formatter: (value: number) => chartValue("probability", value) },
        },
        tooltip: {
          trigger: "item",
          renderMode: "richText",
          valueFormatter: (value: number) => chartValue("probability", value),
        },
        series: [
          {
            type: "bar",
            barMaxWidth: "70%",
            data: marks.map((row) => ({
              value: row.entry.value,
              itemStyle: {
                color: token(row.group === "Baseline" ? "rule" : "accent"),
                borderColor: token(row.group === "Baseline" ? "ink-2" : "accent"),
                borderWidth: 1,
                borderRadius: [4, 4, 0, 0],
              },
            })),
            label: {
              show: true,
              position: "top",
              color: token("ink"),
              formatter: (item: { dataIndex: number }) => {
                const id = marks[item.dataIndex]?.entry.fact_id;
                return id ? facts.display(id) : "—";
              },
            },
          },
          intervals,
        ],
      },
      headers: ["Group", "Loss probability", "Interval"],
      rows: () =>
        marks.map((row) => [row.label, estimate(facts, row.entry), fact(facts, row.entry.fact_id, true)]),
    });
    exhibit.append(
      el(
        "p",
        "",
        "2024–26 test period ",
        shock.holdout.start,
        " to ",
        shock.holdout.end,
        episodes ? el("span", "", " · Episodes ", estimate(facts, episodes.n_episodes)) : null,
      ),
    );
    const gate = el("article", "result-table", el("h3", "", "Decision threshold"));
    gate.append(
      el(
        "div",
        "table-scroll",
        table(
          "Threshold conditions",
          ["Condition", "Threshold", "Value", "Result"],
          shock.gate.map((row) => [
            row.label,
            chartData(el("span", "", row.threshold_text), shockPath + "#gate"),
            row.detail_values
              ? el(
                  "span",
                  "",
                  ...row.detail_values.map((detail, i) =>
                    el("span", "", i === 0 ? "" : " · ", detail.label + ": ", estimate(facts, detail.value)),
                  ),
                )
              : estimate(facts, row.value),
            el(
              "span",
              row.passed === null ? "" : row.passed ? "gate-pass" : "gate-fail",
              row.passed === null ? "Pending" : row.passed ? "Pass" : "Fail",
            ),
          ]),
        ),
      ),
      el("p", "", actionChip(shock.gate_status.value)),
    );
    const events = chartData(
      disclosure(
        "Trigger events",
        el(
          "div",
          "table-scroll",
          table(
            "Test-period trigger events",
            [
              "Trigger date",
              "Episode",
              "Magnitude",
              "Nifty 50",
              "Nifty 500",
              "Nifty 50 loss",
              "Nifty 500 loss",
            ],
            shock.events.map((row) => [
              row.trigger_date,
              row.episode_id,
              chartValue("statistic", row.magnitude),
              chartValue("return", row.outcome_n50),
              chartValue("return", row.outcome_n500),
              row.loss_n50 === null ? "—" : row.loss_n50 ? "Yes" : "No",
              row.loss_n500 === null ? "—" : row.loss_n500 ? "Yes" : "No",
            ]),
          ),
        ),
      ),
      shockPath + "#events",
    );
    gate.append(events);
    gate.classList.add("span-all");
    overview.append(gate);
  }
  const hedge = data["results/decision_hedge.json"],
    hedgePath = "results/decision_hedge.json";
  if (hedge.status === "pending") pending(overview, "Hedge test", hedge._meta.notes);
  else {
    overview.append(testHead(hedgeVerdict!, "two"));
    const panel = el(
      "div",
      "span-all",
      el("h3", "", "Hedge comparison on 2024–26 data we had not looked at"),
    );
    panel.append(
      el(
        "div",
        "table-scroll",
        table(
          "Hedge metrics",
          // A column is shown only when its metric has registered facts: the real holdout
          // registers none for drawdown and turnover, so those columns are omitted (P11-07).
          ...hedgeColumns(hedge.metrics, facts),
        ),
      ),
      el(
        "p",
        "",
        "The switched hedge is on only when the rupee alert is active. The static hedge is matched to the switched hedge's average development size; on 2024–26 data we had not looked at the two averages differ slightly (last column), so timing is not the only difference.",
      ),
    );
    whiskers(
      panel,
      context,
      "hedge-diff",
      "Switched hedge minus each comparator, with likely ranges",
      hedgePath + "#diffs",
      hedge.diffs.map((row) => ({
        label:
          (METRIC[row.metric] ?? row.metric.replaceAll("_", " ")) +
          ": " +
          (COMPARISON[row.comparison] ?? row.comparison),
        value: row.diff.value,
        lo: row.diff.ci_lo,
        hi: row.diff.ci_hi,
        factId: row.diff.fact_id,
        colour: token("accent"),
      })),
      "pp_difference",
      "Difference (percentage points)",
    );
    if (hedge.paths.dates.length) {
      curves(
        panel,
        context,
        "hedge-path",
        "Cumulative strategy value",
        hedgePath + "#paths",
        hedge.paths.dates,
        (["U", "S", "C"] as const).map((id, i) => ({
          label: SHORT[id]!,
          colour: seriesColour((["n50", "n500", "brent_usd"] as const)[i]!),
          values: hedge.paths[id],
          dashed: id === "S",
        })),
        "level",
        "Indexed value",
      );
    } else panel.append(el("p", "source", "Paths not exported."));
    if (hedge.hedge_ratio.months.length) {
      curves(
        panel,
        context,
        "hedge-ratio",
        "Monthly hedge ratio",
        hedgePath + "#hedge_ratio",
        hedge.hedge_ratio.months,
        (["S", "B", "C"] as const).map((id, i) => ({
          label: SHORT[id]!,
          colour: seriesColour((["n50", "n500", "brent_usd"] as const)[i]!),
          values: hedge.hedge_ratio[id],
          step: true,
          dashed: id === "S",
        })),
        "ratio",
        "Hedge ratio",
        false,
        "Month",
        hedge.hedge_ratio.months.flatMap((month, i) =>
          hedge.hedge_ratio.stress_on[i]
            ? [
                [
                  { xAxis: month, itemStyle: { color: token("holdout-wash") } },
                  { xAxis: hedge.hedge_ratio.months[i + 1] ?? month },
                ],
              ]
            : [],
        ),
      );
    }
    overview.append(panel);
  }

  const model = data["results/decision_model.json"],
    modelPath = "results/decision_model.json";
  if (model.status === "pending") pending(overview, "Downside model", model._meta.notes);
  else {
    overview.append(testHead(modelVerdict!, "three"));
    const panel = el("div", "span-all model-panel");
    const calibration = model.calibration;
    renderChart(panel, {
      id: "calibration",
      title: "Observed versus estimated loss frequency",
      source: modelPath + "#calibration",
      caption: source(context, modelPath),
      options: {
        grid: { left: 66, right: 22, top: 32, bottom: 54 },
        xAxis: {
          type: "value",
          min: 0,
          max: 1,
          name: "Estimated frequency",
          nameLocation: "middle",
          nameGap: 32,
          axisLabel: { formatter: (value: number) => chartValue("probability", value) },
        },
        yAxis: {
          type: "value",
          min: 0,
          max: 1,
          name: "Observed frequency",
          axisLabel: { formatter: (value: number) => chartValue("probability", value) },
        },
        tooltip: {
          trigger: "item",
          renderMode: "richText",
          confine: true,
          formatter: ({ value }: { value: number[] }) =>
            "Estimated " +
            chartValue("probability", value[0]) +
            " · Observed " +
            chartValue("probability", value[1]) +
            " · n " +
            chartValue("count", value[2]),
        },
        series: [
          {
            type: "line",
            symbol: "none",
            silent: true,
            data: [
              [0, 0],
              [1, 1],
            ],
            lineStyle: { color: token("axis"), type: "dashed" },
          },
          {
            type: "scatter",
            symbolSize: 8,
            itemStyle: { color: seriesColour("n500") },
            data: calibration.map((row) => [row.p_mean, row.obs_rate, row.n]),
          },
        ],
      },
      headers: ["Decile", "Estimated frequency", "Observed frequency", "Observations"],
      rows: () =>
        calibration.map((row) => [
          chartValue("count", row.bin),
          chartValue("probability", row.p_mean),
          chartValue("probability", row.obs_rate),
          chartValue("count", row.n),
        ]),
    });
    whiskers(
      panel,
      context,
      "brier-skill",
      "Loss forecast comparison: both likely ranges include zero",
      modelPath + "#bss",
      // Scores are a few thousandths, so the axis shows them x 100; at two decimals the raw
      // scale printed every tick as 0.00 (P12 QA). The data table keeps the registered facts.
      model.bss.map((row) => {
        const pct = (v: number | null) => (v === null ? null : 100 * v);
        return {
          label: row.vs === "vol_only" ? "Versus volatility only" : "Versus climatology",
          value: pct(row.value.value),
          lo: pct(row.value.ci_lo),
          hi: pct(row.value.ci_hi),
          factId: row.value.fact_id,
          colour: token("ink"),
        };
      }),
      "return",
      "Forecast improvement over baseline (%)",
    );
    panel.append(
      el(
        "p",
        "",
        model.verdict.value === "no_incremental_skill"
          ? "Adding the oil and currency measures was no better than a simple baseline on 2024–26 data we had not looked at."
          : model.verdict.value === "skill"
            ? "The decision rule found an improvement on 2024–26 data we had not looked at."
            : "Verdict pending.",
      ),
    );
    overview.append(panel);
  }
  const replay = data["results/decision_replay.json"],
    replayPath = "results/decision_replay.json";
  if (replay.status === "pending") pending(view.body, "Decision replay", replay._meta.notes);
  else {
    const path = replay.path;
    view.body.append(
      el("h3", "", "Decision replay"),
      el(
        "ol",
        "timeline",
        ...replay.timeline.map((row) =>
          el(
            "li",
            "",
            chartData(
              el("span", "", row.label + " · " + row.ts_ist + " · " + row.known),
              replayPath + "#timeline",
            ),
            // Label each value instead of running it into the sentence (P11-07).
            row.value.fact_id
              ? el(
                  "span",
                  "",
                  " ",
                  REPLAY_VALUE[row.clock] ?? "Value:",
                  " ",
                  estimate(facts, row.value),
                  row.clock === "brent_close" ? " (daily log return, %)." : ".",
                )
              : null,
          ),
        ),
      ),
    );
    if (path.sessions.length)
      curves(
        view.body,
        context,
        "replay-path",
        "Realised returns against the baseline fan",
        replayPath + "#path",
        path.sessions,
        [
          {
            label: "Baseline",
            values: path.baseline_p50,
            lo: path.baseline_p05,
            hi: path.baseline_p95,
            colour: token("ink-3"),
          },
          {
            label: "Middle baseline range",
            values: path.sessions.map(() => null),
            lo: path.baseline_p25,
            hi: path.baseline_p75,
            colour: token("ink"),
          },
          { label: "Nifty 50", values: path.realised_n50, colour: seriesColour("n50") },
          { label: "Nifty 500", values: path.realised_n500, colour: seriesColour("n500"), dashed: true },
        ],
        "return",
        "Cumulative return",
        false,
        "Session",
      );
    else view.body.append(el("p", "source", "Paths not exported."));
    view.body.append(
      el(
        "p",
        "source",
        "The rule selected the episode with the largest trigger in the 2024–26 data we had not looked at.",
      ),
    );
  }
  return view.node;
}
