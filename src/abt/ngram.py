"""CIS phrase overlap check (DESIGN §3.4-2).

Compares repository text with a CIS reference text kept only on the user's machine
(e.g. text extracted from the CIS PDF, or the CIS text fields of a pinned Prowler
mapping). Fails when a run of N or more consecutive words matches. The reference is
never committed (cis-reference/ is gitignored).
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import urllib.request
from pathlib import Path

_WORD = re.compile(r"[a-z0-9]+(?:['’][a-z]+)?")
TEXT_SUFFIXES = {".md", ".yaml", ".yml", ".rego", ".py", ".tf", ".txt", ".json", ".toml", ".cff"}
# Fields of Prowler's CIS mapping that hold benchmark text.
PROWLER_TEXT_FIELDS = ("Description", "RationaleStatement", "ImpactStatement", "RemediationProcedure",
                       "AuditProcedure", "AdditionalInformation", "DefaultValue")


def words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def ngrams(tokens: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


def reference_texts(path: Path) -> list[str]:
    files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
    texts = []
    for f in files:
        raw = f.read_text(encoding="utf-8", errors="ignore")
        if f.suffix == ".json":
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                texts.append(raw)
                continue
            for req in data.get("Requirements", []):
                texts.append(req.get("Description", ""))
                for attr in req.get("Attributes", []):
                    texts.extend(str(attr.get(k, "")) for k in PROWLER_TEXT_FIELDS)
        else:
            texts.append(raw)
    return texts


def repo_files(root: Path) -> list[Path]:
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True,
                             timeout=30, check=True).stdout.decode("utf-8")
        files = [root / p for p in out.split("\0") if p]
    except (OSError, subprocess.SubprocessError):
        files = [p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts]
    return [p for p in files if p.suffix in TEXT_SUFFIXES and p.name != "plan.json"]


def find_overlaps(reference: list[str], targets: dict[str, str], n: int = 12) -> list[tuple[str, str]]:
    ref = set()
    for text in reference:
        ref |= ngrams(words(text), n)
    hits = []
    for name, text in sorted(targets.items()):
        for gram in sorted(ngrams(words(text), n) & ref):
            hits.append((name, " ".join(gram)))
    return hits


def fetch_prowler_reference(dest: Path, *, url: str, sha256: str, timeout: float = 60.0) -> Path:
    """Download the pinned Prowler CIS mapping as a phrase-check reference (network).

    The file holds CIS text, so it is written only to a gitignored work directory and
    never committed or redistributed. The SHA-256 must match the pin.
    """
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        raw = resp.read()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != sha256:
        raise RuntimeError(f"reference sha256 mismatch: expected {sha256}, got {digest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    return dest
