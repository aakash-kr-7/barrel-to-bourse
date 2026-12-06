import { chartData, el, fact, factPart } from "../components/dom";
import { interval as glyph } from "../components/interval";
import type { Facts } from "../format/facts";
import { FX_LABEL, seriesLabels } from "../state/selection";
import type { DataBundle } from "../types/contract";
import { interval, publishers, svg } from "./market";

export function rollingTile(data: DataBundle, facts: Facts) {
  const { dates, series } = data["results/q2_rolling.json"];
  const anomalies = data["results/q2_anomalies.json"].anomalies;
  const events = data["events.json"].events;
  const selected = [
    ["EV013", "The emergency rate cut fell within a stretch of unusually positive oil–equity correlations."],
    [
      "EV019",
      "The invasion coincided with a large Brent move while the rolling oil–equity correlation was near zero.",
    ],
  ] as const;
  const width = 960,
    height = 230,
    margin = 22;
  const first = Date.parse(dates[0] ?? ""),
    last = Date.parse(dates.at(-1) ?? "");
  const x = (time: number) => margin + ((time - first) * (width - 2 * margin)) / Math.max(1, last - first);
  const y = (r: number) => height / 2 - r * (height / 2 - margin);
  const plot = svg("svg", {
    viewBox: "0 0 960 230",
    class: "pv-rolling",
    preserveAspectRatio: "none",
    role: "img",
    "aria-label":
      "Rolling Nifty 500 correlations by date. Brent and " + FX_LABEL + ". Unusual oil windows shaded.",
  });
  for (const anomaly of anomalies.filter((row) => row.pair === "brent_usd__n500" && row.window === 60)) {
    const start = Math.max(Date.parse(anomaly.start), first),
      end = Math.min(Date.parse(anomaly.end), last);
    if (start <= end)
      plot.append(
        svg("rect", {
          x: x(start) - 2,
          y: margin,
          width: Math.max(4, x(end) - x(start) + 4),
          height: height - 2 * margin,
          class: "pv-window",
        }),
      );
  }
  const ticks = el("div", "pv-years");
  for (let year = new Date(first).getUTCFullYear(); year <= new Date(last).getUTCFullYear(); year++) {
    const time = Date.UTC(year, 0, 1);
    if (time < first || time > last) continue;
    const label = el("span", year % 2 ? "pv-year--alternate" : "", String(year));
    label.style.setProperty("--time-x", (100 * x(time)) / width + "%");
    ticks.append(label);
    plot.append(
      svg("line", {
        x1: x(time),
        x2: x(time),
        y1: margin,
        y2: height - margin,
        class: "pv-gridline pv-calendar",
      }),
    );
  }
  for (const r of [-1, -0.5, 0, 0.5, 1]) {
    plot.append(
      svg("line", {
        x1: margin,
        x2: width - margin,
        y1: y(r),
        y2: y(r),
        class: r ? "pv-gridline" : "pv-zero",
      }),
    );
  }
  const lines = [
    ["brent_usd__n500", "Brent (USD)", "brent-usd"],
    ["usdinr__n500", FX_LABEL, "usdinr"],
  ] as const;
  for (const [pair, , colour] of lines) {
    const row = series.find((entry) => entry.pair === pair && entry.window === 60);
    if (!row) continue;
    let pen = false;
    let path = "";
    row.rho.forEach((r, i) => {
      if (r === null) {
        pen = false;
        return;
      }
      path += (pen ? "L" : "M") + x(Date.parse(dates[i]!)).toFixed(1) + " " + y(r).toFixed(1);
      pen = true;
    });
    const line = svg("path", {
      d: path,
      class: colour === "usdinr" ? "pv-trace pv-trace--dashed" : "pv-trace",
    });
    line.style.setProperty("--series", "var(--s-" + colour + ")");
    plot.append(line);
  }
  const annotations = el("ul", "pv-events");
  const markerLayer = el("div", "pv-pin-layer");
  markerLayer.setAttribute("aria-hidden", "true");
  for (const [i, [id, explanation]] of selected.entries()) {
    const event = events.find((row) => row.event_id === id);
    if (!event) continue;
    const time = Date.parse(event.date);
    if (time < first || time > last) continue;
    plot.append(svg("line", { x1: x(time), x2: x(time), y1: margin, y2: height - margin, class: "pv-pin" }));
    const marker = el("span", "pv-event-number", String(i + 1));
    marker.style.setProperty("--time-x", (100 * x(time)) / width + "%");
    markerLayer.append(marker);
    annotations.append(
      el(
        "li",
        "",
        el("span", "pv-event-number", String(i + 1)),
        el(
          "div",
          "",
          el("strong", "", event.date, " · ", event.label),
          el("span", "pv-event-context", explanation),
        ),
      ),
    );
  }
  return el(
    "div",
    "pv-stack",
    el(
      "p",
      "",
      "USD/INR and the Nifty 500 moved in opposite directions in ",
      fact(facts, "kpi.corr60.shareneg.usdinr__n500_tri"),
      " of windows. Brent alternated between moving with and against the index.",
    ),
    el(
      "div",
      "pv-inline",
      ...lines.map(([, label, colour]) => {
        const swatch = el("span", "pv-series", label);
        swatch.style.setProperty("--series", "var(--s-" + colour + ")");
        return swatch;
      }),
    ),
    el(
      "div",
      "pv-rolling-wrap",
      chartData(
        el("div", "pv-y-axis", el("span", "", "+1"), el("span", "", "0"), el("span", "", "−1")),
        "results/q2_rolling.json#series",
      ),
      el(
        "div",
        "pv-rolling-body",
        el("div", "pv-rolling-plot", plot, chartData(markerLayer, "events.json#events")),
        ticks,
      ),
    ),
    el(
      "p",
      "pv-muted",
      "60-day correlation with Nifty 500. Shading marks unusual oil windows. Vertical lines mark dated events.",
    ),
    chartData(annotations, "events.json#events"),
    publishers(),
  );
}

