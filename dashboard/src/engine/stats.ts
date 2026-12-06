// Pure statistics for EXPLORE mode (two-pass sums for numerical care).
// Definitions match crn.stats (P03) on complete data:
//   pearson      sum((x-mx)(y-my)) / sqrt(sum((x-mx)^2) sum((y-my)^2))
//   spearman     pearson of average ranks (ties share their mean rank)
//   fisherCI     tanh(atanh(r) -/+ z_0.975 / sqrt(n - 3))
//   crossCorr    rho(k) = corr(x_t, y_{t+k}) on the overlapping rows
//   rollingCorr  Pearson over each full window ending at t (null before)
//   olsBeta1/2   OLS with intercept on centred data
// Parity with Python: tests/engine.parity.test.ts, |delta| <= 1e-9.
import { finite, insufficient, MIN_N, type Stat } from "./result";

/** Standard normal 0.975 quantile, scipy.stats.norm.ppf(0.975). */
export const Z_975 = 1.959963984540054;

export type Vec = ArrayLike<number>;
export type NVec = ArrayLike<number | null>;

export function mean(x: Vec): number {
  let s = 0;
  for (let i = 0; i < x.length; i++) s += x[i]!;
  return s / x.length;
}

/** Drop rows where either value is null or non-finite; keeps row order. */
export function pairwiseComplete(x: NVec, y: NVec): { x: number[]; y: number[] } {
  if (x.length !== y.length) throw new Error(`length mismatch: ${x.length} vs ${y.length}`);
  const a: number[] = [];
  const b: number[] = [];
  for (let i = 0; i < x.length; i++) {
    const u = x[i];
    const v = y[i];
    if (finite(u) && finite(v)) {
      a.push(u);
      b.push(v);
    }
  }
  return { x: a, y: b };
}

interface Moments {
  sxx: number;
  syy: number;
  sxy: number;
  mx: number;
  my: number;
}

function moments(x: Vec, y: Vec, from = 0, to = x.length): Moments {
  const n = to - from;
  let mx = 0;
  let my = 0;
  for (let i = from; i < to; i++) {
    mx += x[i]!;
    my += y[i]!;
  }
  mx /= n;
  my /= n;
  let sxx = 0;
  let syy = 0;
  let sxy = 0;
  for (let i = from; i < to; i++) {
    const dx = x[i]! - mx;
    const dy = y[i]! - my;
    sxx += dx * dx;
    syy += dy * dy;
    sxy += dx * dy;
  }
  return { sxx, syy, sxy, mx, my };
}

function rawPearson(x: Vec, y: Vec, from = 0, to = x.length): number | null {
  const m = moments(x, y, from, to);
  const den = Math.sqrt(m.sxx * m.syy);
  if (!(den > 0)) return null;
  const r = m.sxy / den;
  // guard against |r| a hair above 1 from rounding
  return Math.max(-1, Math.min(1, r));
}

export interface FisherCI {
  lo: number;
  hi: number;
}

/** Fisher-z 95% interval; null when n <= 3 or |r| = 1 (interval undefined). */
export function fisherCI(r: number, n: number): FisherCI | null {
  if (!finite(r) || n <= 3 || Math.abs(r) >= 1) return null;
  const z = Math.atanh(r);
  const h = Z_975 / Math.sqrt(n - 3);
  return { lo: Math.tanh(z - h), hi: Math.tanh(z + h) };
}

export interface CorrValue {
  r: number;
  n: number;
  ci: FisherCI | null;
}

const NO_VARIATION = (stat: string, n: number) =>
  insufficient(
    stat,
    n,
    MIN_N.correlation,
    `No variation in one of the series in this selection, so ${stat} cannot be computed.`,
  );

/** Pearson correlation with its Fisher-z interval. Requires n >= 20. */
export function pearson(x: NVec, y: NVec): Stat<CorrValue> {
  const p = pairwiseComplete(x, y);
  const n = p.x.length;
  if (n < MIN_N.correlation) return insufficient("a correlation", n, MIN_N.correlation);
  const r = rawPearson(p.x, p.y);
  if (r === null) return NO_VARIATION("a correlation", n);
  return { kind: "ok", r, n, ci: fisherCI(r, n) };
}

/** Average ranks (1-based), ties share the mean of their positions. */
export function rankAverage(x: Vec): number[] {
  const idx = Array.from({ length: x.length }, (_, i) => i).sort((a, b) => x[a]! - x[b]!);
  const ranks = new Array<number>(x.length);
  let i = 0;
  while (i < idx.length) {
    let j = i;
    while (j + 1 < idx.length && x[idx[j + 1]!] === x[idx[i]!]) j++;
    const avg = (i + j) / 2 + 1;
    for (let k = i; k <= j; k++) ranks[idx[k]!] = avg;
    i = j + 1;
  }
  return ranks;
}

/** Spearman rank correlation (Pearson of average ranks). Requires n >= 20. */
export function spearman(x: NVec, y: NVec): Stat<CorrValue> {
  const p = pairwiseComplete(x, y);
  const n = p.x.length;
  if (n < MIN_N.correlation) return insufficient("a rank correlation", n, MIN_N.correlation);
  const r = rawPearson(rankAverage(p.x), rankAverage(p.y));
  if (r === null) return NO_VARIATION("a rank correlation", n);
  return { kind: "ok", r, n, ci: fisherCI(r, n) };
}

export interface Beta1 {
  beta: number;
  alpha: number;
  r2: number;
  n: number;
}

