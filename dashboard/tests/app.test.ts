// @vitest-environment jsdom
import { afterEach, expect, test, vi } from "vitest";
import { disposeCharts, prepareCharts, renderChart } from "../src/charts/base";
import { mountApp } from "../src/components/app";
import { defaultFilters, isExplore, EXPLORE_LABEL } from "../src/state/mode";
import type { DataBundle } from "../src/types/contract";
import { load } from "./load";
import manifest from "../schema/files.json";

function fixture(): DataBundle {
  return Object.fromEntries(
    Object.keys(manifest.files).map((key) => [key, manifest.optional.includes(key) ? null : load(key)]),
  ) as unknown as DataBundle;
}

afterEach(() => {
  disposeCharts(document.body);
  document.body.replaceChildren();
  window.history.replaceState(null, "", location.pathname);
  delete document.documentElement.dataset.theme;
  localStorage.clear();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

test("opens one chapter at a time and gives the dictionary its own view", () => {
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
  mountApp(document.body, fixture()).prepare();
  const visible = () =>
    [...document.querySelectorAll(".section-slot:not([hidden])")].map(
      (node) => (node as HTMLElement).dataset.slot,
    );
  expect(visible()).toEqual(["headline"]);
  document.querySelector<HTMLAnchorElement>('.rail a[href="#audit"]')!.click();
  document.querySelector<HTMLAnchorElement>('#audit a[href="#dictionary"]')!.click();
  expect(visible()).toEqual(["dictionary"]);
  expect(location.hash).toBe("#dictionary");
  expect(document.activeElement?.id).toBe("dictionary-title");
  expect(document.querySelector("#dictionary-query")).not.toBeNull();
  document.querySelector<HTMLButtonElement>(".theme-toggle")!.click();
  expect(document.documentElement.dataset.theme).toBe("dark");
  expect(visible()).toEqual(["dictionary"]);
});

test("only date and frequency changes enter explore", () => {
  const defaults = defaultFilters("2016-04-01", "2026-11-27");
  expect(isExplore({ ...defaults, crude: "inr", index: "n500" }, defaults)).toBe(false);
  expect(isExplore({ ...defaults, freq: "weekly" }, defaults)).toBe(true);
  expect(isExplore({ ...defaults, start: "2022-01-01" }, defaults)).toBe(true);
});

test("mode and hash reset while the headline and commentary remain frozen", async () => {
  vi.stubGlobal("requestIdleCallback", vi.fn());
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
  const fn = mountApp(document.body, fixture());
  fn.prepare();
  const headline = fn.headlineText();
  const commentary = document.querySelector("#commentary");
  const before = commentary?.textContent;
  const preset = document.querySelector<HTMLSelectElement>("#preset")!;
  preset.value = "russia_ukraine_2022";
  preset.dispatchEvent(new Event("change"));
  expect(fn.mode()).toBe("explore");
  expect(document.querySelector<HTMLElement>(".explore-bar")?.hidden).toBe(false);
  expect(document.querySelector(".explore-bar > span")?.textContent).toBe(EXPLORE_LABEL);
  expect(location.hash).toContain("russia_ukraine_2022");
  expect(fn.headlineText()).toBe(headline);
  expect(document.querySelector("#commentary")).toBe(commentary);
  expect(commentary?.textContent).toBe(before);
  await fn.setFilters({ start: "2022-01-03", end: "2022-01-03" });
  expect(document.querySelector("#heatmap [data-insufficient]")?.textContent).toMatch(/Not enough data/);
  document.querySelector<HTMLButtonElement>("#reset")?.click();
  expect(fn.mode()).toBe("signed-off");
  expect(document.querySelector<HTMLElement>(".explore-bar")?.hidden).toBe(true);
  expect(location.hash).toBe("");
});

test("shows all decision placeholders when the holdout exports are pending", () => {
  vi.stubGlobal("requestIdleCallback", vi.fn());
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
  const bundle = fixture();
  for (const name of ["shock", "hedge", "model", "replay"] as const)
    bundle[`results/decision_${name}.json`].status = "pending";
  bundle["narrative.json"].headline.action = "PENDING";
  const fn = mountApp(document.body, bundle);
  fn.prepare();
  expect(fn.headlineText()).toContain("Headline pending");
  expect(document.querySelector("#headline .interval-glyph")).toBeNull();
  expect([...document.querySelectorAll("#decisions article h3")].map((node) => node.textContent)).toEqual([
    "Shock study",
    "Hedge test",
    "Downside model",
    "Decision replay",
  ]);
});

test("chart wrapper disposes the SVG and both observers", () => {
  const resize = vi.fn(),
    intersection = vi.fn();
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      observe() {}
      disconnect = intersection;
    },
  );
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      disconnect = resize;
    },
  );
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    measureText: (value: string) => ({ width: value.length * 7 }),
  } as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(480);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(240);
  const wrapper = renderChart(document.body, {
    id: "chart-test",
    title: "Chart test",
    source: "results/test.json",
    caption: "Source: fixture",
    options: {
      xAxis: { type: "category", data: ["a"] },
      yAxis: { type: "value" },
      series: [{ type: "bar", data: [1] }],
    },
    rows: () => [["a", "1"]],
  });
  prepareCharts(document.body);
  expect(wrapper.querySelector("svg")).not.toBeNull();
  disposeCharts(document.body);
  expect(wrapper.querySelector("svg")).toBeNull();
  expect(resize).toHaveBeenCalledOnce();
  expect(intersection).toHaveBeenCalled();
});

test("story view switches on and off and shows only registered fact text", async () => {
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
  vi.stubGlobal("scrollTo", () => {});
  const data = fixture();
  mountApp(document.body, data);
  const [present, detailed] = [...document.querySelectorAll<HTMLButtonElement>(".view-switch button")];
  expect(present!.textContent).toBe("Dashboard");
  expect(present!.getAttribute("aria-pressed")).toBe("true");
  present!.click();
  const view = document.querySelector<HTMLElement>(".pv")!;
  expect(view.hidden).toBe(false);
  expect(document.documentElement.dataset.view).toBe("story");
  expect(location.hash).toBe("#dashboard");
  const { Facts, formatCI, readingDisplay } = await import("../src/format/facts");
  const facts = new Facts(data["facts.json"]);
  const spans = [...view.querySelectorAll<HTMLElement>("[data-fact-id]")];
  expect(spans.length).toBeGreaterThan(0);
  for (const span of spans) {
    const id = span.dataset.factId!;
    const part = span.dataset.factPart;
    const shown = part === "ci" ? span.textContent!.replace(/^95% CI /, "") : span.textContent;
    const expected =
      part === "ci"
        ? formatCI(facts.get(id))
        : part
          ? facts.partDisplay(id, part)
          : readingDisplay(facts.display(id));
    expect(shown, id).toBe(expected);
  }
  detailed!.click();
  expect(view.hidden).toBe(true);
  expect(document.documentElement.dataset.view).toBe("detailed");
});
