import type { Facts } from "../format/facts";
import type { Filters } from "../state/mode";
import { FX_LABEL, type Selection } from "../state/selection";
import type { DataBundle } from "../types/contract";

export interface Context {
  data: DataBundle;
  facts: Facts;
  filters: Filters;
  explore: boolean;
  selection: Selection;
}

export function source(context: Context, filename: string, fx = false, holdout = false): string {
  const meta = context.data["meta.json"];
  const publishers = [...new Set(meta.sources.map((entry) => entry.publisher))];
  return (
    "Source: " +
    publishers.join(", ") +
    "; analysis: " +
    filename +
    (holdout ? "; Decision-test dates from " + meta.holdout_start + " onward" : "") +
    (fx ? "; " + FX_LABEL : "")
  );
}
