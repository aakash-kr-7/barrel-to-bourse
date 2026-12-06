import { fxLabel } from "../format/fx";
import { init, use, type EChartsCoreOption } from "echarts/core";
import { BarChart, CustomChart, HeatmapChart, LineChart, ScatterChart } from "echarts/charts";
import {
  AriaComponent,
  DataZoomSliderComponent,
  GridComponent,
  MarkAreaComponent,
  MarkLineComponent,
  TooltipComponent,
  VisualMapPiecewiseComponent,
} from "echarts/components";
import { SVGRenderer } from "echarts/renderers";
import { chartData, disclosure, el, errorBox, insufficient, table, type Child } from "../components/dom";
import { chartTheme } from "./theme";
import { checkSource } from "../components/evidence";

use([
  BarChart,
  CustomChart,
  HeatmapChart,
  LineChart,
  ScatterChart,
  AriaComponent,
  DataZoomSliderComponent,
  GridComponent,
  MarkAreaComponent,
  MarkLineComponent,
  TooltipComponent,
  VisualMapPiecewiseComponent,
  SVGRenderer,
]);

const mounts = new WeakMap<
  HTMLElement,
  {
    dispose: () => void;
    ensure: () => void;
    resize: () => void;
    update: (partial: EChartsCoreOption) => void;
    option: EChartsCoreOption;
  }
>();

export interface ChartSpec {
  id: string;
  title: string;
  source: string;
  titleValue?: Node;
  caption: string;
  options?: EChartsCoreOption;
  message?: string;
  headers?: string[];
  rows?: () => Child[][];
  explore?: boolean;
  sample?: string;
  compact?: boolean;
  /** Plot height in px when the default is too short for the rows (P12 QA, FIX-LOOP-004). */
  height?: number;
}

export function renderChart(parent: HTMLElement, spec: ChartSpec): HTMLElement {
  const block = el("article", "chart");
  block.id = spec.id;
  const title = fxLabel(spec.title);
  const followedBy = /^(heatmap-chart|rolling-chart|leadlag-chart)$/.test(spec.id)
    ? "Date, frequency, crude and index, where applicable"
    : /^(spread-rolling-|q5-rolling)/.test(spec.id)
      ? "Selected dates"
      : /^(regime-|q5-coefficients)/.test(spec.id)
        ? "Selected index or available frequency; estimates remain signed off"
        : null;
  const explorable = spec.explore || followedBy !== null;
  const label = explorable ? "Follows filters" : "Fixed result";
  const icon = el("span", "detail-scope", explorable ? "↔" : "▣");
  icon.title = followedBy ? label + " · " + followedBy : label;
  icon.setAttribute("role", "img");
  icon.setAttribute("aria-label", icon.title);
  block.append(
    el("h3", "", icon, title, spec.titleValue ? el("span", "", " (", spec.titleValue, ")") : null),
    el(
      "div",
      "chart-evidence",
      el(
        "span",
        "scope-label",
        spec.explore
          ? "Updated by filters"
          : followedBy
            ? "Study view · filters available"
            : "Fixed study result",
      ),
      checkSource({
        path: spec.source,
        title,
        filtered: spec.explore,
        headers: spec.headers,
        rows: spec.rows,
        sample: spec.sample,
      }),
    ),
  );
  if (spec.message) block.append(chartData(insufficient(spec.message), spec.source, spec.explore));
  if (spec.options) {
    const plot = chartData(
      el("div", spec.compact ? "plot plot--compact" : "plot"),
      spec.source,
      spec.explore,
    );
    if (spec.height) plot.style.height = spec.height + "px";
    plot.setAttribute("role", "img");
    plot.setAttribute("aria-label", title);
    block.append(plot);
    const details = chartData(disclosure("Show data table"), spec.source, spec.explore);
    const alternative = el("div", "table-scroll");
    alternative.id = spec.id + "-table";
    details.append(alternative);
    details.addEventListener("toggle", () => {
      details.firstElementChild?.setAttribute("aria-expanded", String(details.open));
      if (details.open && !alternative.children.length) {
        try {
          const dataTable = table(title, spec.headers ?? [], spec.rows?.() ?? []);
          alternative.append(dataTable);
        } catch (error) {
          alternative.append(errorBox(error));
        }
      }
    });
    details.firstElementChild?.setAttribute("aria-expanded", "false");
    details.firstElementChild?.setAttribute("aria-controls", spec.id + "-table");
    block.append(details);
    const option = {
      animation: false,
      aria: { enabled: true, label: { description: title } },
      ...spec.options,
    };
    let chart: ReturnType<typeof init> | undefined;
    let ro: ResizeObserver | undefined;
    let io: IntersectionObserver | undefined;
    let disposed = false;
    let failed = false;
    const ensure = () => {
      if (chart || disposed || failed || !plot.isConnected || !plot.clientWidth) return;
      io?.disconnect();
      try {
        chart = init(plot, chartTheme(), { renderer: "svg", useDirtyRect: false });
        chart.setOption(option);
        if (typeof ResizeObserver !== "undefined") {
          ro = new ResizeObserver(() => chart?.resize());
          ro.observe(plot);
        }
      } catch (error) {
        failed = true;
        chart?.dispose();
        chart = undefined;
        plot.replaceWith(errorBox(error));
      }
    };
    mounts.set(block, {
      ensure,
      option,
      resize: () => chart?.resize(),
      update: (partial) => chart?.setOption(partial),
      dispose: () => {
        disposed = true;
        io?.disconnect();
        ro?.disconnect();
        chart?.dispose();
      },
    });
    if (typeof IntersectionObserver !== "undefined") {
      io = new IntersectionObserver(
        (entries) => {
          if (entries.some((entry) => entry.isIntersecting)) ensure();
        },
        { rootMargin: "100% 0px" },
      );
      io.observe(plot);
    } else queueMicrotask(ensure);
  }
  block.append(el("p", "source", spec.caption));
  parent.append(block);
  return block;
}

/** Merge a partial option into a drawn chart, for example to emphasise one event pin. */
export function updateChart(block: HTMLElement, partial: EChartsCoreOption): void {
  mounts.get(block)?.update(partial);
}

export function disposeCharts(root: ParentNode): void {
  for (const node of root.querySelectorAll<HTMLElement>(".chart")) {
    mounts.get(node)?.dispose();
    mounts.delete(node);
  }
}

export function prepareCharts(root: ParentNode): void {
  for (const node of root.querySelectorAll<HTMLElement>(".chart")) {
    mounts.get(node)?.ensure();
    mounts.get(node)?.resize();
  }
}

export function chartOptions(root: ParentNode): EChartsCoreOption[] {
  return Array.from(root.querySelectorAll<HTMLElement>(".chart")).flatMap((node) => {
    const mount = mounts.get(node);
    return mount ? [mount.option] : [];
  });
}