/** OLS y = a + b x (one factor). Requires n >= 30. */
export function olsBeta1(y: NVec, x: NVec): Stat<Beta1> {
  const p = pairwiseComplete(x, y);
  const n = p.x.length;
  if (n < MIN_N.beta) return insufficient("a beta", n, MIN_N.beta);
  const m = moments(p.x, p.y);
  if (!(m.sxx > 0))
    return insufficient(
      "a beta",
      n,
      MIN_N.beta,
      "The factor does not vary in this selection, so a beta cannot be computed.",
    );
  const beta = m.sxy / m.sxx;
  const r2 = m.syy > 0 ? (m.sxy * m.sxy) / (m.sxx * m.syy) : 0;
  return { kind: "ok", beta, alpha: m.my - beta * m.mx, r2, n };
}

export interface Beta2 {
  b1: number;
  b2: number;
  alpha: number;
  r2: number;
  n: number;
}

/** OLS y = a + b1 x1 + b2 x2 (two factors, e.g. Brent-USD and USD/INR). Requires n >= 30. */
export function olsBeta2(y: NVec, x1: NVec, x2: NVec): Stat<Beta2> {
  if (y.length !== x1.length || y.length !== x2.length) throw new Error("length mismatch");
  const a: number[] = [];
  const b: number[] = [];
  const c: number[] = [];
  for (let i = 0; i < y.length; i++) {
    const u = x1[i];
    const v = x2[i];
    const w = y[i];
    if (finite(u) && finite(v) && finite(w)) {
      a.push(u);
      b.push(v);
      c.push(w);
    }
  }
  const n = c.length;
  if (n < MIN_N.beta) return insufficient("a two-factor beta", n, MIN_N.beta);
  const m1 = mean(a);
  const m2 = mean(b);
  const my = mean(c);
  let s11 = 0;
  let s22 = 0;
  let s12 = 0;
  let s1y = 0;
  let s2y = 0;
  let syy = 0;
  for (let i = 0; i < n; i++) {
    const d1 = a[i]! - m1;
    const d2 = b[i]! - m2;
    const dy = c[i]! - my;
    s11 += d1 * d1;
    s22 += d2 * d2;
    s12 += d1 * d2;
    s1y += d1 * dy;
    s2y += d2 * dy;
    syy += dy * dy;
  }
  const det = s11 * s22 - s12 * s12;
  if (!(Math.abs(det) > 1e-12 * s11 * s22) || !(s11 > 0) || !(s22 > 0)) {
    return insufficient(
      "a two-factor beta",
      n,
      MIN_N.beta,
      "The two factors move together too closely in this selection to separate their betas.",
    );
  }
  const b1 = (s22 * s1y - s12 * s2y) / det;
  const b2 = (s11 * s2y - s12 * s1y) / det;
  const ssr = syy - b1 * s1y - b2 * s2y;
  const r2 = syy > 0 ? 1 - ssr / syy : 0;
  return { kind: "ok", b1, b2, alpha: my - b1 * m1 - b2 * m2, r2, n };
}

export interface LagPoint {
  k: number;
  rho: number | null;
  n: number;
}

export interface CrossCorr {
  lags: LagPoint[];
  /** observations before lagging (pairs complete at lag 0 are not required) */
  n: number;
}

/**
 * rho(k) = corr(x_t, y_{t+k}) for k = -maxLag..maxLag. Rows are lagged by
 * position on the common date index first, then pairs with a missing value are
 * dropped (so a gap never shifts the alignment). Each lag needs >= 20 pairs;
 * the whole curve is insufficient when any lag has fewer than 20 complete pairs.
 * Positive k: x moves first (x on day t, y on day t+k).
 */
export function crossCorr(x: NVec, y: NVec, maxLag: number): Stat<CrossCorr> {
  if (x.length !== y.length) throw new Error("length mismatch");
  const n = x.length;
  if (n - maxLag < MIN_N.leadlag)
    return insufficient("a lead-lag curve", Math.max(0, n - maxLag), MIN_N.leadlag);
  const lags: LagPoint[] = [];
  for (let k = -maxLag; k <= maxLag; k++) {
    const a: number[] = [];
    const b: number[] = [];
    for (let t = Math.max(0, -k); t < Math.min(n, n - k); t++) {
      const u = x[t];
      const v = y[t + k];
      if (finite(u) && finite(v)) {
        a.push(u);
        b.push(v);
      }
    }
    if (a.length < MIN_N.leadlag) return insufficient("a lead-lag curve", a.length, MIN_N.leadlag);
    const rho = rawPearson(a, b);
    lags.push({ k, rho, n: a.length });
  }
  return { kind: "ok", lags, n };
}

export interface Rolling {
  window: number;
  rho: (number | null)[];
  lo: (number | null)[];
  hi: (number | null)[];
  /** index of the last non-null value, or -1 */
  last: number;
}

/**
 * Rolling Pearson over full windows of `window` rows (aligned rows, no gaps
 * expected: the core return columns have no missing values). Values before the
 * first full window are null. Requires n >= window.
 */
export function rollingCorr(x: Vec, y: Vec, window: number): Stat<Rolling> {
  if (x.length !== y.length) throw new Error("length mismatch");
  const n = x.length;
  if (n < window) return insufficient(`a ${window}-session rolling correlation`, n, window);
  const rho: (number | null)[] = new Array(n).fill(null);
  const lo: (number | null)[] = new Array(n).fill(null);
  const hi: (number | null)[] = new Array(n).fill(null);
  let last = -1;
  for (let t = window - 1; t < n; t++) {
    const r = rawPearson(x, y, t - window + 1, t + 1);
    if (r === null) continue;
    rho[t] = r;
    const ci = fisherCI(r, window);
    lo[t] = ci ? ci.lo : null;
    hi[t] = ci ? ci.hi : null;
    last = t;
  }
  return { kind: "ok", window, rho, lo, hi, last };
}
