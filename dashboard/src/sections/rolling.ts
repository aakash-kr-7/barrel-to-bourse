import { disposeCharts, renderChart, updateChart } from "../charts/base";
import { lineHeaders, lineOptions, lineRows, type Curve } from "../charts/options";
import { seriesColour, token } from "../charts/theme";
import { chartData, disclosure, el, fact, insufficient, table } from "../components/dom";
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

export function renderRolling(context: Context): HTMLElement {
  const { data, facts, filters, explore, selection } = context;
  const view = section(
    "rolling",
    "Has the relationship changed over time?",
    "The correlation measured over the previous 60 (or 180) trading days, recalculated every day since 2016.",
    "Each point is the correlation over the previous 60 trading days. The shaded band is its 95% interval; where it crosses zero the link is not distinguishable from none. Amber areas are statistically unusual stretches found by a rule fixed in advance. Pins mark verified events coincident with the highlighted periods.",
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
  const windowSelect = choose(
    "rolling-window",
    "Window",
    ["60", "180"],
    { "60": "60 sessions", "180": "180 sessions" },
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
  view.body.append(
    chartData(
      el("div", "local-controls", windowSelect.label, pairSelect.label, explore ? shock : null),
      "results/q2_rolling.json#series",
    ),
  );
  if (explore) view.body.append(el("p", "source", SHOCK_NOTE));
  view.body.append(output);
  function draw() {
    disposeCharts(output);
    output.replaceChildren();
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
        { name: "Holdout", xAxis: holdout, itemStyle: { color: token("holdout-wash") } },
        { xAxis: dates.at(-1) },
      ]);
    const anomalies = data["results/q2_anomalies.json"].anomalies.filter(
      (row) => pairs.includes(row.pair) && row.window === window,
    );
    for (const anomaly of anomalies) {
      const start = dates.find((date) => date >= anomaly.start),
        end = dates
          .slice()
          .reverse()
          .find((date) => date <= anomaly.end);
      if (start && end && start <= end)
        areas.push([
          {
            xAxis: start,
            itemStyle: { color: token("anomaly-wash") },
            name:
              "Unusual window · peak " +
              chartValue("correlation", anomaly.peak_value) +
              " · z-score " +
              chartValue("statistic", anomaly.z_score),
            // At the bottom, so the label never sits under the event pin numbers (P12 QA).
            label: { formatter: "Unusual window", position: "insideBottom" },
          },
          { xAxis: end },
        ]);
    }
    const events = data["events.json"].events;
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
          "The 60-day correlation of " + pairLabel(pair) + " has ranged from ",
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
            "Latest 60-session correlation ",
            fact(facts, latest.fact_id),
            " · ",
            fact(facts, latest.fact_id, true),
          ),
        );
    }
    // Pin numbers a few sessions apart collide (FIX-LOOP-003). Stagger close pins over
    // three rows; on narrow screens show hairlines only, since the list below names each pin.
    const narrow = (globalThis.innerWidth ?? 1440) < 700;
    let eventsBlock: HTMLElement | null = null;
    const rowEnds: number[] = [-Infinity, -Infinity, -Infinity];
    const gap = Math.max(1, Math.round(dates.length * 0.025));
    const placed = events.flatMap((event, i) => {
      if (!dates.length || event.date < dates[0]! || event.date > dates.at(-1)!) return [];
      const nearest = dates.find((date) => date >= event.date);
      const at = nearest ? dates.indexOf(nearest) : 0;
      let level = rowEnds.findIndex((end) => at - end >= gap);
      if (level < 0) level = rowEnds.indexOf(Math.min(...rowEnds));
      rowEnds[level] = at;
      return [{ event, i, nearest, level }];
    });
    // The selected pin is drawn in the accent colour and always labelled (D-131).
    const buildMarks = (selected: number | null) =>
      placed.map(({ event, i, nearest, level }) => {
        const on = i === selected;
        return {
          xAxis: nearest,
          name: event.label + " (" + event.date + ") · " + event.category + " · " + event.source_url,
          lineStyle: { color: token(on ? "accent" : "axis"), width: on ? 2 : 1, type: "solid" },
          label: {
            show: on || !narrow,
            formatter: String(i + 1),
            distance: level === 0 ? 5 : -6 - 20 * level,
            backgroundColor: token(on ? "accent" : "surface"),
            color: on ? token("surface") : token("ink"),
            borderColor: token(on ? "accent" : "axis"),
            borderWidth: 1,
            borderRadius: 8,
            padding: [2, 4],
            position: "end",
            fontWeight: on ? 600 : 400,
          },
        };
      });
    const noteFor = (i: number) => {
      const event = events[i]!;
      return (
        event.label +
        " (" +
        event.date +
        "), " +
        event.category +
        ". Coincident with this period; no causal inference. Source: " +
        event.source_url +
        " (grade " +
        event.source_grade +
        (event.source_grade === "C" ? ", context" : "") +
        ")"
      );
    };
    const motion =
      typeof matchMedia !== "function" || !matchMedia("(prefers-reduced-motion: reduce)").matches;
    const options = curves.length
      ? {
          ...lineOptions(dates, curves, "Correlation", "correlation", {
            correlation: true,
            zoom: true,
            areas,
            marks: buildMarks(selectedEvent),
          }),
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
      ...(message || !curves.length ? { message: message ?? UNAVAILABLE } : {}),
      ...(options ? { options } : {}),
      headers: lineHeaders("Date", curves),
      rows: () => lineRows(dates, curves, "correlation"),
    });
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
      eventsBlock = chartData(pins, "events.json#events");
      output.append(eventsBlock);
      select(selectedEvent);
    } else if (data["events.json"]._meta.placeholder)
      output.append(el("p", "source", "Pending: events are produced after event verification."));
    if (anomalies.length)
      output.append(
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
    output.append(ribbon);
    // Keep the ribbon directly under the chart's time axis; the events panel follows it.
    if (eventsBlock) output.append(eventsBlock);
    if (message && !curves.length && !output.querySelector("[data-insufficient]"))
      output.append(insufficient(message));
  }
  draw();
  return view.node;
}
