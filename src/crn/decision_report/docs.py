"""Render the decision summary and the downside model card from facts [D-101].

Both are Jinja templates in docs/ that read numbers only through ``f()``; the
extra global ``has(id)`` lets a template say "undefined" when a statistic had
no data (the fact sink skips non-finite values), and ``lo(id)``/``hi(id)`` give a
fact's interval bounds for wording logic only. Output goes to build/rendered/
(plain) and build/rendered_check/ (numcheck sentinels).
"""

from __future__ import annotations

from pathlib import Path

from crn import paths
from crn.facts import FactStore
from crn.templating import make_env

DECISION_DOCS = ("results_decision.md", "model_card_downside.md")


def render(
    store: FactStore,
    *,
    docs_dir: Path | None = None,
    build_dir: Path | None = None,
    names: tuple[str, ...] = DECISION_DOCS,
) -> list[Path]:
    ddir = docs_dir or paths.DOCS_DIR
    bdir = build_dir or paths.BUILD_DIR
    out: list[Path] = []
    for check, folder in ((False, "rendered"), (True, "rendered_check")):
        env = make_env(store, check_mode=check, template_dirs=[ddir])
        env.globals["has"] = lambda fid: fid in store
        # interval bounds for wording logic only ("includes zero"); never displayed
        env.globals["lo"] = lambda fid: store.fact(fid).ci_low
        env.globals["hi"] = lambda fid: store.fact(fid).ci_high
        for name in names:
            text = env.get_template(name).render()
            p = bdir / folder / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8", newline="\n")
            out.append(p)
    return out
