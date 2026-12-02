"""v0.3: an installed abt (wheel, `uv tool install`) works outside the repository.

The wheel must carry the policies, the catalog and the lock files; abt.paths must find
them and keep fetched tools and work files in the per-user cache, not in the current
directory."""

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def wheel(tmp_path_factory):
    if shutil.which("uv") is None:
        pytest.skip("uv not on PATH")
    out = tmp_path_factory.mktemp("dist")
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(out), str(ROOT)], check=True,
                   capture_output=True, text=True, timeout=300)
    return next(out.glob("*.whl"))


def test_wheel_carries_the_data_an_installed_abt_needs(wheel):
    names = set(zipfile.ZipFile(wheel).namelist())
    for required in ("abt/_data/tools.lock.json", "abt/_data/emulators.lock.json",
                     "abt/_data/policies/lib/plan.rego", "abt/_data/policies/cis_7_0/i6_3.rego",
                     "abt/_data/specs/cis/v7.0.0/6.3.yaml", "abt/_data/specs/schema/catalog-entry.schema.json"):
        assert required in names, required
    assert not any(n.startswith("abt/_data/policies/test/") for n in names)
    assert not any("fixtures/" in n for n in names)


def test_installed_layout_outside_the_repository(wheel, tmp_path, opa_path):
    site = tmp_path / "site"
    zipfile.ZipFile(wheel).extractall(site)
    home = tmp_path / "abt-home"
    (home / "tools").mkdir(parents=True)
    for name in ("opa", "opa.sha256"):
        os.symlink(ROOT / ".tools" / name, home / "tools" / name)
    work = tmp_path / "elsewhere"
    work.mkdir()
    env = {k: v for k, v in os.environ.items() if k not in ("ABT_ROOT", "VIRTUAL_ENV")}
    env.update({"PYTHONPATH": str(site), "ABT_HOME": str(home)})
    probe = subprocess.run([sys.executable, "-c", "import abt.paths as p; print(p.INSTALLED, p.ROOT, p.TOOLS_DIR)"],
                           cwd=work, env=env, capture_output=True, text=True, timeout=60)
    installed, root, tools = probe.stdout.split()
    assert installed == "True" and root.startswith(str(site)) and tools == str(home / "tools")
    plan = ROOT / "fixtures" / "iam_password" / "m-length-13" / "plan.json"
    proc = subprocess.run([sys.executable, "-m", "abt.cli", "scan", "iac", str(plan), "--only", "2.8",
                           "--stdout", "md"], cwd=work, env=env, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 1, proc.stderr
    assert "| FAIL | 2.8 |" in proc.stdout
    assert list(work.iterdir()) == []  # nothing written to the current directory
    research = subprocess.run([sys.executable, "-m", "abt.cli", "run", "experiments/v0.1-static.yaml"],
                              cwd=work, env=env, capture_output=True, text=True, timeout=120)
    assert research.returncode == 2 and "needs a clone of the repository" in research.stderr
