// Runs one parity case (parity_cases.json) through the engine and compares
// every expected value. Used by the Vitest suite and, in the built page, by
// `crn verify parity` through window.__crn.parity() (QA_SPEC.md §1).
import type { LevelsDaily, ParityCase, ReturnColumn, ReturnsDaily } from "../types/contract";
import { finite } from "./result";
import { selectReturns } from "./series";
import { crossCorr, olsBeta1, olsBeta2, pearson, rollingCorr, spearman } from "./stats";

export interface ParityCheck {
  field: string;
  expected: number | "insufficient" | null;
  got: number | "insufficient" | null;
  delta: number | null;
  ok: boolean;
}

export interface ParityOutcome {
  case_id: string;
  n: number;
  checks: ParityCheck[];
  ok: boolean;
}

function cmp(
  field: string,
  expected: number | null,
  got: number | null,
  insufficient: boolean,
  tol: number,
): ParityCheck {
  if (insufficient) {
    const ok = got === null;
    return { field, expected: "insufficient", got: got === null ? "insufficient" : got, delta: null, ok };
  }
  if (expected === null || got === null || !finite(got)) {
    return { field, expected, got, delta: null, ok: expected === got };
  }
  const delta = Math.abs(expected - got);
  return { field, expected, got, delta, ok: delta <= tol };
}

export function runParityCase(
  c: ParityCase,
  returns: ReturnsDaily,
  levels: LevelsDaily,
  cutoff: string,
  tol: number,
): ParityOutcome {
  const x = c.x as ReturnColumn;
  const y = c.y as ReturnColumn;
  const x2 = (c.ols_beta2?.x2 ?? null) as ReturnColumn | null;
  const keep = [x, y, ...(x2 ? [x2] : [])] as ReturnColumn[];
  const f = selectReturns(returns, levels, c.freq, c.start, c.end, cutoff, keep);
  const xs = f.columns[x];
  const ys = f.columns[y];
  const ins = new Set(c.expect_insufficient);
  const checks: ParityCheck[] = [];

  checks.push({
    field: "n",
    expected: c.n,
    got: f.dates.length,
    delta: Math.abs(c.n - f.dates.length),
    ok: c.n === f.dates.length,
  });

  const p = pearson(xs, ys);
  checks.push(cmp("pearson", c.pearson, p.kind === "ok" ? p.r : null, ins.has("pearson"), tol));
  checks.push(
    cmp("fisher_lo", c.fisher_lo, p.kind === "ok" ? (p.ci?.lo ?? null) : null, ins.has("pearson"), tol),
  );
  checks.push(
    cmp("fisher_hi", c.fisher_hi, p.kind === "ok" ? (p.ci?.hi ?? null) : null, ins.has("pearson"), tol),
  );
  const s = spearman(xs, ys);
  checks.push(cmp("spearman", c.spearman, s.kind === "ok" ? s.r : null, ins.has("spearman"), tol));

  const b = olsBeta1(ys, xs);
  checks.push(cmp("ols_beta", c.ols_beta, b.kind === "ok" ? b.beta : null, ins.has("ols_beta"), tol));
  if (c.ols_beta2 && x2) {
    const b2 = olsBeta2(ys, xs, f.columns[x2]);
    checks.push(
      cmp("ols_beta2.b1", c.ols_beta2.b1, b2.kind === "ok" ? b2.b1 : null, ins.has("ols_beta"), tol),
    );
    checks.push(
      cmp("ols_beta2.b2", c.ols_beta2.b2, b2.kind === "ok" ? b2.b2 : null, ins.has("ols_beta"), tol),
    );
  }

  const cc = crossCorr(xs, ys, 1);
  for (const k of [-1, 0, 1] as const) {
    const got = cc.kind === "ok" ? (cc.lags.find((l) => l.k === k)?.rho ?? null) : null;
    checks.push(cmp(`rho_k[${k}]`, c.rho_k[String(k) as "-1" | "0" | "1"], got, ins.has("leadlag"), tol));
  }

  const roll =
    xs.every(finite) && ys.every(finite)
      ? rollingCorr(xs as number[], ys as number[], 60)
      : rollingCorr([], [], 60);
  const last = roll.kind === "ok" && roll.last >= 0 ? roll.rho[roll.last]! : null;
  checks.push(cmp("rolling60_last", c.rolling60_last, last, ins.has("rolling60"), tol));

  return { case_id: c.case_id, n: f.dates.length, checks, ok: checks.every((k) => k.ok) };
}
