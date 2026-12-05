// The data directory (fixture by default) is schema-valid and passes the
// cross-file rules; TS fact formatting equals Python's for every fact.
import { spawnSync } from "node:child_process";
import { describe, expect, it } from "vitest";
import { Facts, formatValue, parseSentinels } from "../src/format/facts";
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

  it("fact-part sentinels show interval bounds and n in the fact's format", () => {
    const facts = new Facts({
      facts: {
        "q5.beta.daily.n500_tri.usdinr_two_factor": {
          id: "q5.beta.daily.n500_tri.usdinr_two_factor",
          value: -1.14,
          display: "-1.14",
          kind: "beta",
          ci_low: -1.4352,
          ci_high: -0.8447,
          n: 2524,
        },
      },
    } as unknown as FactsFile);
    const id = "q5.beta.daily.n500_tri.usdinr_two_factor";
    const segs = parseSentinels(
      `⟦F:${id}⟧-1.14⟦/F⟧ (⟦F:${id}#ci_low⟧-1.44⟦/F⟧ to ⟦F:${id}#ci_high⟧-0.84⟦/F⟧; ⟦F:${id}#n⟧2,524⟦/F⟧)`,
      facts,
    );
    expect(segs.map((s) => s.text).join("")).toBe("-1.14 (-1.44 to -0.84; 2,524)");
    expect(() => parseSentinels(`⟦F:${id}#ci_low⟧-1.50⟦/F⟧`, facts)).toThrow();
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
