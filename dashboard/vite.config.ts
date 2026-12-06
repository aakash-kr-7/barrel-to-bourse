// Vite + vite-plugin-singlefile: `npm run build` emits ONE self-contained
// dist/index.html with code, CSS, fonts and data inlined [D-009, D-079].
// Data is injected at build time through the virtual module "virtual:crn-data"
// from the directory chosen by CRN_DASHBOARD_DATA (scripts/data_dir.mjs).
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { defineConfig, type Plugin } from "vitest/config";
import { viteSingleFile } from "vite-plugin-singlefile";
// @ts-expect-error - plain ESM helper shared with the node scripts
import { resolveDataDir, SCHEMA_DIR } from "./scripts/data_dir.mjs";

const VIRTUAL_ID = "virtual:crn-data";
const RESOLVED_ID = "\0" + VIRTUAL_ID;

function crnData(): Plugin {
  return {
    name: "crn-data",
    transformIndexHtml: {
      order: "pre",
      handler(contents) {
        // In the evaluator ZIP, /dashboard/index.html is the offline release.
        const source = join(import.meta.dirname, "source", "index.html");
        return existsSync(source) ? readFileSync(source, "utf8") : contents;
      },
    },
    resolveId(id) {
      return id === VIRTUAL_ID ? RESOLVED_ID : null;
    },
    load(id) {
      if (id !== RESOLVED_ID) return null;
      const { dir } = resolveDataDir() as { dir: string };
      const manifest = JSON.parse(readFileSync(join(SCHEMA_DIR as string, "files.json"), "utf8")) as {
        files: Record<string, string>;
        optional: string[];
      };
      const bundle: Record<string, unknown> = {};
      for (const file of Object.keys(manifest.files)) {
        try {
          bundle[file] = JSON.parse(readFileSync(join(dir, file), "utf8"));
        } catch (e) {
          if (manifest.optional.includes(file)) bundle[file] = null;
          else throw new Error(`crn-data: cannot read ${file} in ${dir}`, { cause: e });
        }
        this.addWatchFile(join(dir, file));
      }
      const brentPath = join(import.meta.dirname, "../build/results/brent_increment/evidence.json");
      if ((bundle["meta.json"] as { data_source: string }).data_source === "real" && existsSync(brentPath)) {
        const raw = readFileSync(brentPath);
        const digest = createHash("sha256").update(raw).digest("hex");
        if (digest !== "ca0bf71fcc6a12703ebfc4f2b5fcb702a1c2ac821b0518f25e445ff2ed861ef3") {
          throw new Error("Brent increment evidence does not match the approved record");
        }
        const { cutoff, primary_dual_vs_fx_only, thresholds } = JSON.parse(raw.toString("utf8"));
        bundle.brentIncrement = { cutoff, primary_dual_vs_fx_only, thresholds };
        this.addWatchFile(brentPath);
      }
      // JSON.parse of one string literal parses faster than an object literal.
      return `export default JSON.parse(${JSON.stringify(JSON.stringify(bundle))});`;
    },
  };
}

export default defineConfig({
  base: "./",
  server: { fs: { allow: [import.meta.dirname, join(import.meta.dirname, "..", "docs", "qa_bank.md")] } },
  plugins: [crnData(), viteSingleFile({ removeViteModuleLoader: true })],
  build: {
    target: "es2022",
    outDir: "dist",
    emptyOutDir: true,
    assetsInlineLimit: 100_000_000,
    cssCodeSplit: false,
    reportCompressedSize: false,
    chunkSizeWarningLimit: 10_000,
  },
  test: {
    include: ["tests/**/*.test.ts"],
    environment: "node",
  },
});
