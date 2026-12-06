"""Number-safe committee commentary: the LLM never writes a digit [D-010, D-116].

Flow (all offline; the model is reached only through a saved agent-session transcript):

1. ``build_request`` renders ``docs/ai/prompts/commentary_v1.md`` with a fact catalog
   (id, plain-English meaning, display, interval, n, kind), the decision-gate statuses,
   the rendered playbook and the required recommendation wording.
2. The session answers with JSON. ``check`` applies five deterministic gates:
   (a) no digit outside a token; (b) every token names a catalog fact (``f``, ``ci``) or an
   index (``name``); (c) the recommendation's action wording matches the gate mapping;
   (d) banned phrases and the owner's wording rules (D-112); (e) the text renders through
   Jinja in check mode and passes numcheck against the frozen registry.
3. ``run`` replays the transcript's attempts in order. A failed attempt is followed by a
   retry carrying the error list (at most two retries); with no further attempt the run
   fails loudly and writes the retry request. The checked draft is written as a template
   (tokens, not numbers) and the human-edited ``docs/commentary.md`` is diffed against it.
"""

from __future__ import annotations

import difflib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import jinja2
import yaml

from crn import paths
from crn.ai.llm_client import load_session, request_sha256
from crn.analysis.common import write_json
from crn.facts import FactStore
from crn.templating import INDEX_NAMES, make_env
from crn.verify import numcheck

VERSION = "commentary_v1"
MAX_RETRIES = 2
N_TAKEAWAYS = (4, 6)

TOKEN_RE = re.compile(r"\{\{\s*(f|ci|name)\(\s*\"([^\"]+)\"(?:\s*,\s*\"[^\"]*\")?\s*\)\s*\}\}")
ANY_TEMPLATE_RE = re.compile(r"\{\{|\}\}|\{%|%\}")
DIGIT_RE = re.compile(r"\d")

HEADLINE = "q5.beta.daily.n500_tri.usdinr_two_factor"
HEADLINE_CI = (
    "headline.key_ci_lo.daily.n500_tri.usdinr_two_factor",
    "headline.key_ci_hi.daily.n500_tri.usdinr_two_factor",
)
GATE_FACT = "decision.holdout.gate_code.n500.primary"
HEDGE_FACT = "decision.holdout.hedge_verdict_code.n500_tri.c_vs_s"
SKILL_FACT = "decision.holdout.downside_verdict_code.n500.holdout"

GATE_NAMES = {3: "ACT", 2: "REVIEW", 1: "MONITOR", 0: "NO-ACTION"}
HEDGE_NAMES = {1: "supported", 0: "inconclusive", -1: "not supported"}

# (c) The recommendation must carry the action the frozen mapping allows and nothing
# stronger. Keys: (gate outcome, hedge supported?). Protocol §3 and §7 [D-062, D-068].
_PRESCRIBE = (
    r"\b(?:we\s+)?(?:recommend|should|must|need to|ought to)\s+(?!not\b|avoid\b|never\b)"
    r"(?:\w+\s+){0,3}"
    r"(?:hedg\w*|rebalanc\w*|sell\w*|short\w*|cut\w*|reduc\w*|buy\w*|trade\w*)"
)
ACTION_RULES: dict[tuple[str, bool], dict[str, list[str]]] = {
    ("ACT", True): {"required": [r"\bhedge\b", r"\bnifty futures\b"], "forbidden": []},
    ("ACT", False): {"required": [r"\bcut equity beta\b", r"\bnifty futures\b"], "forbidden": []},
    ("REVIEW", False): {
        "required": [r"\breview\b", r"\bnot (?:as )?a mechanical rule\b"],
        "forbidden": [_PRESCRIBE],
    },
    ("MONITOR", False): {
        "required": [r"\bmonitor rupee-led stress\b", r"\bno mechanical\b"],
        "forbidden": [_PRESCRIBE, r"\bact on\b"],
    },
    ("NO-ACTION", False): {
        "required": [r"\bno action\b", r"\bmonitor rupee-led stress\b"],
        "forbidden": [_PRESCRIBE, r"\bact on\b", r"\bconvene a review\b"],
    },
}
for _gate in ("REVIEW", "MONITOR", "NO-ACTION"):
    ACTION_RULES[(_gate, True)] = {
        "required": [r"\bhedge\b", r"\bnifty futures\b", r"\bstress signal\b"],
        "forbidden": [],
    }

