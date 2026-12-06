"""Jinja2 rendering from the Fact Registry.

Templates call ``{{ f("q1.corr.daily.brent_usd__n50.pearson") }}`` for the
display string and ``fv(...)`` for the raw value (for logic such as
``{% if fv(id) < 0 %}``). In check mode every ``f()`` output is wrapped in
sentinels ``⟦F:<id>⟧ … ⟦/F⟧`` so that ``crn verify numcheck`` can tell a
fact-backed number from a bare one. Release mode renders the plain text.

A fact's own interval bounds and sample size can be shown too [D-114]:
``ci(id)`` renders "95% CI <low> to <high>" (or with a custom label such as
"likely range") and ``nobs(id)`` renders n. In check
mode each part carries a part sentinel ``⟦F:<id>#ci_low⟧ … ⟦/F⟧``; numcheck
re-formats the part from the registered fact and fails on any difference, so a
bound or an n is checked exactly like a display value. ``has``, ``lo`` and
``hi`` serve wording logic only and print nothing.
"""

from __future__ import annotations

from pathlib import Path

import jinja2

from crn.facts import Fact, FactError, FactStore, format_value

SENTINEL_OPEN = "⟦F:"
SENTINEL_OPEN_END = "⟧"
SENTINEL_CLOSE = "⟦/F⟧"
PARTS = ("ci_low", "ci_high", "n")
CI_LABEL = "95% CI"
# Index names contain digits; number-safe AI text inserts them as tokens [D-116].
INDEX_NAMES = {"n500": "Nifty 500", "n50": "Nifty 50"}


def wrap(fact_id: str, text: str) -> str:
    return f"{SENTINEL_OPEN}{fact_id}{SENTINEL_OPEN_END}{text}{SENTINEL_CLOSE}"


def part_display(fact: Fact, part: str) -> str:
    """The display string of one part of a fact: an interval bound or n [D-114]."""
    if part not in PARTS:
        raise FactError(f"{fact.id}: unknown fact part {part!r}; allowed: {', '.join(PARTS)}")
    if part == "n":
        if fact.n is None:
            raise FactError(f"{fact.id}: the fact has no n")
        return f"{int(fact.n):,}"
    bound = fact.ci_low if part == "ci_low" else fact.ci_high
    if bound is None:
        raise FactError(f"{fact.id}: the fact has no confidence interval")
    return format_value(fact.kind, bound)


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

    def part(fact_id: str, name: str) -> str:
        text = part_display(store.fact(fact_id), name)
        return wrap(f"{fact_id}#{name}", text) if check_mode else text

    def ci(fact_id: str, label: str = CI_LABEL) -> str:
        bounds = f"{part(fact_id, 'ci_low')} to {part(fact_id, 'ci_high')}"
        return f"{label} {bounds}" if label else bounds

    def nobs(fact_id: str) -> str:
        return part(fact_id, "n")

    env.globals["f"] = f
    env.globals["fv"] = fv
    env.globals["ci"] = ci
    env.globals["nobs"] = nobs
    env.globals["name"] = lambda key: INDEX_NAMES[key]
    env.globals["has"] = lambda fact_id: fact_id in store
    env.globals["has_ci"] = lambda fact_id: store.fact(fact_id).ci_low is not None
    # interval bounds for wording logic only ("includes zero"); never displayed
    env.globals["lo"] = lambda fact_id: store.fact(fact_id).ci_low
    env.globals["hi"] = lambda fact_id: store.fact(fact_id).ci_high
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
