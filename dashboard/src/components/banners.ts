// FIXTURE and UNFROZEN banners, driven by meta.json (DESIGN_SPEC.md §5.3).
import type { Meta } from "../types/contract";

export function renderBanners(root: HTMLElement, meta: Meta): void {
  if (meta.data_source === "fixture") {
    const b = document.createElement("div");
    b.className = "banner banner--fixture";
    b.setAttribute("role", "alert");
    b.dataset.banner = "fixture";
    const watermark = meta.watermark ?? `${b.dataset.banner.toUpperCase()} — NOT REAL DATA`;
    b.textContent = `⚠ ${watermark}: synthetic numbers for building and testing only.`;
    root.append(b);
  }
  if (!meta.frozen) {
    const b = document.createElement("div");
    b.className = "banner banner--unfrozen";
    b.setAttribute("role", "status");
    b.dataset.banner = "unfrozen";
    b.textContent = `${b.dataset.banner.toUpperCase()}: facts are not yet signed off; numbers may change.`;
    root.append(b);
  }
}