# (d) AGENTS.md §9.1 and the H3 wording constraints [D-112].
BANNED = [
    (r"\bprov(?:e|es|ed|en|ing)\b", "proves"),
    (r"\bcaus(?:e|es|ed|ing)\b|\bcaused by\b", "causes / caused by"),
    (r"\bdriv(?:e|es|en|ing)\b|\bdrove\b", "drives"),
    (r"\bguarantee(?:d|s)?\b", "guaranteed"),
    (r"\balpha\b", "alpha"),
    (r"\bpredict(?:s|ed|ing|ion|ions|ive)?\b", "predicts"),
    (r"\beffects?\b", "effect (say association)"),
    (r"\bimpact(?:s|ed)?\b", "impact (say association)"),
    (r"\bequal[- ]notional\b", "equal-notional (say: matched to ... development notional)"),
    (r"\b(?:depreciat|appreciat)\w*", "depreciate/appreciate (say weakens/strengthens)"),
    (r"\b(?:tradable|tradeable|exploitable)\b", "tradable"),
    (
        r"\b(?:trade[ds]?|traded|act|acted|execut\w*)\s+(?:\w+\s+){0,3}at the next (?:nse )?open\b",
        "next-open execution claim",
    ),
]
NOT_CRUDE = re.compile(r"\bnot crude\b", re.IGNORECASE)
SIGN_CLAUSE = "crude's association changes sign with the type of shock"
STATIC_HEDGE = re.compile(r"\bstatic hedge\b", re.IGNORECASE)
STATIC_QUALIFIER = "matched to the conditioned hedge's average development notional"


@dataclass
class Draft:
    takeaways: list[dict[str, Any]]
    recommendation: str


@dataclass
class Outcome:
    accepted_attempt: int | None
    errors: list[list[str]] = field(default_factory=list)
    draft: Draft | None = None

    @property
    def retries(self) -> int:
        return 0 if self.accepted_attempt is None else self.accepted_attempt


# --------------------------------------------------------------------------------------
# request
# --------------------------------------------------------------------------------------


def load_glossary(path: Path | None = None) -> dict[str, dict[str, Any]]:
    p = path or (paths.DOCS_DIR / "fact_glossary.yaml")
    with p.open(encoding="utf-8") as fh:
        data: dict[str, dict[str, Any]] = yaml.safe_load(fh)["facts"]
    return data


