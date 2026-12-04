// App entry. Scaffold: banners, top bar, headline, footer, and the QA hooks
// on window.__crn. P06 builds the remaining sections per DESIGN_SPEC.md.
import "./styles/fonts.css";
import "./styles/tokens.css";
import "./styles/base.css";
import { data } from "./data/bundle";
import { renderBanners } from "./components/banners";
import { runParityCase } from "./engine";
import { Facts } from "./format/facts";
import { renderHeadline } from "./sections/headline";

declare global {
  interface Window {
    __crn?: {
      ready: boolean;
      mode: () => "signed-off" | "explore";
      factsSha256: string;
      parity: () => ReturnType<typeof runParityCase>[];
      renderMs: number;
    };
  }
}

const t0 = performance.now();
const meta = data["meta.json"];
const facts = new Facts(data["facts.json"]);
const app = document.getElementById("app")!;

function topbar(): HTMLElement {
  const bar = document.createElement("header");
  bar.className = "topbar";
  const inner = document.createElement("div");
  inner.className = "topbar__inner";
  const title = document.createElement("p");
  title.className = "topbar__title";
  title.textContent = meta.title;
  const asof = document.createElement("span");
  asof.className = "topbar__asof";
  asof.textContent = `Data as of ${meta.analytical_cutoff}`;
  const badge = document.createElement("span");
  badge.className = "mode-badge";
  badge.dataset.mode = "signed-off";
  badge.textContent = "Signed-off view";
  inner.append(title, asof, badge);
  bar.append(inner);
  return bar;
}

function footer(): HTMLElement {
  const f = document.createElement("footer");
  f.className = "footer";
  const sha = document.createElement("span");
  sha.className = "num";
  sha.dataset.factsSha256 = meta.facts_sha256;
  sha.textContent = meta.facts_sha256;
  f.append(`facts.json sha256 `, sha, ` · ${meta.n_facts} facts · built ${meta.build_time_ist}`);
  return f;
}

try {
  renderBanners(app, meta);
  app.append(topbar());
  const main = document.createElement("main");
  main.id = "main";
  renderHeadline(main, data["narrative.json"], facts, meta);
  app.append(main, footer());
} catch (e) {
  const box = document.createElement("div");
  box.className = "error-box";
  box.setAttribute("role", "alert");
  box.textContent = `The dashboard could not render: ${e instanceof Error ? e.message : String(e)}`;
  app.append(box);
  throw e;
}

window.__crn = {
  ready: true,
  mode: () => "signed-off",
  factsSha256: meta.facts_sha256,
  parity: () =>
    data["parity_cases.json"].cases.map((c) =>
      runParityCase(
        c,
        data["returns_daily.json"],
        data["levels_daily.json"],
        meta.analytical_cutoff,
        data["parity_cases.json"].tolerance,
      ),
    ),
  renderMs: performance.now() - t0,
};
