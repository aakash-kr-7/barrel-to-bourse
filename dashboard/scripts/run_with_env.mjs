// Cross-platform `VAR=value command ...` (PowerShell has no inline env syntax).
//   node scripts/run_with_env.mjs CRN_DASHBOARD_DATA=fixture npm run build
import { spawnSync } from "node:child_process";

const args = process.argv.slice(2);
const env = { ...process.env };
while (args.length && /^[A-Z_][A-Z0-9_]*=/.test(args[0])) {
  const [k, ...v] = args.shift().split("=");
  env[k] = v.join("=");
}
if (!args.length) {
  console.error("usage: run_with_env.mjs NAME=value ... command [args]");
  process.exit(2);
}
const r = spawnSync(args[0], args.slice(1), { env, stdio: "inherit", shell: process.platform === "win32" });
process.exit(r.status ?? 1);