def catalog(store: FactStore, glossary: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The facts the prompt may cite, with meaning, display, interval, n and kind."""
    rows = []
    for fid, entry in glossary.items():
        if not entry.get("catalog"):
            continue
        fact = store.fact(fid)
        interval = None
        if fact.ci_low is not None:
            env = make_env(store)
            interval = env.from_string('{{ ci("' + fid + '") }}').render()
        rows.append(
            {
                "id": fid,
                "meaning": " ".join(str(entry["meaning"]).split()),
                "display": fact.display,
                "ci": interval,
                "n": fact.n,
                "kind": fact.kind,
            }
        )
    return rows


def gate_status(store: FactStore) -> dict[str, Any]:
    gate = GATE_NAMES[int(store.get(GATE_FACT))]
    hedge = HEDGE_NAMES[int(round(float(store.get(HEDGE_FACT))))]
    skill = "incremental skill" if int(store.get(SKILL_FACT)) == 1 else "no incremental skill"
    passes = [int(store.get(f"decision.holdout.gate_pass.n500.g{i}")) for i in range(1, 7)]
    return {
        "shock_gate": gate,
        "gate_conditions_passed": sum(passes),
        "hedge_test": hedge,
        "downside_model": skill,
        "headline_branch": "A rupee_not_crude",
        "rule": rule_for(gate, hedge == "supported"),
    }


def rule_for(gate: str, hedge_supported: bool) -> dict[str, list[str]]:
    return ACTION_RULES[(gate, hedge_supported)]


def build_request(
    store: FactStore,
    *,
    glossary: dict[str, dict[str, Any]] | None = None,
    docs_dir: Path | None = None,
) -> str:
    """Render the versioned prompt with the catalog, gate statuses and playbook."""
    ddir = docs_dir or paths.DOCS_DIR
    gl = glossary or load_glossary(ddir / "fact_glossary.yaml")
    rel_env = make_env(store, template_dirs=[ddir])
    playbook = rel_env.get_template("playbook.md").render()
    table = "\n".join(line for line in playbook.splitlines() if line.startswith("|"))
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(ddir / "ai" / "prompts")),
        undefined=jinja2.StrictUndefined,
        keep_trailing_newline=True,
        autoescape=False,
    )
    status = gate_status(store)
    return env.get_template(f"{VERSION}.md").render(
        catalog=json.dumps(catalog(store, gl), ensure_ascii=False, indent=1),
        status=status,
        playbook=table,
        index_names=INDEX_NAMES,
    )


def retry_request(request: str, errors: list[str]) -> str:
    listed = "\n".join(f"- {e}" for e in errors)
    return (
        f"{request}\n\n## Your previous answer failed these checks\n\n{listed}\n\n"
        "Return the whole JSON again with every listed problem fixed. Keep everything else."
    )


# --------------------------------------------------------------------------------------
# checks
# --------------------------------------------------------------------------------------


def parse(response: str) -> Draft:
    text = response.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-z]*\n|\n```$", "", text)
    data = json.loads(text)
    if not isinstance(data, list) or len(data) < 2:
        raise ValueError(
            "the answer must be a JSON array of takeaways ending with a recommendation"
        )
    *items, last = data
    if not (isinstance(last, dict) and set(last) == {"recommendation"}):
        raise ValueError('the last element must be {"recommendation": "..."}')
    for item in items:
        if not (isinstance(item, dict) and set(item) == {"takeaway", "fact_ids"}):
            raise ValueError('each takeaway must be {"takeaway": "...", "fact_ids": [...]}')
    return Draft(takeaways=items, recommendation=str(last["recommendation"]))


def _strip_tokens(text: str) -> str:
    return TOKEN_RE.sub(" ", text)


def check(
    draft: Draft, store: FactStore, catalog_ids: set[str], status: dict[str, Any]
) -> list[str]:
    """Return every failure of gates (a)-(e); an empty list means the draft passes."""
    errors: list[str] = []
    texts = [("takeaway " + str(i + 1), t["takeaway"]) for i, t in enumerate(draft.takeaways)]
    texts.append(("recommendation", draft.recommendation))
    lo, hi = N_TAKEAWAYS
    if not lo <= len(draft.takeaways) <= hi:
        errors.append(f"structure: {len(draft.takeaways)} takeaways; write between four and six")

    for label, text in texts:
        bare = _strip_tokens(text)
        # (a) digits outside tokens
        if DIGIT_RE.search(bare):
            errors.append(f"(a) {label}: a digit appears outside a token: {bare.strip()[:90]!r}")
        if ANY_TEMPLATE_RE.search(bare):
            errors.append(f"(b) {label}: a template marker other than f/ci/name tokens")
        # (b) token ids
        for kind, key in TOKEN_RE.findall(text):
            if kind == "name":
                if key not in INDEX_NAMES:
                    errors.append(f"(b) {label}: unknown index name {key!r}")
            elif key not in catalog_ids:
                errors.append(f"(b) {label}: {key!r} is not in the fact catalog")
            elif kind == "ci" and store.fact(key).ci_low is None:
                errors.append(f"(b) {label}: {key!r} has no interval for ci()")
        # (d) banned phrases and wording rules
        low = bare.lower()
        for rx, name in BANNED:
            for m in re.finditer(rx, low):
                before = low[max(0, m.start() - 4) : m.start()]
                if name == "tradable" and before.endswith("not "):
                    continue
                errors.append(f"(d) {label}: banned wording {name!r} ({m.group(0)!r})")
        for m in NOT_CRUDE.finditer(bare):
            if SIGN_CLAUSE not in bare[m.end() : m.end() + 260].lower().replace("’", "'"):
                errors.append(f"(d) {label}: 'not crude' must be followed by '{SIGN_CLAUSE}'")
        if STATIC_HEDGE.search(bare) and STATIC_QUALIFIER not in low.replace("’", "'"):
            errors.append(f"(d) {label}: name the static hedge '{STATIC_QUALIFIER}'")
        ids = {key for _, key in TOKEN_RE.findall(text)}
        if HEADLINE in ids:
            has_ci = (("ci", HEADLINE) in TOKEN_RE.findall(text)) or all(
                c in ids for c in HEADLINE_CI
            )
            if not has_ci or "descriptive" not in low:
                errors.append(
                    f"(d) {label}: the headline number needs its interval and the word "
                    "'descriptive' in the same paragraph"
                )

    for i, t in enumerate(draft.takeaways):
        used = {key for kind, key in TOKEN_RE.findall(t["takeaway"]) if kind != "name"}
        if set(t["fact_ids"]) != used:
            errors.append(
                f"(b) takeaway {i + 1}: fact_ids {sorted(t['fact_ids'])} do not match the "
                f"tokens used {sorted(used)}"
            )

    # (c) recommendation wording against the gate mapping
    rule = status["rule"]
    rec = _strip_tokens(draft.recommendation).lower()
    for rx in rule["required"]:
        if not re.search(rx, rec):
            errors.append(f"(c) recommendation: required wording missing ({rx})")
    for rx in rule["forbidden"]:
        hit = re.search(rx, rec)
        if hit:
            errors.append(
                f"(c) recommendation: action stronger than the gates allow ({hit.group(0)!r})"
            )

    # (e) render in check mode and numcheck against the registry
    try:
        rendered = make_env(store, check_mode=True).from_string(draft_markdown(draft)).render()
    except Exception as exc:  # noqa: BLE001 - any render failure is a gate failure
        errors.append(f"(e) render failed: {type(exc).__name__}: {exc}")
    else:
        res = numcheck.scan_text(rendered, filename="commentary_draft.md", store=store)
        errors.extend(f"(e) numcheck: {v}" for v in res.violations)
        errors.extend(f"(e) numcheck: {e}" for e in res.sentinel_errors)
    return errors


def draft_markdown(draft: Draft) -> str:
    lines = ["# What this means for the committee", "", "## Takeaways", ""]
    lines += [f"- {' '.join(t['takeaway'].split())}" for t in draft.takeaways]
    lines += ["", "## Recommendation", "", " ".join(draft.recommendation.split()), ""]
    return "\n".join(lines)


# --------------------------------------------------------------------------------------
# replay
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class CommentaryPaths:
    docs_dir: Path = paths.DOCS_DIR

    @property
    def transcript(self) -> Path:
        return self.docs_dir / "ai" / "transcripts" / f"{VERSION}.json"

    @property
    def request_file(self) -> Path:
        return self.docs_dir / "ai" / "transcripts" / f"{VERSION}.request.md"

    @property
    def retry_file(self) -> Path:
        return self.docs_dir / "ai" / "transcripts" / f"{VERSION}.retry.md"

    @property
    def cache(self) -> Path:
        return self.docs_dir / "ai" / "cache" / f"{VERSION}.json"

    @property
    def draft(self) -> Path:
        return self.docs_dir / "ai" / "commentary_draft.md"

    @property
    def final(self) -> Path:
        return self.docs_dir / "commentary.md"

    @property
    def diff(self) -> Path:
        return self.docs_dir / "ai" / "commentary_edit_diff.md"


class CommentaryError(RuntimeError):
    """The commentary failed its gates after the allowed retries, or its inputs changed."""


def write_request(store: FactStore, p: CommentaryPaths | None = None) -> Path:
    cp = p or CommentaryPaths()
    req = build_request(store, docs_dir=cp.docs_dir)
    cp.request_file.parent.mkdir(parents=True, exist_ok=True)
    cp.request_file.write_text(req, encoding="utf-8", newline="\n")
    return cp.request_file


def evaluate(
    attempts: list[str], store: FactStore, catalog_ids: set[str], status: dict[str, Any]
) -> Outcome:
    out = Outcome(accepted_attempt=None)
    for i, response in enumerate(attempts[: MAX_RETRIES + 1]):
        try:
            draft = parse(response)
        except (ValueError, json.JSONDecodeError) as exc:
            out.errors.append([f"format: {exc}"])
            continue
        errs = check(draft, store, catalog_ids, status)
        out.errors.append(errs)
        if not errs:
            out.accepted_attempt = i
            out.draft = draft
            break
    return out


def run(store: FactStore, p: CommentaryPaths | None = None) -> Outcome:
    """Replay the saved session, apply the gates, write cache, draft and edit diff."""
    cp = p or CommentaryPaths()
    session, transcript_sha = load_session(cp.transcript, VERSION)
    request = build_request(store, docs_dir=cp.docs_dir)
    if session["request"] != request:
        write_request(store, cp)
        raise CommentaryError(
            "the saved request differs from the request the code renders now (facts, glossary, "
            f"playbook or prompt changed); a new session answer is needed: {cp.request_file}"
        )
    attempts = [str(a["response"]) for a in session["attempts"]]
    gl = load_glossary(cp.docs_dir / "fact_glossary.yaml")
    ids = {row["id"] for row in catalog(store, gl)}
    status = gate_status(store)
    out = evaluate(attempts, store, ids, status)
    if out.draft is None:
        last = out.errors[-1] if out.errors else ["no attempt in the transcript"]
        if len(out.errors) <= MAX_RETRIES:
            cp.retry_file.write_text(retry_request(request, last), encoding="utf-8", newline="\n")
            raise CommentaryError(
                f"attempt {len(out.errors)} failed {len(last)} check(s); retry request written "
                f"to {cp.retry_file}:\n  " + "\n  ".join(last)
            )
        raise CommentaryError(
            "commentary failed after the maximum retries:\n  " + "\n  ".join(last)
        )
    write_json(
        cp.cache,
        {
            "provider": session["provider"],
            "model": session["model"],
            "prompt_version": VERSION,
            "request_sha256": request_sha256(
                str(session["model"]), dict(session.get("params") or {}), request
            ),
            "transcript_sha256": transcript_sha,
            "attempts": [{"attempt": i + 1, "errors": e} for i, e in enumerate(out.errors)],
            "accepted_attempt": out.accepted_attempt + 1,  # type: ignore[operator]
            "retries": out.retries,
            "draft": {
                "takeaways": out.draft.takeaways,
                "recommendation": out.draft.recommendation,
            },
        },
    )
    draft_text = draft_markdown(out.draft)
    cp.draft.write_text(draft_text, encoding="utf-8", newline="\n")
    if not cp.final.exists():
        cp.final.write_text(draft_text, encoding="utf-8", newline="\n")
    write_diff(cp)
    return out


def write_diff(cp: CommentaryPaths) -> Path:
    """Record the human edit: LLM draft (checked) to the final commentary template."""
    a = cp.draft.read_text(encoding="utf-8").splitlines()
    b = cp.final.read_text(encoding="utf-8").splitlines()
    diff = list(
        difflib.unified_diff(a, b, "docs/ai/commentary_draft.md", "docs/commentary.md", lineterm="")
    )
    body = "\n".join(diff) if diff else "(no edits: the final text equals the checked draft)"
    text = (
        "# Commentary edit record: checked LLM draft to final text\n\n"
        "Generated by `uv run crn ai commentary` from the two files below. The draft is the\n"
        "session answer that passed all five gates; the final file is the edited template\n"
        "the dashboard and the rendered docs use. Both hold fact tokens, not numbers. The\n"
        "final text passes the same gates when `crn docs` renders and number-checks it.\n\n"
        "```diff\n" + body + "\n```\n"
    )
    cp.diff.write_text(text, encoding="utf-8", newline="\n")
    return cp.diff


def check_final(store: FactStore, p: CommentaryPaths | None = None) -> list[str]:
    """Gate the edited commentary: the same wording, action and numcheck rules as the draft."""
    cp = p or CommentaryPaths()
    text = cp.final.read_text(encoding="utf-8")
    m = re.search(r"## Takeaways\s*\n(.*?)\n## Recommendation\s*\n(.*)", text, re.S)
    if not m:
        return ["final commentary must keep the Takeaways and Recommendation sections"]
    items = [line[2:].strip() for line in m.group(1).splitlines() if line.startswith("- ")]
    takeaways = [
        {"takeaway": t, "fact_ids": sorted({k for kd, k in TOKEN_RE.findall(t) if kd != "name"})}
        for t in items
    ]
    draft = Draft(takeaways=takeaways, recommendation=" ".join(m.group(2).split()))
    gl = load_glossary(cp.docs_dir / "fact_glossary.yaml")
    ids = {row["id"] for row in catalog(store, gl)}
    return check(draft, store, ids, gate_status(store))
