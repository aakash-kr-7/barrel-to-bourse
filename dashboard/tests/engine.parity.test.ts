// Engine parity against parity_cases.json (fixture now, real data from P05):
// every expected value within the file's tolerance (1e-9), and every
// "insufficient" expectation met with a typed message, never NaN.
import { describe, expect, it } from "vitest";
import { runParityCase } from "../src/engine";
import type { LevelsDaily, Meta, ParityFile, ReturnsDaily } from "../src/types/contract";
import { load } from "./load";

const parity = load<ParityFile>("parity_cases.json");
const returns = load<ReturnsDaily>("returns_daily.json");
const levels = load<LevelsDaily>("levels_daily.json");
const meta = load<Meta>("meta.json");

describe("engine parity with Python", () => {
  it("has about 20 cases, including tiny and insufficient ones", () => {
    expect(parity.cases.length).toBeGreaterThanOrEqual(18);
    expect(parity.tolerance).toBeLessThanOrEqual(1e-9);
    expect(parity.cases.some((c) => c.expect_insufficient.length > 0)).toBe(true);
  });

  for (const c of parity.cases) {
    it(`${c.case_id} (${c.freq}, ${c.start}..${c.end})`, () => {
      const out = runParityCase(c, returns, levels, meta.analytical_cutoff, parity.tolerance);
      const bad = out.checks.filter((k) => !k.ok);
      expect(bad, JSON.stringify(bad, null, 1)).toEqual([]);
    });
  }
});
