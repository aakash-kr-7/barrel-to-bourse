// Guards: below the minimum n every statistic returns a typed "insufficient"
// result with a message; nothing ever returns NaN, Infinity or undefined.
import { describe, expect, it } from "vitest";
import {
  MIN_N,
  completeBy,
  crossCorr,
  fisherCI,
  isoWeekLabel,
  olsBeta1,
  olsBeta2,
  pearson,
  rankAverage,
  rollingCorr,
  spearman,
} from "../src/engine";

const seq = (n: number, f: (i: number) => number) => Array.from({ length: n }, (_, i) => f(i));
const xs = seq(100, (i) => Math.sin(i * 1.3) + 0.01 * i);
const ys = seq(100, (i) => Math.cos(i * 0.7) - 0.02 * i);

describe("minimum-n guards", () => {
  it("correlation needs 20", () => {
    const r = pearson(xs.slice(0, 19), ys.slice(0, 19));
    expect(r.kind).toBe("insufficient");
    if (r.kind === "insufficient") {
      expect(r.required).toBe(MIN_N.correlation);
      expect(r.n).toBe(19);
      expect(r.message).toMatch(/at least 20/);
    }
    expect(pearson(xs.slice(0, 20), ys.slice(0, 20)).kind).toBe("ok");
    expect(spearman(xs.slice(0, 5), ys.slice(0, 5)).kind).toBe("insufficient");
  });
  it("beta needs 30", () => {
    expect(olsBeta1(ys.slice(0, 29), xs.slice(0, 29)).kind).toBe("insufficient");
    expect(olsBeta1(ys.slice(0, 30), xs.slice(0, 30)).kind).toBe("ok");
    expect(olsBeta2(ys.slice(0, 29), xs.slice(0, 29), ys.slice(0, 29)).kind).toBe("insufficient");
  });
  it("rolling needs a full window", () => {
    expect(rollingCorr(xs.slice(0, 59), ys.slice(0, 59), 60).kind).toBe("insufficient");
    const r = rollingCorr(xs.slice(0, 60), ys.slice(0, 60), 60);
    expect(r.kind).toBe("ok");
    if (r.kind === "ok") {
      expect(r.rho.filter((v) => v !== null)).toHaveLength(1);
      expect(r.last).toBe(59);
    }
  });
  it("lead-lag needs 20 pairs at the widest lag", () => {
    expect(crossCorr(xs.slice(0, 39), ys.slice(0, 39), 20).kind).toBe("insufficient");
    expect(crossCorr(xs.slice(0, 40), ys.slice(0, 40), 20).kind).toBe("ok");
  });
  it("rejects a curve when missing values leave fewer than 20 complete pairs at a lag", () => {
    const x: (number | null)[] = xs.slice(0, 40);
    x[0] = null;
    expect(crossCorr(x, ys.slice(0, 40), 20)).toMatchObject({ kind: "insufficient", n: 19 });
  });
  it("constant series is insufficient, not NaN", () => {
    const c = seq(50, () => 1.5);
    expect(pearson(c, ys.slice(0, 50))).toMatchObject({
      kind: "insufficient",
      message: expect.stringContaining("cannot be computed"),
    });
    expect(olsBeta1(ys.slice(0, 50), c)).toMatchObject({
      kind: "insufficient",
      message: expect.stringContaining("cannot be computed"),
    });
    expect(olsBeta2(ys.slice(0, 50), xs.slice(0, 50), xs.slice(0, 50)).kind).toBe("insufficient");
  });
  it("nulls are dropped pairwise, never propagated", () => {
    const xn: (number | null)[] = [...xs];
    xn[3] = null;
    xn[7] = Number.NaN;
    const r = pearson(xn, ys);
    expect(r.kind).toBe("ok");
    if (r.kind === "ok") {
      expect(r.n).toBe(98);
      expect(Number.isFinite(r.r)).toBe(true);
    }
  });
});

describe("closed forms", () => {
  it("perfect linear relation", () => {
    const y = xs.map((v) => 3 - 2 * v);
    const r = pearson(xs, y);
    expect(r.kind === "ok" && r.r).toBeCloseTo(-1, 12);
    const b = olsBeta1(y, xs);
    expect(b.kind === "ok" && b.beta).toBeCloseTo(-2, 12);
    const b2 = olsBeta2(
      xs.map((v, i) => 1 + 0.5 * v - 0.25 * ys[i]!),
      xs,
      ys,
    );
    expect(b2.kind === "ok" && b2.b1).toBeCloseTo(0.5, 10);
    expect(b2.kind === "ok" && b2.b2).toBeCloseTo(-0.25, 10);
  });
  it("Fisher interval matches the formula", () => {
    const ci = fisherCI(0.3, 103)!;
    const h = 1.959963984540054 / 10;
    expect(ci.lo).toBeCloseTo(Math.tanh(Math.atanh(0.3) - h), 15);
    expect(ci.hi).toBeCloseTo(Math.tanh(Math.atanh(0.3) + h), 15);
    expect(fisherCI(1, 50)).toBeNull();
    expect(fisherCI(0.2, 3)).toBeNull();
  });
  it("average ranks with ties", () => {
    expect(rankAverage([10, 20, 20, 5])).toEqual([2, 3.5, 3.5, 1]);
  });
  it("lag sign convention: positive k means x moves first", () => {
    const x = seq(200, (i) => Math.sin(i * 0.9) + Math.cos(i * 2.1));
    const y = [0, ...x.slice(0, -1)]; // y_t = x_{t-1}
    const c = crossCorr(x, y, 2);
    expect(c.kind).toBe("ok");
    if (c.kind === "ok") {
      const best = c.lags.reduce((a, b) => ((b.rho ?? -2) > (a.rho ?? -2) ? b : a));
      expect(best.k).toBe(1);
      expect(best.rho!).toBeGreaterThan(0.99);
    }
  });
});

describe("calendar", () => {
  it("ISO weeks match pandas isocalendar at year edges", () => {
    expect(isoWeekLabel("2016-01-01")).toBe("2015-W53");
    expect(isoWeekLabel("2016-04-04")).toBe("2016-W14");
    expect(isoWeekLabel("2020-12-31")).toBe("2020-W53");
    expect(isoWeekLabel("2021-01-04")).toBe("2021-W01");
    expect(isoWeekLabel("2024-12-30")).toBe("2025-W01");
  });
  it("completion dates", () => {
    expect(completeBy("2026-11-25", "weekly")).toBe("2026-11-27");
    expect(completeBy("2026-11-27", "monthly")).toBe("2026-11-30");
    expect(completeBy("2024-02-10", "monthly")).toBe("2024-02-29");
  });
});
