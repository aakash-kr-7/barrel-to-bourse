"""Check fact coverage in rendered dashboard text and scan the language."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright
from qa_common import arguments, input_folder, report

from crn import paths
from crn.verify.parity import fact_mismatches, isolated_html, offline_page, read_json

BANNED = (
    r"proves",
    r"causes",
    r"caused by",
    r"drives",
    r"guaranteed",
    r"alpha",
    r"predicts",
    r"urals discount of \$5\.60",
    r"nifty 50\s*=\s*49\.00% of free-float market cap",
    r"nifty 50\s*[≈~]\s*54\.5% of nifty 500",
    r"nifty 500 tri/pri 5-year cagrs of 12\.18%\s*/\s*10\.52%",
    r"rbi moved to transaction-based reference rate on 2 may 2016",
    r"forward-fill attenuates correlation by 8%",
    r"brent variance is 47[×x] fx variance",
)
SCANNER = re.compile(r"(?<!\w)(?:" + "|".join(BANNED) + r")(?!\w)", re.IGNORECASE)


def check(html: Path, out: Path, fixture: bool) -> int:
    """Extract signed-off text and apply number, language and FX checks."""
    folder = input_folder(fixture)
    meta = read_json(folder / "meta.json")
    facts = folder / "facts.json"
    registry = read_json(facts)["facts"]
    with (
        isolated_html(html) as url,
        sync_playwright() as pw,
        offline_page(pw.chromium, url + "#headline") as (page, requests, errors),
    ):
        page.evaluate("window.__crn.prepare()")
        page.locator(".section-slot").evaluate_all("nodes => nodes.forEach(n => n.hidden = false)")
        page.locator("details").evaluate_all("nodes => nodes.forEach(n => n.open = true)")
        page.wait_for_function("""[...document.querySelectorAll('.chart details')]
          .every(n => n.querySelector('table') || n.querySelector('.error-box'))""")
        mismatches, _, _ = fact_mismatches(page, registry)
        render: dict[str, Any] = page.evaluate(
            """({phrase, provenance, displays}) => {
          const main = document.querySelector('main');
          const full = document.body.innerText;
          const fx = [...main.querySelectorAll('section')].filter(n =>
            n.innerText.includes('USD/INR') && !n.innerText.includes(phrase)
          ).map(n => n.id);
          const clone = document.body.cloneNode(true);
          clone.querySelectorAll('[data-chart-data],script,style,[hidden]')
            .forEach(n => n.remove());
          const invalidProvenance = [];
          clone.querySelectorAll('[data-provenance]').forEach(n => {
            if (Object.hasOwn(provenance, n.dataset.provenance)
                && n.textContent === provenance[n.dataset.provenance]) {
              n.remove();
            } else invalidProvenance.push(n.textContent);
          });
          clone.querySelectorAll('[data-fact-id]').forEach(n => {
            const id = n.dataset.factId;
            // The interval's visible bounds were checked by Python above.
            // Numcheck's sentinel format accepts the registry display only.
            const part = n.dataset.factPart;
            const text = part === 'ci' ? displays[id] : n.textContent;
            const ref = part && part !== 'ci' ? id + '#' + part : id;
            n.replaceWith(document.createTextNode('⟦F:' + ref + '⟧' + text + '⟦/F⟧'));
          });
          const host = document.createElement('div');
          host.append(...clone.childNodes);
          document.body.append(host);
          const text = host.innerText;
          host.remove();
          return {full, fx, text, invalidProvenance};
        }""",
            {
                "phrase": meta["fx_sign_phrase"],
                "provenance": {
                    key: meta[key] or "Unavailable"
                    for key in ("facts_sha256", "build_time_ist", "git_commit")
                },
                "displays": {key: value["display"] for key, value in registry.items()},
            },
        )
        browser_errors = [*requests, *errors, *page.locator(".error-box").all_text_contents()]
    out.mkdir(parents=True, exist_ok=True)
    text = out / "dom_text.md"
    text.write_text(render["text"] + "\n", encoding="utf-8", newline="\n")
    result = subprocess.run(
        ["uv", "run", "crn", "verify", "numcheck", str(text), "--facts", str(facts)],
        cwd=paths.ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONUTF8": "1"},
        check=False,
    )
    banned = [match.group(0) for match in SCANNER.finditer(render["full"])]
    ok = result.returncode == 0 and not (
        banned or render["fx"] or browser_errors or mismatches or render["invalidProvenance"]
    )
    return report(
        out,
        "domtext",
        {
            "ok": ok,
            "numcheck_exit_code": result.returncode,
            "numcheck_output": result.stdout + result.stderr,
            "banned": banned,
            "fx_missing": render["fx"],
            "browser_errors": browser_errors,
            "fact_mismatches": mismatches,
            "invalid_provenance": render["invalidProvenance"],
        },
        f"numcheck exit {result.returncode}; {len(banned)} banned phrases; "
        f"{len(render['fx'])} FX gaps",
    )


if __name__ == "__main__":
    args = arguments(__doc__ or "DOM text check").parse_args()
    raise SystemExit(check(args.html, args.out, args.fixture))
