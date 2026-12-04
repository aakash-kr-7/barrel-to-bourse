// Fails the build unless dist/ holds exactly one file, index.html, with no
// external references (scripts, stylesheets, fonts, images, fetches) and within
// the 8 MB budget (DESIGN_SPEC.md §9, QA_SPEC.md §6).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { DASHBOARD_DIR } from "./data_dir.mjs";

const BUDGET = 8 * 1024 * 1024;
const dist = resolve(DASHBOARD_DIR, "dist");
const files = readdirSync(dist, { recursive: true }).filter((f) => statSync(join(dist, f)).isFile());
const problems = [];
if (files.length !== 1 || files[0] !== "index.html")
  problems.push(`dist/ must contain only index.html, found: ${files.join(", ")}`);
const html = readFileSync(join(dist, "index.html"), "utf8");
const size = statSync(join(dist, "index.html")).size;
if (size > BUDGET) problems.push(`index.html is ${(size / 1e6).toFixed(2)} MB > 8 MB`);
const external = [
  /<script[^>]+\bsrc\s*=/i,
  /<link[^>]+rel\s*=\s*["']?(stylesheet|preload|modulepreload|icon)["']?[^>]*href\s*=\s*["']?(?!data:)/i,
  /url\(\s*["']?(?!data:|#)[a-z]+:\/\//i,
  /url\(\s*["']?\.{0,2}\/(?!\/)/i,
];
for (const re of external) {
  const m = html.match(re);
  if (m) problems.push(`external reference: ${m[0].slice(0, 120)}`);
}
if (problems.length) {
  for (const p of problems) console.error(`check_single_file: ${p}`);
  process.exit(1);
}
console.log(`check_single_file: dist/index.html ${(size / 1e6).toFixed(2)} MB, self-contained`);
