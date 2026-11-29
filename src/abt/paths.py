"""Repository-relative paths. All commands run from the repository root."""

from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    env = os.environ.get("ABT_ROOT")
    if env:
        return Path(env).resolve()
    here = Path(__file__).resolve()
    for parent in [Path.cwd(), *here.parents]:
        if (parent / "tools.lock.json").is_file() and (parent / "specs").is_dir():
            return parent
    raise RuntimeError("cannot find repository root (tools.lock.json); run from the repo")


ROOT = repo_root()
TOOLS_DIR = ROOT / ".tools"
WORK_DIR = ROOT / ".work"
RESULTS_DIR = ROOT / "results"
SPECS_DIR = ROOT / "specs"
POLICIES_DIR = ROOT / "policies"
FIXTURES_DIR = ROOT / "fixtures"
