import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { DASHBOARD_DIR, resolveDataDir } from "./data_dir.mjs";

const { dir } = resolveDataDir();
const html = readFileSync(join(DASHBOARD_DIR, "dist", "index.html"), "utf8");
const meta = JSON.parse(readFileSync(join(dir, "meta.json"), "utf8"));
if (meta.data_source === "real" && meta.frozen && /FIXTURE|UNFROZEN/.test(html)) {
  throw new Error("check_budget: a fixture or unfrozen marker leaked into the frozen HTML");
}
const size = (value) => Buffer.byteLength(value);
const js = [...html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)].map((match) => match[1]).join("");
const data = readdirSync(dir, { recursive: true })
  .filter((file) => file.endsWith(".json"))
  .reduce((bytes, file) => bytes + statSync(join(dir, file)).size, 0);
// The virtual module serializes one JSON string literal. Count its exact
// bytes separately from JS, including its escaping in the inline script.
const opener = /JSON\.parse\((["'`])\{(?:\\?")facts\.json(?:\\?")/.exec(js);
if (!opener) throw new Error("check_budget: embedded dashboard bundle was not found");
const start = opener.index + "JSON.parse(".length;
let end = start + 1;
while (end < js.length && js[end] !== opener[1]) {
  end += js.charCodeAt(end) === 92 ? 2 : 1;
}
if (js[end + 1] !== ")") throw new Error("check_budget: unrecognized embedded data literal");
const dataLiteral = js.slice(start, end + 1);
const budgets = [
  ["HTML", size(html), 8_000_000],
  ["Data", data, 6_000_000],
  ["JS", size(js) - size(dataLiteral), 1_200_000],
];
for (const [label, bytes, limit] of budgets) {
  console.log(
    `check_budget: ${label} ${bytes.toLocaleString("en-US")} / ${limit.toLocaleString("en-US")} bytes`,
  );
  if (bytes > limit) process.exitCode = 1;
}
