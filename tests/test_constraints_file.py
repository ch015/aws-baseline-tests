"""constraints.txt pins every transitive dependency of the tool to uv.lock (review v0.3
m-06): `uv tool install` does not read uv.lock, so without it botocore, werkzeug,
cryptography and the rest resolve to whatever is newest at install time."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXPORT = ["uv", "export", "--frozen", "--no-hashes", "--no-dev", "--no-emit-project", "--format", "requirements-txt"]


def _pins(text: str) -> list[str]:
    return [ln for ln in text.splitlines() if ln and not ln.lstrip().startswith("#")]


def test_constraints_file_exists_and_pins_exact_versions():
    pins = _pins((ROOT / "constraints.txt").read_text())
    assert pins and all("==" in p for p in pins)
    names = {p.split("==")[0] for p in pins}
    assert {"boto3", "botocore", "moto", "werkzeug", "cryptography", "xmltodict"} <= names


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")
def test_constraints_file_matches_uv_lock():
    out = subprocess.run(EXPORT, cwd=ROOT, capture_output=True, text=True, timeout=120, check=True).stdout
    assert _pins(out) == _pins((ROOT / "constraints.txt").read_text()), \
        "regenerate: " + " ".join(EXPORT) + " -o constraints.txt"


def test_readme_shows_the_pinned_install():
    text = (ROOT / "README.md").read_text()
    assert "uv tool install --constraints" in text and "constraints.txt" in text
