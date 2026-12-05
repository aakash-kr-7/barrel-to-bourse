import { chartData, el, fact, factPart, table } from "../components/dom";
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
  const x = (i: number) => margin + (i * (width - 2 * margin)) / Math.max(1, dates.length - 1);
  const y = (r: number) => height / 2 - r * (height / 2 - margin);
  const at = (date: string) => dates.findIndex((d) => d >= date);
  const plot = svg("svg", {
    viewBox: "0 0 960 230",
    class: "pv-rolling",
    preserveAspectRatio: "none",
    role: "img",
    "aria-label": "Rolling Nifty 500 correlations. Brent and currency. Unusual oil windows shaded.",
  });
  for (const anomaly of anomalies.filter((row) => row.pair === "brent_usd__n500" && row.window === 60)) {
    const start = at(anomaly.start),
      end = at(anomaly.end);
    if (start >= 0 && end >= 0)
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
      path += (pen ? "L" : "M") + x(i).toFixed(1) + " " + y(r).toFixed(1);
      pen = true;
    });
    const line = svg("path", { d: path, class: "pv-trace" });
    line.style.setProperty("--series", "var(--s-" + colour + ")");
    plot.append(line);
  }
  const annotations = el("ul", "pv-events");
  for (const [id, explanation] of selected) {
    const event = events.find((row) => row.event_id === id);
    if (!event) continue;
    const i = at(event.date);
    if (i < 0) continue;
    plot.append(svg("line", { x1: x(i), x2: x(i), y1: margin, y2: height - margin, class: "pv-pin" }));
    annotations.append(
      el("li", "", el("strong", "", event.date.slice(0, 4), " · ", event.label), el("span", "", explanation)),
    );
  }
  const ticks = el(
    "div",
    "pv-years",
    ...[0, 0.25, 0.5, 0.75, 1].map((p) =>
      el("span", "", dates[Math.round(p * (dates.length - 1))]?.slice(0, 4) ?? ""),
    ),
  );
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
      el("div", "pv-rolling-body", plot, ticks),
    ),
    el(
      "p",
      "pv-muted",
      "60-day correlation with Nifty 500. Shading marks unusual oil windows. Vertical lines mark dated events.",
    ),
    annotations,
    publishers(),
  );
}

export function timingTile(data: DataBundle, facts: Facts) {
  const curves = data["results/q3_leadlag.json"].curves.filter(
    (c) => c.y === "n500" && c.freq === "daily" && c.y_return === "close_to_close" && c.x !== "brent_inr",
  );
  const limit = Math.max(0.35, ...curves.flatMap((c) => c.rho.map((r) => Math.abs(r ?? 0))));
  const y = (r: number) => 82 - (r * 70) / limit;
  const x = (i: number) => 8 + i * 7.6;
  const plots = curves.map((curve) => {
    const label = seriesLabels[curve.x];
    const plot = svg("svg", {
      viewBox: "0 0 325 175",
      class: "pv-lags",
      role: "img",
      "aria-label":
        label + ": daily correlation with Nifty 500. Shaded band is the threshold for all lags together.",
    });
    plot.append(
      svg("rect", {
        x: 3,
        y: y(curve.maxstat_band),
        width: 316,
        height: y(-curve.maxstat_band) - y(curve.maxstat_band),
        class: "pv-window",
      }),
      svg("line", { x1: 3, x2: 319, y1: y(0), y2: y(0), class: "pv-zero" }),
    );
    curve.k.forEach((k, i) => {
      const r = curve.rho[i];
      if (r == null) return;
      const className =
        k === 0 || k === 1
          ? "pv-lag-selected"
          : curve.x === "brent_usd" && (k === -14 || k === -15)
            ? "pv-lag-negative"
            : "pv-lag-bar";
      plot.append(svg("line", { x1: x(i), x2: x(i), y1: y(0), y2: y(r), class: className }));
    });
    for (const [k, alignment] of [
      [-20, "start"],
      [0, "middle"],
      [20, "end"],
    ] as const) {
      const index = curve.k.indexOf(k);
      if (index >= 0)
        plot.append(
          svg(
            "text",
            { x: x(index), y: 170, "text-anchor": alignment, class: "pv-lag-tick" },
            document.createTextNode("lag " + (k > 0 ? "+" : "") + String(k)),
          ),
        );
    }
    const stats = table(
      label,
      ["Lag", "Correlation", "Confidence interval"],
      [0, 1].map((k) => {
        const id = curve.fact_ids[String(k)] ?? null;
        return [
          k === 0 ? "Same day" : "Factor a day earlier",
          fact(facts, id),
          el(
            "span",
            "",
            interval(facts, id),
            id && facts.get(id).n !== null ? el("small", "", "n = ", factPart(facts, id, "n")) : null,
          ),
        ];
      }),
    );
    return el("div", "pv-lag-panel", el("h3", "", label), plot, stats);
  });
  return el(
    "div",
    "pv-stack",
    el("div", "pv-paired", ...plots),
    el(
      "p",
      "",
      "The rupee’s largest link is on the same date. At lag +1, both factors are inside the shaded band that tests all lags together.",
    ),
    el(
      "p",
      "pv-muted",
      "The tall orange Brent bars at k = −14 and k = −15 put equity returns first. They do not show crude leading the Nifty. Market closing times differ, so the date-based bars alone cannot establish what a trader knew.",
    ),
    publishers(),
  );
}
