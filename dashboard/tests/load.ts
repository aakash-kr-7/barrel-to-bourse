// Test helper: read a data directory (fixture by default) from disk.
import { readFileSync } from "node:fs";
import { join } from "node:path";
// @ts-expect-error - plain ESM helper shared with the node scripts
import { resolveDataDir } from "../scripts/data_dir.mjs";

export function dataDir(): string {
  const env = { ...process.env, CRN_DASHBOARD_DATA: process.env.CRN_DASHBOARD_DATA ?? "fixture" };
  return (resolveDataDir(env) as { dir: string }).dir;
}

export function load<T>(file: string): T {
  return JSON.parse(readFileSync(join(dataDir(), file), "utf8")) as T;
}
