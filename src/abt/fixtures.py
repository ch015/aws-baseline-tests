"""G1/G2 fixtures: one directory per fixture with main.tf, expected.yaml and plan.json."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import jsonschema
import yaml

from .paths import FIXTURES_DIR, SPECS_DIR

SCHEMA = SPECS_DIR / "schema" / "expected.schema.json"


@dataclass(frozen=True)
class Fixture:
    id: str  # "<family>/<name>"
    path: Path
    expected_doc: dict = field(repr=False)

    @property
    def family(self) -> str:
        return self.id.split("/")[0]

    @property
    def name(self) -> str:
        return self.id.split("/")[1]

    @property
    def kind(self) -> str:
        return self.expected_doc["kind"]

    @property
    def expected(self) -> dict[str, str]:
        return self.expected_doc["expected"]

    @property
    def parent_id(self) -> str | None:
        parent = self.expected_doc.get("parent")
        return f"{self.family}/{parent}" if parent else None

    @property
    def main_tf(self) -> Path:
        return self.path / "main.tf"

    @property
    def plan_json(self) -> Path:
        return self.path / "plan.json"

    @cached_property
    def plan(self) -> dict:
        return json.loads(self.plan_json.read_text(encoding="utf-8"))


def load_fixtures(root: Path = FIXTURES_DIR) -> list[Fixture]:
    validator = jsonschema.Draft202012Validator(json.loads(SCHEMA.read_text(encoding="utf-8")))
    out: list[Fixture] = []
    for exp_path in sorted(root.glob("*/*/expected.yaml")):
        doc = yaml.safe_load(exp_path.read_text(encoding="utf-8"))
        errors = list(validator.iter_errors(doc))
        if errors:
            raise ValueError(f"{exp_path}: {errors[0].message}")
        fixture_dir = exp_path.parent
        fid = f"{fixture_dir.parent.name}/{fixture_dir.name}"
        out.append(Fixture(fid, fixture_dir, doc))
    ids = {f.id for f in out}
    for f in out:
        if f.parent_id and f.parent_id not in ids:
            raise ValueError(f"{f.id}: parent {f.parent_id} does not exist")
    return out
