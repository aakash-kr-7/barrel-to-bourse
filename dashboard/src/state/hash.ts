import type { Filters } from "./mode";
import { PRESETS, resolvePreset } from "./presets";

export type PresetId = (typeof PRESETS)[number]["id"] | "custom";
const frequencies = { daily: "d", weekly: "w", monthly: "m", annual_fy: "fy" } as const;

export function presetFor(filters: Filters, defaults: Filters): PresetId {
  return (
    PRESETS.find((preset) => {
      const range = resolvePreset(preset, defaults.end);
      return range.start === filters.start && range.end === filters.end;
    })?.id ?? "custom"
  );
}

export function writeHash(filters: Filters, preset: PresetId): string {
  return (
    "#" +
    new URLSearchParams({
      p: preset,
      s: filters.start,
      e: filters.end,
      f: frequencies[filters.freq],
      c: filters.crude,
      i: filters.index,
    }).toString()
  );
}

export function readHash(
  hash: string,
  defaults: Filters,
): { filters: Filters; preset: PresetId; invalid: boolean } {
  const fallback = { filters: { ...defaults }, preset: "full" as const, invalid: hash.length > 0 };
  if (!hash) return fallback;
  const params = new URLSearchParams(hash.slice(1));
  const start = params.get("s");
  const end = params.get("e");
  const crude = params.get("c");
  const index = params.get("i");
  const preset = params.get("p");
  const freq = (Object.keys(frequencies) as Filters["freq"][]).find(
    (key) => frequencies[key] === params.get("f"),
  );
  const valid = (date: string | null): date is string => {
    if (!date || !/^\d{4}-\d{2}-\d{2}$/.test(date)) return false;
    const parsed = new Date(date);
    return (
      Number.isFinite(+parsed) &&
      parsed.toISOString().startsWith(date) &&
      date >= defaults.start &&
      date <= defaults.end
    );
  };
  if (
    !valid(start) ||
    !valid(end) ||
    end < start ||
    !freq ||
    (crude !== "usd" && crude !== "inr" && crude !== "both") ||
    (index !== "n50" && index !== "n500" && index !== "both")
  )
    return fallback;
  const filters: Filters = { start, end, crude, index, freq };
  const expected = presetFor(filters, defaults);
  if (preset !== "custom" && (expected === "custom" || preset !== expected)) return fallback;
  return { filters, preset, invalid: false };
}
