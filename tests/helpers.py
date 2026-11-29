"""Shared helpers for tests that need an isolated copy of the repository."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from abt.paths import ROOT

COPY = ("specs", "fixtures", "policies", "experiments", "tools.lock.json")


def repo_copy(tmp_path: Path) -> Path:
    """Copy the inputs abt reads into tmp_path/repo; link the fetched tools."""
    dst = tmp_path / "repo"
    dst.mkdir()
    for name in COPY:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, dst / name)
        else:
            shutil.copy(src, dst / name)
    (dst / ".tools").symlink_to(ROOT / ".tools")
    return dst


def abt(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    env = {**os.environ, "ABT_ROOT": str(root)}
    proc = subprocess.run([sys.executable, "-m", "abt.cli", *args], cwd=root, env=env,
                          capture_output=True, text=True, timeout=600)
    if check and proc.returncode != 0:
        raise AssertionError(proc.stdout + proc.stderr)
    return proc


def run_and_manifest(root: Path) -> dict:
    proc = abt(root, "run", "experiments/v0.1-static.yaml")
    outdir = Path(proc.stdout.strip().splitlines()[-1].removeprefix("results: "))
    return json.loads((outdir / "manifest.json").read_text())
