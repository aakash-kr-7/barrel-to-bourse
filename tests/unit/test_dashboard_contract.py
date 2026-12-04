"""P04: the dashboard data contract, its fixture and the `crn dashboard` command.

* The committed schemas equal what dashboard/schema/build_schemas.py generates.
* The fixture generator is deterministic and reproduces the committed fixture.
* The committed fixture validates against every schema (jsonschema, Python side;
  the node validator and the TS parity tests run in `npm test`).
* Every fact the fixture's results cite exists, and the fixture is watermarked.
* `crn dashboard` is registered with build, validate and fixture.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from crn import paths
from crn.cli import app

SCHEMA_DIR = paths.DASHBOARD_DIR / "schema"
FIXTURE_DIR = paths.DASHBOARD_DIR / "fixtures" / "out"
WATERMARK = "FIXTURE — NOT REAL DATA"


def _load_builder():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location("build_schemas", SCHEMA_DIR / "build_schemas.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_schemas_in_sync_with_builder() -> None:
    mod = _load_builder()
    for name, schema in mod.ALL.items():
        on_disk = (SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8")
        assert on_disk == mod.render(schema), f"{name}.schema.json is stale: rerun build_schemas.py"
    files = json.loads((SCHEMA_DIR / "files.json").read_text(encoding="utf-8"))
    assert files["files"] == mod.FILES


def test_fixture_is_deterministic_and_committed(tmp_path: Path) -> None:
    script = paths.DASHBOARD_DIR / "fixtures" / "make_fixture.py"
    res = subprocess.run(
        [sys.executable, str(script), str(tmp_path)], capture_output=True, text=True, check=False
    )
    assert res.returncode == 0, res.stderr
    produced = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*.json"))
    committed = sorted(p.relative_to(FIXTURE_DIR).as_posix() for p in FIXTURE_DIR.rglob("*.json"))
    assert produced == committed
    for rel in produced:
        assert (tmp_path / rel).read_bytes() == (FIXTURE_DIR / rel).read_bytes(), rel


def test_fixture_validates_against_schemas() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    referencing = pytest.importorskip("referencing")
    resources = []
    for f in SCHEMA_DIR.glob("*.schema.json"):
        s = json.loads(f.read_text(encoding="utf-8"))
        resources.append((s["$id"], referencing.Resource.from_contents(s)))
    registry = referencing.Registry().with_resources(resources)
    files = json.loads((SCHEMA_DIR / "files.json").read_text(encoding="utf-8"))
    for rel, name in files["files"].items():
        path = FIXTURE_DIR / rel
        if not path.exists():
            assert rel in files["optional"], rel
            continue
        schema = registry.contents(f"https://crn.local/schema/{name}.schema.json")
        validator = jsonschema.Draft202012Validator(schema, registry=registry)
        errors = list(validator.iter_errors(json.loads(path.read_text(encoding="utf-8"))))
        assert not errors, f"{rel}: {errors[0].message}"


def test_fixture_is_watermarked_and_fact_ids_resolve() -> None:
    meta = json.loads((FIXTURE_DIR / "meta.json").read_text(encoding="utf-8"))
    assert meta["data_source"] == "fixture" and meta["watermark"] == WATERMARK
    facts = json.loads((FIXTURE_DIR / "facts.json").read_text(encoding="utf-8"))["facts"]
    assert all(f["method"] == WATERMARK for f in facts.values())

    def walk(node: object) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("fact_id", "key_fact_id", "cutoff_fact_id") and isinstance(v, str):
                    assert v in facts, v
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for p in FIXTURE_DIR.rglob("*.json"):
        if p.name != "facts.json":
            walk(json.loads(p.read_text(encoding="utf-8")))


def test_dashboard_command_registered() -> None:
    res = CliRunner().invoke(app, ["dashboard", "--help"])
    assert res.exit_code == 0
    for sub in ("build", "validate", "fixture"):
        assert sub in res.output
