"""Jinja2 rendering from the Fact Registry.

Templates call ``{{ f("q1.corr.daily.brent_usd__n50.pearson") }}`` for the
display string and ``fv(...)`` for the raw value (for logic such as
``{% if fv(id) < 0 %}``). In check mode every ``f()`` output is wrapped in
sentinels ``⟦F:<id>⟧ … ⟦/F⟧`` so that ``crn verify numcheck`` can tell a
fact-backed number from a bare one. Release mode renders the plain text.
"""

from __future__ import annotations

from pathlib import Path

import jinja2

from crn.facts import FactStore

SENTINEL_OPEN = "⟦F:"
SENTINEL_OPEN_END = "⟧"
SENTINEL_CLOSE = "⟦/F⟧"


def wrap(fact_id: str, text: str) -> str:
    return f"{SENTINEL_OPEN}{fact_id}{SENTINEL_OPEN_END}{text}{SENTINEL_CLOSE}"


def make_env(
    store: FactStore,
    *,
    check_mode: bool = False,
    template_dirs: list[Path] | None = None,
) -> jinja2.Environment:
    loader: jinja2.BaseLoader = (
        jinja2.FileSystemLoader([str(p) for p in template_dirs])
        if template_dirs
        else jinja2.DictLoader({})
    )
    env = jinja2.Environment(
        loader=loader,
        undefined=jinja2.StrictUndefined,
        autoescape=False,
        keep_trailing_newline=True,
    )

    def f(fact_id: str) -> str:
        text = store.display(fact_id)
        return wrap(fact_id, text) if check_mode else text

    def fv(fact_id: str) -> float | int | str:
        return store.get(fact_id)

    env.globals["f"] = f
    env.globals["fv"] = fv
    return env


def render_string(source: str, store: FactStore, *, check_mode: bool = False) -> str:
    return make_env(store, check_mode=check_mode).from_string(source).render()


def render_file(
    template_path: Path,
    out_path: Path,
    store: FactStore,
    *,
    check_mode: bool = False,
) -> Path:
    env = make_env(store, check_mode=check_mode, template_dirs=[template_path.parent])
    text = env.get_template(template_path.name).render()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8", newline="\n")
    return out_path