export function timingTile(data: DataBundle, facts: Facts) {
  const curves = data["results/q3_leadlag.json"].curves.filter(
    (c) => c.y === "n500" && c.freq === "daily" && c.y_return === "close_to_close" && c.x !== "brent_inr",
  );
  const rows = curves.flatMap((curve) =>
    [0, 1].flatMap((lag) => {
      const id = curve.fact_ids[String(lag)];
      if (!id || !facts.has(id)) return [];
      const entry = facts.get(id);
      return [{ id, entry, lag, label: seriesLabels[curve.x] }];
    }),
  );
  const max = Math.max(
    0.1,
    ...rows.flatMap(({ entry }) => [Math.abs(entry.ci_low ?? 0), Math.abs(entry.ci_high ?? 0)]),
  );
  const comparison = el(
    "table",
    "data-table pv-timing",
    el("caption", "", "Daily correlation with Nifty 500"),
    el(
      "thead",
      "",
      el(
        "tr",
        "",
        ...["Timing", "Estimate and 95% interval"].map((label) => {
          const th = el("th", "", label);
          th.scope = "col";
          return th;
        }),
      ),
    ),
    el(
      "tbody",
      "",
      ...rows.map(({ id, entry, lag, label }) => {
        const heading = el(
          "th",
          "",
          label,
          el("small", "", lag === 0 ? "Same day" : "Equity return next trading day"),
        );
        heading.scope = "row";
        return el(
          "tr",
          "",
          heading,
          el(
            "td",
            "",
            fact(facts, id),
            " · ",
            interval(facts, id),
            el("small", "", "n = ", factPart(facts, id, "n")),
            entry.ci_low != null && entry.ci_high != null && typeof entry.value === "number"
              ? glyph(entry.ci_low, entry.ci_high, entry.value, { min: -max, max })
              : null,
          ),
        );
      }),
    ),
  );
  return el(
    "div",
    "pv-stack",
    comparison,
    el(
      "p",
      "",
      "The rupee’s largest link was on the same date. Neither factor’s next-day correlation cleared the threshold used when comparing all timings together.",
    ),
    el(
      "p",
      "pv-muted",
      "The marked Brent comparisons in Detailed analysis put equities first by about three trading weeks. Different market closing times limit what the dates can tell us about information available to traders.",
    ),
    publishers(),
  );
}
