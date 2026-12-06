import type { MarkLineComponentOption } from "echarts/components";
import { disposeCharts, renderChart, updateChart } from "../charts/base";
import { lineHeaders, lineOptions, lineRows, type Curve } from "../charts/options";
import { seriesColour, token } from "../charts/theme";
import { chartData, disclosure, el, fact, insufficient, table } from "../components/dom";
import { checkSource } from "../components/evidence";
import { choose } from "../components/filters";
import { section } from "../components/section";
import { chartValue } from "../format/chart";
import {
  ANNUAL_MESSAGE,
  factorPairs,
  pairLabel,
  SHOCK_NOTE,
  splitPair,
  UNAVAILABLE,
} from "../state/selection";
import type { PairId } from "../types/contract";
import { source, type Context } from "./context";

const oilAnnotations: Record<string, { label: string; context: string }> = {
  EV013: {
    label: "Fed emergency rate cut",
    context: "The cut coincided with an unusually positive stretch for Brent and Nifty 500 correlations.",
  },
  EV019: {
    label: "Russia invades Ukraine",
    context:
      "The invasion coincided with a large Brent move while its correlation with the Nifty 500 was near zero.",
  },
};

export function renderRolling(context: Context): HTMLElement {
  const { data, facts, filters, explore, selection } = context;
  const view = section(
    "rolling",
    "Has the relationship changed over time?",
    "The correlation over the previous 60-day or 180-day window, recalculated every day since 2016.",
    "Each point gives the correlation over the selected window. Its shaded confidence interval can include zero. Amber shading marks unusually strong departures from a pair's past correlations. Pins mark verified events coincident with the highlighted periods.",
  );
  chartData(view.help, "results/q2_rolling.json#series");
  chartData(view.node.querySelector<HTMLElement>(".subtitle")!, "results/q2_rolling.json#series");
  const result = data["results/q2_rolling.json"];
  const allPairs = [...new Set(result.series.map((row) => row.pair))];
  const current = factorPairs(filters);
  let pair: PairId = current.includes("brent_usd__n500") ? "brent_usd__n500" : current[0]!;
  let window: 60 | 180 = 60;
  let selectedEvent: number | null = null;
  const output = el("div");
  const depth = el("div", "rolling-depth");
  const windowSelect = choose(
    "rolling-window",
    "Window",
    ["60", "180"],
    { "60": "60-day window", "180": "180-day window" },
    "60",
    (value) => {
      window = value === "60" ? 60 : 180;
      draw();
    },
  );
  const pairSelect = choose(
    "rolling-pair",
    "Pair",
    allPairs,
    Object.fromEntries(allPairs.map((id) => [id, pairLabel(id)])) as Record<PairId, string>,
    pair,
    (value) => {
      pair = value;
      draw();
    },
  );
  const shock = el("button", "", "Shock type");
  shock.disabled = true;
  shock.type = "button";
  shock.title = SHOCK_NOTE;
  const exhibit = el("div", "detail-exhibit");
  exhibit.append(
    chartData(
      el("div", "local-controls", windowSelect.label, pairSelect.label, explore ? shock : null),
      "results/q2_rolling.json#series",
    ),
  );
  if (explore) exhibit.append(el("p", "source", SHOCK_NOTE));
  const events = disclosure("Checked events and additional results", depth);
  exhibit.append(output, events);
  view.body.append(exhibit);
  function draw() {
    disposeCharts(output);
    output.replaceChildren();
    depth.replaceChildren();
    const path = explore ? "returns_daily.json#columns" : "results/q2_rolling.json#series";
    const dates = explore ? (selection.frame?.dates ?? []) : result.dates;
    const pairs: PairId[] =
      pair === "brent_usd__n500" && filters.index === "n500" ? [pair, "usdinr__n500"] : [pair];
    const curves: Curve[] = [];
    let message = explore && !selection.frame ? ANNUAL_MESSAGE : null;
    for (const key of pairs) {
      const stored = result.series.find((row) => row.pair === key && row.window === window);
      const values = explore
        ? selection.frame && selection.roll(key, window)
        : stored && { kind: "ok" as const, ...stored };
      if (!values) continue;
      if (values.kind === "insufficient") {
        message = values.message;
        continue;
      }
      const [x, y] = splitPair(key);
      curves.push({
        label: pairLabel(key),
        values: values.rho,
        lo: values.lo,
        hi: values.hi,
        colour: seriesColour(x),
        dashed: y === "n500",
      });
    }
    const meta = data["meta.json"];
    const holdout = dates.find((date) => date >= meta.holdout_start);
    const areas: unknown[] = [];
    if (holdout)
      areas.push([
        {
          name: "Decision-test dates",
          xAxis: Date.parse(holdout),
          itemStyle: { color: token("holdout-wash") },
        },
        { xAxis: Date.parse(dates.at(-1)!) },
      ]);
    const anomalies = data["results/q2_anomalies.json"].anomalies.filter(
      (row) => pairs.includes(row.pair) && row.window === window,
    );
    const anomalyMarks: NonNullable<MarkLineComponentOption["data"]> = [];
    for (const anomaly of anomalies) {
      const start = dates.find((date) => date >= anomaly.start),
        end = dates
          .slice()
          .reverse()
          .find((date) => date <= anomaly.end);
      if (start && end && start === end) {
        anomalyMarks.push({
          xAxis: Date.parse(start),
          name: "Unusual window",
          lineStyle: { color: token("unfrozen-ink"), width: 2, type: "dashed" },
          label: { show: false },
        });
      } else if (start && end && start < end)
        areas.push([
          {
            xAxis: Date.parse(start),
            itemStyle: { color: token("anomaly-wash") },
            name:
              "Unusual window · peak " +
              chartValue("correlation", anomaly.peak_value) +
              " · z-score " +
              chartValue("statistic", anomaly.z_score),
            label: { show: false },
          },
          { xAxis: Date.parse(end) },
        ]);
    }
    const events = data["events.json"].events;
    const annotateOil = !explore && pair === "brent_usd__n500" && window === 60;
    const id = pair.replace(/__(n50|n500)$/, "__$1_tri");
    const minId = "q2.rolling60_min.daily." + id + ".full";
    const maxId = "q2.rolling60_max.daily." + id + ".full";
    const title =
      (explore && filters.freq !== "daily"
        ? "Rolling correlation for "
        : "The " + window + "-day correlation of ") + pairLabel(pair);
    if (!explore && window === 60 && facts.has(minId) && facts.has(maxId)) {
      output.append(
        el(
          "p",
          "",
          "The 60-day correlation of " + pairLabel(pair) + " ranged from ",
          fact(facts, minId),
          " to ",
          fact(facts, maxId),
        ),
      );
    }
    if (!explore && window === 60) {
      const latest = data["results/q2_kpi.json"].pairs.find((row) => row.pair === pair)?.latest;
      if (latest?.fact_id)
        output.append(
          el(
            "p",
            "",
            "Latest 60-day correlation ",
            fact(facts, latest.fact_id),
            " · ",
            fact(facts, latest.fact_id, true),
          ),
        );
    }
    // Name the two featured oil events on the chart; the list still exposes every verified event.
    const narrow = (globalThis.innerWidth ?? 1440) < 700;
    const placed = events.flatMap((event, i) => {
      if (!dates.length || event.date < dates[0]! || event.date > dates.at(-1)!) return [];
      return [{ event, i }];
    });
    const buildMarks = (selected: number | null) => [
      ...anomalyMarks,
      ...placed.map(({ event, i }) => {
        const on = i === selected;
        const annotation = annotateOil ? oilAnnotations[event.event_id] : undefined;
        const featured = on || (selected === null && Boolean(annotation));
        return {
          xAxis: Date.parse(event.date),
          name: event.label + " (" + event.date + ") · " + event.category + " · " + event.source_url,
          lineStyle: {
            color: token(featured ? "accent" : "axis"),
            width: featured ? 2 : 1,
            opacity: featured ? 1 : 0.35,
            type: "solid",
          },
          label: {
            show: featured,
            formatter: narrow ? String(i + 1) : (annotation?.label ?? event.label),
            width: narrow ? 94 : 180,
            overflow: "break",
            // Labels sit above the plot so they never cover the line; the second one is raised.
            distance: annotation && event.event_id === "EV019" ? 22 : 4,
            backgroundColor: token("surface"),
            color: token("accent"),
            padding: [2, 5],
            position: "end",
            fontWeight: 600,
          },
        };
      }),
    ];
    const noteFor = (i: number) => {
      const event = events[i]!;
      return (
        event.label +
        " (" +
        event.date +
        "), " +
        event.category +
        ". Verified timing and context. Source: " +
        event.source_url +
        " (grade " +
        event.source_grade +
        (event.source_grade === "C" ? ", context" : "") +
        ")"
      );
    };
    const motion =
      typeof matchMedia !== "function" || !matchMedia("(prefers-reduced-motion: reduce)").matches;
    const base = curves.length
      ? lineOptions(dates, curves, "Correlation", "correlation", {
          correlation: true,
          zoom: true,
          time: true,
          areas,
          marks: buildMarks(selectedEvent),
        })
      : undefined;
    const options = base
      ? {
          ...base,
          // Room for the event labels above the plot.
          grid: { ...base.grid, top: 56 },
          // Only updates move (the pin highlight); the first draw is immediate.
          animation: motion,
          animationDuration: 0,
          animationDurationUpdate: motion ? 260 : 0,
          animationEasingUpdate: "cubicOut" as const,
        }
      : undefined;
    const block = renderChart(output, {
      id: "rolling-chart",
      title,
      source: path,
      caption: source(context, path, true, Boolean(holdout)),
      explore,
      sample: curves.length
        ? window + " returns per complete rolling window. Windows share observations."
        : "No estimate for this selection.",
      ...(message || !curves.length ? { message: message ?? UNAVAILABLE } : {}),
      ...(options ? { options } : {}),
      headers: lineHeaders("Date", curves),
      rows: () => lineRows(dates, curves, "correlation"),
    });
    if (anomalies.length)
      output.append(
        el(
          "p",
          "rolling-anomaly-key",
          "Amber shading and dashes mark statistically unusual windows in the full sample.",
        ),
      );
    const notes = placed.filter(({ event }) => annotateOil && oilAnnotations[event.event_id]);
    if (notes.length)
      output.append(
        chartData(
          el(
            "ul",
            "rolling-annotations",
            ...notes.map(({ event }) =>
              el(
                "li",
                "",
                el("strong", "", oilAnnotations[event.event_id]!.label),
                el("span", "", oilAnnotations[event.event_id]!.context),
              ),
            ),
          ),
          "events.json#events",
        ),
      );
    if (events.length) {
      const detail = el("div", "event-detail");
      detail.setAttribute("aria-live", "polite");
      const buttons = events.map((event, i) => {
        const node = el("button", "event-pin", el("span", "event-pin__n", String(i + 1)), " " + event.label);
        node.type = "button";
        node.dataset.eventPin = event.event_id;
        node.title = noteFor(i);
        node.setAttribute("aria-pressed", "false");
        node.addEventListener("click", () => select(selectedEvent === i ? null : i));
        return node;
      });
      const step = (delta: number) => {
        const next = selectedEvent === null ? (delta > 0 ? 0 : events.length - 1) : selectedEvent + delta;
        select((next + events.length) % events.length);
      };
      const prev = el("button", "button-quiet", "‹ Previous event");
      prev.type = "button";
      prev.addEventListener("click", () => step(-1));
      const next = el("button", "button-quiet", "Next event ›");
      next.type = "button";
      next.addEventListener("click", () => step(1));
      const select = (i: number | null) => {
        selectedEvent = i;
        for (const [k, button] of buttons.entries()) button.setAttribute("aria-pressed", String(k === i));
        if (options && curves.length)
          updateChart(block, {
            series: [{ id: "curve-0", markLine: { data: [{ yAxis: 0 }, ...buildMarks(i)] } }],
          });
        if (i === null) {
          detail.replaceChildren(
            el(
              "p",
              "event-detail__empty",
              "Select an event, or step through them, to highlight it on the chart.",
            ),
          );
          return;
        }
        const event = events[i]!;
        const inRange = placed.some((entry) => entry.i === i);
        detail.replaceChildren(
          el(
            "p",
            "event-detail__count",
            "Event " + (i + 1) + " of " + events.length + " · " + event.category,
          ),
          el("p", "event-detail__title", event.label, el("span", "event-detail__date", " " + event.date)),
          el("p", "source", noteFor(i)),
          checkSource({
            key: "events",
            title: event.label,
            event: {
              title: event.label,
              date: event.date,
              url: event.source_url,
            },
          }),
        );
        if (!inRange) detail.append(el("p", "source", "This event falls outside the selected period."));
        if (motion) {
          delete detail.dataset.refreshed;
          void detail.offsetWidth;
          detail.dataset.refreshed = "";
        }
      };
      const pins = el(
        "div",
        "events",
        el(
          "div",
          "events__head",
          el("h4", "events__title", "Events on the timeline"),
          el("div", "events__step", prev, next),
        ),
        detail,
        el("div", "event-pins", ...buttons),
      );
      depth.append(chartData(pins, "events.json#events"));
      select(selectedEvent);
    } else if (data["events.json"]._meta.placeholder)
      output.append(el("p", "source", "Pending: events are produced after event verification."));
    if (anomalies.length)
      depth.append(
        chartData(
          disclosure(
            "Unusual windows",
            table(
              "Unusual windows",
              ["Window", "Peak date", "Peak correlation", "z-score"],
              anomalies.map((row) => [
                row.anomaly_id,
                row.peak_date,
                chartValue("correlation", row.peak_value),
                chartValue("statistic", row.z_score),
              ]),
            ),
          ),
          "results/q2_anomalies.json#anomalies",
        ),
      );
    if (!dates.length || (explore && !selection.frame)) return;
    const returns = data["returns_daily.json"];
    const rowDefs = [
      ["Crude trend", "regime_oil_trend", "Rising", "Falling"],
      ["Rupee trend", "regime_fx_trend", "Weakening", "Strengthening"],
      ["Volatility", "regime_vol", "High", "Low"],
    ] as const;
    const ribbon = chartData(el("div", "regime-ribbon"), "returns_daily.json#columns");
    for (const [label, column, high, low] of rowDefs) {
      const points = el("span", "ribbon-points");
      let first: string | null = null,
        last: string | null = null,
        state: number | null = null,
        count = 0;
      const appendRun = () => {
        if (!count) return;
        const seg = el("i", state === 1 ? "ribbon-high" : state === null ? "ribbon-empty" : "ribbon-low");
        seg.title =
          first + " to " + last + " · " + (state === 1 ? high : state === null ? "Unavailable" : low);
        seg.style.flexGrow = String(count);
        points.append(seg);
      };
      for (const [i, date] of returns.dates.entries()) {
        if (date < dates[0]! || date > dates.at(-1)!) continue;
        const value = returns.columns[column][i] ?? null;
        if (value !== state || !count) {
          appendRun();
          first = date;
          state = value;
          count = 0;
        }
        last = date;
        count++;
      }
      appendRun();
      ribbon.append(el("div", "ribbon-row", el("span", "", label), points));
    }
    depth.append(ribbon);
    if (message && !curves.length && !output.querySelector("[data-insufficient]"))
      output.append(insufficient(message));
  }
  draw();
  return view.node;
}
