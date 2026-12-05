import type { Facts } from "../format/facts";
import type { Filters } from "../state/mode";
import type { Selection } from "../state/selection";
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
    (holdout ? "; Holdout = " + meta.holdout_start + " onward" : "") +
    (fx ? "; " + meta.fx_sign_phrase : "")
  );
}
