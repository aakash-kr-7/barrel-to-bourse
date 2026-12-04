// Resolves which data directory a build or test reads [D-080].
//   CRN_DASHBOARD_DATA unset or "real" -> <repo>/build/dashboard_data (P05 export)
//   CRN_DASHBOARD_DATA = "fixture"     -> dashboard/fixtures/out (synthetic, red banner)
//   CRN_DASHBOARD_DATA = <path>        -> that directory (QA and tests only)
// There is no silent fallback: a missing real directory fails the build.
import { existsSync } from "node:fs";
import { dirname, isAbsolute, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const DASHBOARD_DIR = resolve(dirname(fileURLToPath(import.meta.url)), "..");
export const REPO_DIR = resolve(DASHBOARD_DIR, "..");
export const SCHEMA_DIR = resolve(DASHBOARD_DIR, "schema");

export function resolveDataDir(env = process.env) {
  const v = (env.CRN_DASHBOARD_DATA ?? "real").trim();
  let dir;
  let kind;
  if (v === "" || v === "real") {
    dir = resolve(REPO_DIR, "build", "dashboard_data");
    kind = "real";
  } else if (v === "fixture") {
    dir = resolve(DASHBOARD_DIR, "fixtures", "out");
    kind = "fixture";
  } else {
    dir = isAbsolute(v) ? v : resolve(process.cwd(), v);
    kind = "path";
  }
  if (!existsSync(dir)) {
    const hint =
      kind === "real"
        ? "run `uv run crn dashboard export` (P05) or build the fixture with `npm run build:fixture`"
        : "run `uv run python dashboard/fixtures/make_fixture.py`";
    throw new Error(`dashboard data directory not found: ${dir} (${hint})`);
  }
  return { dir, kind };
}
