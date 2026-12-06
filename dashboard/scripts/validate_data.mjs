// Validate a dashboard data directory against dashboard/schema/ and the
// cross-file rules in CONTRACT.md §4. Exit 1 on any violation.
//   node scripts/validate_data.mjs            (directory from CRN_DASHBOARD_DATA)
//   node scripts/validate_data.mjs <dir>      (explicit directory)
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import Ajv2020 from "ajv/dist/2020.js";
import addFormats from "ajv-formats";
import { SCHEMA_DIR, resolveDataDir } from "./data_dir.mjs";

const SIZE_BUDGET_BYTES = 6 * 1024 * 1024; // CONTRACT.md §5
const SENTINEL_RE = /⟦F:([^⟧]*)⟧(.*?)⟦\/F⟧/gs;

/** True when `text` shows the fact's interval bound or n, to display rounding. */
function partMatches(fact, part, text) {
  const raw =
    part === "n" ? fact.n : part === "ci_low" ? fact.ci_low : part === "ci_high" ? fact.ci_high : undefined;
  if (raw === null || raw === undefined) return false;
  const shown = Number(text.replace(/[,+%]|pp/g, "").trim());
  if (!Number.isFinite(shown)) return false;
  const value = fact.kind === "probability" ? raw * 100 : raw;
  const decimals = (text.split(".")[1] ?? "").replace(/\D/g, "").length;
  return Math.abs(shown - value) <= 0.5 * 10 ** -decimals + 1e-9;
}

const dir = process.argv[2] ?? resolveDataDir().dir;
const errors = [];
const err = (m) => errors.push(m);

const ajv = new Ajv2020({ allErrors: true, strict: false });
addFormats(ajv);
for (const f of readdirSync(SCHEMA_DIR).filter((n) => n.endsWith(".schema.json"))) {
  ajv.addSchema(JSON.parse(readFileSync(join(SCHEMA_DIR, f), "utf8")));
}
const factId = ajv.getSchema("https://crn.local/schema/common.schema.json").schema.$defs.fact_id;
const FACT_RE = new RegExp(factId.pattern);
const manifest = JSON.parse(readFileSync(join(SCHEMA_DIR, "files.json"), "utf8"));

const data = {};
for (const [file, schemaName] of Object.entries(manifest.files)) {
  const p = join(dir, file);
  if (!existsSync(p)) {
    if (!manifest.optional.includes(file)) err(`${file}: missing`);
    continue;
  }
  let doc;
  try {
    doc = JSON.parse(readFileSync(p, "utf8"));
  } catch (e) {
    err(`${file}: not valid JSON (${e.message})`);
    continue;
  }
  const validate = ajv.getSchema(`https://crn.local/schema/${schemaName}.schema.json`);
  if (!validate(doc)) {
    for (const e of validate.errors.slice(0, 10)) err(`${file}: ${e.instancePath || "/"} ${e.message}`);
  }
  data[file] = doc;
}

// ---- cross-file rules (CONTRACT.md §4) -------------------------------------------
const facts = data["facts.json"]?.facts ?? {};
const meta = data["meta.json"];

function walk(node, path, file) {
  if (Array.isArray(node)) {
    node.forEach((v, i) => walk(v, `${path}/${i}`, file));
    return;
  }
  if (node && typeof node === "object") {
    for (const [k, v] of Object.entries(node)) {
      if ((k === "fact_id" || k === "key_fact_id" || k === "cutoff_fact_id") && typeof v === "string") {
        if (!(v in facts)) err(`${file}${path}/${k}: fact ${v} not in facts.json`);
      }
      if ((k === "fact_ids" || k === "ci_fact_ids") && v && typeof v === "object") {
        for (const id of Object.values(v))
          if (!(id in facts)) err(`${file}${path}/${k}: fact ${id} not in facts.json`);
      }
      walk(v, `${path}/${k}`, file);
    }
    return;
  }
  if (typeof node === "string" && node.includes("⟦F:")) {
    for (const m of node.matchAll(SENTINEL_RE)) {
      const [, ref, text] = m;
      // "id#part" marks an interval bound or n of the fact [D-114]; the page checks
      // its exact text with the TypeScript formatter, this checks its value.
      const [id, part] = ref.split("#");
      if (!FACT_RE.test(id)) err(`${file}${path}: bad sentinel id ${ref}`);
      else if (!(id in facts)) err(`${file}${path}: sentinel fact ${id} not in facts.json`);
      else if (part === undefined) {
        if (facts[id].display !== text)
          err(`${file}${path}: sentinel ${id} text "${text}" != display "${facts[id].display}"`);
      } else if (!partMatches(facts[id], part, text))
        err(`${file}${path}: sentinel ${ref} text "${text}" does not match the fact's ${part}`);
    }
  }
}
for (const [file, doc] of Object.entries(data)) if (file !== "facts.json") walk(doc, "", file);

// facts: key equals id
for (const [k, f] of Object.entries(facts)) if (f.id !== k) err(`facts.json: key ${k} != id ${f.id}`);

