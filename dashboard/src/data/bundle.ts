// The single typed entry point to the injected data (CONTRACT.md §1). The
// build validated every file against dashboard/schema before bundling.
import raw from "virtual:crn-data";
import type { DataBundle } from "../types/contract";

export const data = raw as DataBundle;
