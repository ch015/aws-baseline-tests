"""G0 catalog: load, validate, and (opt-in, network) cross-check against Prowler metadata."""

from __future__ import annotations

import hashlib
import json
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import jsonschema
import yaml

from .paths import SPECS_DIR

CATALOG_DIR = SPECS_DIR / "cis" / "v7.0.0"
SCHEMA = SPECS_DIR / "schema" / "catalog-entry.schema.json"

# Pinned source for the item id list (Apache-2.0). Only ids/flags/check ids are compared.
PROWLER_COMMIT = "4e3e5b3ae31df7f6cd6d7e0c7eba0ae09c1d0b21"  # tag 5.53.0
PROWLER_URL = (
    "https://raw.githubusercontent.com/prowler-cloud/prowler/"
    f"{PROWLER_COMMIT}/prowler/compliance/aws/cis_7.0_aws.json"
)
PROWLER_SHA256 = "c50f0aaed3caf4bd9df74b1a8f899862b087016b2a38cfbf3664bc290ba30bd6"


def _id_key(item_id: str) -> tuple[int, ...]:
    return tuple(int(p) for p in item_id.split("."))


@dataclass(frozen=True)
class Catalog:
    entries: dict[str, dict]

    def ids(self) -> list[str]:
        return sorted(self.entries, key=_id_key)

    def implemented_static(self) -> list[str]:
        return [q for q in self.ids() if self.entries[q]["implemented"]["static"]]

    def __getitem__(self, item_id: str) -> dict:
        return self.entries[item_id]


def load_catalog(directory: Path = CATALOG_DIR) -> Catalog:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    entries: dict[str, dict] = {}
    for path in sorted(directory.glob("*.yaml")):
        entry = yaml.safe_load(path.read_text(encoding="utf-8"))
        errors = sorted(validator.iter_errors(entry), key=lambda e: list(e.path))
        if errors:
            raise ValueError(f"{path.name}: {errors[0].message}")
        if path.stem != entry["id"]:
            raise ValueError(f"{path.name}: file name does not match id {entry['id']}")
        entries[entry["id"]] = entry
    if not entries:
        raise ValueError(f"no catalog entries in {directory}")
    return Catalog(entries)


def crosscheck(catalog: Catalog, *, timeout: float = 60.0) -> list[str]:
    """Download the pinned Prowler mapping and compare ids and flags. Network required."""
    with urllib.request.urlopen(PROWLER_URL, timeout=timeout) as resp:
        raw = resp.read()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != PROWLER_SHA256:
        raise RuntimeError(f"prowler mapping sha256 mismatch: {digest}")
    data = json.loads(raw)
    problems: list[str] = []
    seen = set()
    for req in data["Requirements"]:
        q = req["Id"]
        seen.add(q)
        attrs = req["Attributes"][0]
        entry = catalog.entries.get(q)
        if entry is None:
            problems.append(f"{q}: missing from catalog")
            continue
        if entry["profile"] != attrs["Profile"]:
            problems.append(f"{q}: profile {entry['profile']} != {attrs['Profile']}")
        if entry["cis_assessment"] != attrs["AssessmentStatus"]:
            problems.append(f"{q}: assessment {entry['cis_assessment']} != {attrs['AssessmentStatus']}")
        if entry["section"] != int(attrs["Section"].split()[0]):
            problems.append(f"{q}: section mismatch")
        if entry["prowler_checks"] != list(req["Checks"]):
            problems.append(f"{q}: prowler_checks differ")
    for q in catalog.entries:
        if q not in seen:
            problems.append(f"{q}: not in Prowler mapping")
    return problems
