import { formatValue, toFixedPy } from "./facts";
import type { FactKind } from "../types/contract";

export function chartValue(
  kind: FactKind | "return" | "lag",
  value: number | string | null | undefined,
): string {
  if (kind === "date") return typeof value === "string" && value ? value : "—";
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  if (kind === "lag") return "k = " + (value > 0 ? "+" : "") + String(value).replace("-", "−");
  if (kind === "return") return (value >= 0 ? "+" : "") + toFixedPy(value, 2).replace("-", "−") + "%";
  return formatValue(kind, value).replace("-", "−");
}
