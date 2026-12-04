// The data directory (fixture by default) is schema-valid and passes the
// cross-file rules; TS fact formatting equals Python's for every fact.
import { spawnSync } from "node:child_process";
import { describe, expect, it } from "vitest";
import { formatValue } from "../src/format/facts";
import type { FactsFile } from "../src/types/contract";
import { dataDir, load } from "./load";

describe("data contract", () => {
  it("validate_data.mjs passes", () => {
    const r = spawnSync(process.execPath, ["scripts/validate_data.mjs", dataDir()], { encoding: "utf8" });
    expect(r.status, r.stderr + r.stdout).toBe(0);
  });

  it("TS formatters reproduce every fact's Python display string", () => {
    const facts = load<FactsFile>("facts.json").facts;
    const bad: string[] = [];
    for (const f of Object.values(facts)) {
      const got = formatValue(f.kind, f.value);
      if (got !== f.display) bad.push(`${f.id}: ${got} != ${f.display}`);
    }
    expect(bad).toEqual([]);
  });

  it("Python half-even ties are reproduced", () => {
    expect(formatValue("beta", 0.125)).toBe("+0.12");
    expect(formatValue("beta", 0.375)).toBe("+0.38");
    expect(formatValue("level", 1234567.5)).toBe("1,234,567.50");
    expect(formatValue("pvalue", 0.0004)).toBe("<0.001");
    expect(formatValue("count", 12345)).toBe("12,345");
    expect(formatValue("aic", -12345.25)).toBe("-12,345.2");
  });
});