// meta: sha256 of facts.json, lock agreement, fixture flags
if (meta && data["facts.json"]) {
  const sha = createHash("sha256")
    .update(readFileSync(join(dir, "facts.json")))
    .digest("hex");
  if (meta.facts_sha256 !== sha)
    err(`meta.json: facts_sha256 ${meta.facts_sha256} != sha256(facts.json) ${sha}`);
  if (meta.n_facts !== Object.keys(facts).length)
    err(`meta.json: n_facts ${meta.n_facts} != ${Object.keys(facts).length}`);
  const lock = data["facts.lock.json"];
  if (meta.frozen && !lock) err("meta.json: frozen=true but facts.lock.json is absent");
  if (lock && lock.sha256 !== sha) err(`facts.lock.json: sha256 ${lock.sha256} != sha256(facts.json)`);
  const isFixture = meta.data_source === "fixture";
  if (isFixture !== (meta.watermark !== null))
    err("meta.json: watermark must be set exactly when data_source = fixture");
  for (const [file, doc] of Object.entries(data)) {
    if (doc?._meta && doc._meta.fixture !== isFixture)
      err(`${file}: _meta.fixture disagrees with meta.data_source`);
  }
}

// column arrays: every array the length of its dates
function checkColumns(file, dates, cols, label) {
  for (const [k, v] of Object.entries(cols)) {
    if (Array.isArray(v) && v.length !== dates.length)
      err(`${file}: ${label}${k} has ${v.length} values for ${dates.length} dates`);
  }
}
const ret = data["returns_daily.json"];
const lev = data["levels_daily.json"];
if (ret) checkColumns("returns_daily.json", ret.dates, ret.columns, "columns.");
if (lev) checkColumns("levels_daily.json", lev.dates, lev.columns, "columns.");
for (const f of ["results/q2_rolling.json", "results/q5_rolling_betas.json"]) {
  const d = data[f];
  if (d) d.series.forEach((s, i) => checkColumns(f, d.dates, s, `series[${i}].`));
}

// returns are 100 ln(L_t / L_t-1) of the levels on the same dates (CONTRACT.md §4.3)
if (ret && lev) {
  if (lev.dates.length !== ret.dates.length + 1)
    err("levels_daily must have exactly one more date (the seed) than returns_daily");
  else {
    for (let i = 0; i < ret.dates.length; i++) {
      if (ret.dates[i] !== lev.dates[i + 1]) {
        err(`returns/levels dates differ at ${i}: ${ret.dates[i]} vs ${lev.dates[i + 1]}`);
        break;
      }
    }
    const map = {
      r_brent_usd: "brent_usd",
      r_brent_inr: "brent_inr",
      r_usdinr: "usdinr",
      r_n50: "n50_tri",
      r_n500: "n500_tri",
    };
    for (const [rc, lc] of Object.entries(map)) {
      let worst = 0;
      const L = lev.columns[lc];
      const r = ret.columns[rc];
      for (let i = 0; i < r.length; i++)
        worst = Math.max(worst, Math.abs(r[i] - 100 * Math.log(L[i + 1] / L[i])));
      if (!(worst <= 1e-9)) err(`returns_daily.${rc} differs from 100 ln(levels.${lc}) by ${worst}`);
    }
    // identity r_brent_inr = r_brent_usd + r_usdinr [D-011]
    let worst = 0;
    const c = ret.columns;
    for (let i = 0; i < c.r_brent_inr.length; i++)
      worst = Math.max(worst, Math.abs(c.r_brent_inr[i] - c.r_brent_usd[i] - c.r_usdinr[i]));
    if (!(worst <= 1e-9)) err(`Brent-INR identity residual ${worst} > 1e-9`);
  }
  if (meta) {
    if (ret.dates[0] < meta.analysis_start) err("returns_daily starts before analysis_start");
    if (ret.dates.at(-1) !== meta.analytical_cutoff) err("returns_daily must end on the analytical cutoff");
  }
}

const committee = data["committee.json"];
if (committee && meta && ret) {
  if (committee.cutoff !== meta.analytical_cutoff) err("committee cutoff differs from the study cutoff");
  if (JSON.stringify(committee.usable_return_dates) !== JSON.stringify(ret.dates))
    err("committee return dates differ from the aligned daily bundle");
}

// size budget
let total = 0;
const walkSize = (d) => {
  for (const n of readdirSync(d)) {
    const p = join(d, n);
    const s = statSync(p);
    if (s.isDirectory()) walkSize(p);
    else if (n.endsWith(".json")) total += s.size;
  }
};
walkSize(dir);
if (total > SIZE_BUDGET_BYTES) err(`total size ${(total / 1e6).toFixed(2)} MB exceeds the 6 MB budget`);

const rel = relative(process.cwd(), dir) || ".";
if (errors.length) {
  for (const e of errors.slice(0, 200)) console.error(`INVALID ${e}`);
  console.error(`validate:data: ${errors.length} problem(s) in ${rel}`);
  process.exit(1);
}
console.log(
  `validate:data: ${Object.keys(data).length} files, ${Object.keys(facts).length} facts, ${(total / 1e6).toFixed(2)} MB, all valid (${rel}${meta?.data_source === "fixture" ? ", FIXTURE" : ""})`,
);
