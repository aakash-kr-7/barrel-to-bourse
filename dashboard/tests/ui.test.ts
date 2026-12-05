// @vitest-environment jsdom
import { expect, test } from "vitest";
import { defaultFilters } from "../src/state/mode";
import { PRESETS, resolvePreset } from "../src/state/presets";

test("round trips the preset and custom hash, and rejects a tampered date", async () => {
  const { readHash, writeHash } = await import("../src/state/hash");
  const defaults = defaultFilters("2016-04-01", "2026-11-27");
  for (const preset of PRESETS) {
    const filters = { ...defaults, ...resolvePreset(preset, defaults.end) };
    expect(readHash(writeHash(filters, preset.id), defaults)).toEqual({
      filters,
      preset: preset.id,
      invalid: false,
    });
  }
  const filters = { ...defaults, start: "2024-02-01", freq: "weekly" } as const;
  expect(readHash(writeHash(filters, "custom"), defaults).filters).toEqual(filters);
  expect(readHash(writeHash(filters, "custom").replace("2024-02-01", "2024-02-30"), defaults).invalid).toBe(
    true,
  );
});

test("formats chart values without exposing missing or nonfinite values", async () => {
  const { chartValue } = await import("../src/format/chart");
  expect(chartValue("correlation", -0.123)).toBe("−0.12");
  expect(chartValue("beta", 0.125)).toBe("+0.12");
  expect(chartValue("return", -1.23)).toBe("−1.23%");
  expect(chartValue("level", 25648.5)).toBe("25,648.50");
  expect(chartValue("probability", 0.123)).toBe("12.3%");
  expect(chartValue("pp_difference", 4.5)).toBe("+4.5 pp");
  expect(chartValue("lag", 1)).toBe("k = +1");
  expect(chartValue("date", "2026-11-27")).toBe("2026-11-27");
  expect(chartValue("return", Number.POSITIVE_INFINITY)).toBe("—");
});

test("renders text safely and validates fact sentinels", async () => {
  const { renderMarkdown } = await import("../src/format/markdown");
  const { Facts } = await import("../src/format/facts");
  const { load } = await import("./load");
  const file = load<import("../src/types/contract").FactsFile>("facts.json");
  const fact = Object.values(file.facts)[0]!;
  const root = document.createElement("div");
  renderMarkdown(
    root,
    [{ type: "p", text: `<script>bad</script> ⟦F:${fact.id}⟧${fact.display}⟦/F⟧` }],
    new Facts(file),
  );
  expect(root.querySelector("script")).toBeNull();
  expect(root.querySelector("[data-fact-id]")?.textContent).toBe(fact.display);
  expect(() =>
    renderMarkdown(root, [{ type: "p", text: `⟦F:${fact.id}⟧wrong⟦/F⟧` }], new Facts(file)),
  ).toThrow();
});
