// Typed results for the explore-mode engine [D-083].
// A statistic either succeeds ({ kind: "ok", ... }) or reports insufficient
// data with the reason; it never returns NaN, Infinity or undefined.

/** Minimum observations per statistic (DESIGN_SPEC.md §5.4, D-083). */
export const MIN_N = {
  correlation: 20,
  beta: 30,
  /** each lag needs this many overlapping pairs */
  leadlag: 20,
} as const;

export interface Insufficient {
  kind: "insufficient";
  stat: string;
  n: number;
  required: number;
  message: string;
}

export type Stat<T extends object> = ({ kind: "ok" } & T) | Insufficient;

export function insufficient(stat: string, n: number, required: number, why?: string): Insufficient {
  const message =
    why ??
    `Not enough data for ${stat}: ${n} observation${n === 1 ? "" : "s"} in this selection; at least ${required} needed.`;
  return { kind: "insufficient", stat, n, required, message };
}

export function isOk<T extends object>(s: Stat<T>): s is { kind: "ok" } & T {
  return s.kind === "ok";
}

/** True for a finite number (rejects null, undefined, NaN, +-Infinity). */
export function finite(v: number | null | undefined): v is number {
  return typeof v === "number" && Number.isFinite(v);
}
