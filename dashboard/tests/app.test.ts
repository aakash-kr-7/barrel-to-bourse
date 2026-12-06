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

function host() {
  return document.body.appendChild(document.createElement("div"));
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

test("keeps the overview and every chapter mounted while navigating", () => {
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
  mountApp(host(), fixture()).prepare();
  const visible = () =>
    [...document.querySelectorAll(".section-slot:not([hidden])")].map(
      (node) => (node as HTMLElement).dataset.slot,
    );
  const sections = visible();
  expect(sections).toEqual([
    "metrics",
    "headline",
    "heatmap",
    "rolling",
    "leadlag",
    "spread",
    "rupees",
    "regimes",
    "decisions",
    "commentary",
    "compile",
    "ai",
    "audit",
    "dictionary",
  ]);
  expect(document.querySelector('main > [data-view="overview"] > #dashboard')).not.toBeNull();
  expect(document.querySelectorAll("main")).toHaveLength(1);
  const ids = [...document.querySelectorAll("[id]")].map((node) => node.id);
  expect(ids).toEqual([...new Set(ids)]);
  document.querySelector<HTMLAnchorElement>('.rail a[href="#audit"]')!.click();
  document.querySelector<HTMLAnchorElement>('#audit a[href="#dictionary"]')!.click();
  expect(visible()).toEqual(sections);
  expect(location.hash).toBe("#dictionary");
  expect(document.activeElement?.id).toBe("dictionary-title");
  expect(document.querySelector("#dictionary-query")).not.toBeNull();
  document.querySelector<HTMLButtonElement>(".theme-toggle")!.click();
  expect(document.documentElement.dataset.theme).toBe("dark");
  expect(visible()).toEqual(sections);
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
  const fn = mountApp(host(), fixture(), "#headline");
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
  expect(document.querySelector(".explore-bar__status")?.textContent).toContain("fixed");
  const jumps = [...document.querySelectorAll<HTMLAnchorElement>(".explore-bar__jump")].map(
    (a) => a.textContent,
  );
  expect(jumps).toEqual(["Q1", "Q2", "Q3", "Q4", "Q5", "Market snapshot"]);
  expect(document.querySelector('.rail__link[data-target="heatmap"]')?.getAttribute("data-updated")).toBe(
    "true",
  );
  expect(location.hash).toContain("russia_ukraine_2022");
  expect(fn.headlineText()).toBe(headline);
  expect(document.querySelector("#commentary")).toBe(commentary);
  expect(commentary?.textContent).toBe(before);

  const infoBtn = document.querySelector<HTMLButtonElement>(
    '.lens__mode .info-pill[aria-label="What is signed-off mode?"]',
  )!;
  const infoPanel = document.querySelector<HTMLElement>("#mode-info-panel")!;
  expect(infoPanel.hidden).toBe(true);
  infoBtn.click();
  expect(infoPanel.hidden).toBe(false);
  expect(infoPanel.textContent).toContain("Signed-off mode");
  expect(infoBtn.getAttribute("aria-expanded")).toBe("true");
  document.querySelector<HTMLButtonElement>(".mode-info__close")!.click();
  expect(infoPanel.hidden).toBe(true);

  document.querySelector<HTMLAnchorElement>('.explore-bar__jump[href*="heatmap"]')!.click();
  expect(document.querySelector(".explore-bar__status")?.textContent).toContain("updated below");
  expect(document.querySelector("#heatmap .detail-answer")?.textContent).toContain("Full-study answer");
  expect(document.querySelector("#heatmap-frequency")).toBeNull();
  expect(document.querySelector("#heatmap-crude")).toBeNull();

  await fn.setFilters({ start: "2022-01-03", end: "2022-01-03" });
  expect(document.querySelector("#heatmap [data-insufficient]")?.textContent).toMatch(/Not enough data/);
  document.querySelector<HTMLButtonElement>("#reset")?.click();
  expect(fn.mode()).toBe("signed-off");
  expect(document.querySelector<HTMLElement>(".explore-bar")?.hidden).toBe(true);
  expect(
    document.querySelector('.rail__link[data-target="heatmap"]')?.getAttribute("data-updated"),
  ).toBeNull();
  expect(location.hash).toBe("#heatmap");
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
  const fn = mountApp(host(), bundle);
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

test("overview and detail share filter changes and retain registered findings", async () => {
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
  vi.stubGlobal("scrollTo", () => {});
  const data = fixture();
  const app = mountApp(host(), data);
  const view = document.querySelector<HTMLElement>(".pv")!;
  const matrix = () => document.querySelector("#heatmap-chart")!;
  const initialMatrix = matrix();
  const initialHeadline = app.headlineText();
  const initialDetail = document.querySelector("#heatmap");
  const question = document.querySelector<HTMLInputElement>("#reviewer-question")!;
  question.value = "Which AI mistakes were caught?";
  question.form!.requestSubmit();
  expect(view.querySelector(".question-box__answer")?.textContent).toContain("What did AI get wrong?");
  question.value = "cats and kittens";
  question.form!.requestSubmit();
  expect(view.querySelector(".question-box__answer")?.textContent).toContain("No close match");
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
  const monthly = document.querySelector<HTMLButtonElement>('#frequency [data-value="monthly"]')!;
  monthly.click();
  expect(app.mode()).toBe("explore");
  expect(location.hash).toContain("&v=dashboard");
  expect(matrix()).not.toBe(initialMatrix);
  expect(matrix().textContent).toContain("Updated by filters");
  expect(app.headlineText()).toBe(initialHeadline);
  expect(document.querySelector("#heatmap")).not.toBe(initialDetail);
  await app.setFilters({ crude: "inr", index: "n50" });
  expect(matrix().textContent).toContain("Brent");
  expect(matrix().querySelector(".check-source")).not.toBeNull();
  document.querySelector<HTMLAnchorElement>('.route-nav a[data-view="analysis"]')!.click();
  expect(location.hash).toContain("&v=analysis");
  expect(document.activeElement?.id).toBe("analysis-title");
  expect(view.closest<HTMLElement>("[data-view]")!.hidden).toBe(true);
  expect(monthly.getAttribute("aria-checked")).toBe("true");
});

test("routes show one view at a time and label every analysis section", () => {
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
  mountApp(host(), fixture());
  const shown = () =>
    [...document.querySelectorAll<HTMLElement>("main > [data-view]")]
      .filter((node) => !node.hidden)
      .map((node) => node.dataset.view);
  expect(shown()).toEqual(["overview"]);
  const entries = [...document.querySelectorAll<HTMLAnchorElement>(".entry-points a")];
  expect(entries.map((link) => link.getAttribute("href"))).toEqual(["#analysis", "#replay"]);
  entries[0]!.click();
  expect(shown()).toEqual(["analysis"]);
  expect(document.querySelector("#analysis #filters, [data-view='analysis'] #filters")).not.toBeNull();
  expect(document.querySelectorAll("nav.rail")).toHaveLength(1);
  expect(document.querySelector(".report-jumps, .study-questions")).toBeNull();
  for (const id of ["metrics", "heatmap", "rolling", "leadlag", "spread", "rupees", "commentary", "audit"]) {
    const kicker = document.querySelector(`#${id} > .output-kicker`);
    expect(kicker?.querySelector(".output-scope")?.textContent, id).toMatch(/Fixed result|Follows/);
  }
  expect(document.querySelector("#heatmap .output-scope")?.textContent).toContain("Follows filters");
  expect(document.querySelector("#commentary .output-scope")?.textContent).toContain("Fixed result");
  document.querySelector<HTMLAnchorElement>('.route-nav a[data-view="replay"]')!.click();
  expect(shown()).toEqual(["replay"]);
  expect(document.activeElement?.id).toBe("replay-title");
  document.querySelector<HTMLAnchorElement>('.rail a[href="#audit"]')!.click();
  expect(shown()).toEqual(["analysis"]);
});

test("the replay hides the outcome until a decision is recorded and resets cleanly", () => {
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
  mountApp(host(), fixture(), "#replay");
  const replay = document.querySelector<HTMLElement>("#replay")!;
  expect(replay.textContent).toContain("Retrospective replay");
  const reveal = document.querySelector<HTMLButtonElement>("#replay-reveal")!;
  const outcome = document.querySelector<HTMLElement>("#replay-outcome")!;
  expect(reveal.disabled).toBe(true);
  expect(outcome.hidden).toBe(true);
  expect(outcome.textContent).toBe("");
  const options = [...document.querySelectorAll<HTMLInputElement>('input[name="replay-choice"]')];
  expect(options.map((input) => input.value)).toEqual(["keep", "hedge", "cut"]);
  options[2]!.click();
  expect(reveal.disabled).toBe(false);
  reveal.click();
  expect(outcome.hidden).toBe(false);
  expect(document.activeElement?.id).toBe("replay-outcome-title");
  expect(outcome.textContent).toContain("Cut equity exposure now");
  expect(outcome.textContent).toContain("Study recommendation");
  expect(outcome.querySelector("#replay-chart")).not.toBeNull();
  expect(options.every((input) => input.disabled)).toBe(true);
  document.querySelector<HTMLButtonElement>("#replay-reset")!.click();
  expect(outcome.hidden).toBe(true);
  expect(outcome.textContent).toBe("");
  expect(options.some((input) => input.checked || input.disabled)).toBe(false);
  expect(reveal.disabled).toBe(true);
  expect(document.activeElement?.id).toBe("replay-title");
});
