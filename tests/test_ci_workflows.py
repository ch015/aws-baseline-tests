"""CI rules (DESIGN §9.4): no secrets, heavy jobs manual only, and the runtime job checks
determinism by running twice (review IMPL-v0.2 m-08)."""

import yaml

from abt.paths import ROOT
from abt.runtime import RUNTIME_OUTPUTS

WF = ROOT / ".github" / "workflows"


def _load(name):
    doc = yaml.safe_load((WF / name).read_text())
    return doc, doc.get("on", doc.get(True))  # PyYAML reads the key `on` as True


def test_no_workflow_uses_secrets():
    for path in WF.glob("*.yml"):
        assert "secrets." not in path.read_text(), path.name


def test_runtime_job_is_manual_and_runs_twice_and_compares():
    doc, on = _load("runtime.yml")
    assert set(on) == {"workflow_dispatch"}
    steps = [s for job in doc["jobs"].values() for s in job["steps"]]
    runs = "\n".join(s.get("run", "") for s in steps)
    assert runs.count("abt runtime run") == 2
    for name in RUNTIME_OUTPUTS:
        assert "cmp" in runs and name in runs, name
    for s in steps:
        if "abt runtime run" in s.get("run", ""):
            assert 0 < s.get("timeout-minutes", 0) <= 30, s["name"]


def test_v03_verify_job_is_manual_and_ci_installs_as_a_tool():
    _, on = _load("verify.yml")
    assert set(on) == {"workflow_dispatch"}
    doc, _ = _load("ci.yml")
    runs = "\n".join(s.get("run", "") for s in doc["jobs"]["install-and-scan"]["steps"])
    assert "uv tool install" in runs and "abt scan iac" in runs and "--print-iam-policy" in runs


def test_every_action_is_pinned_by_commit():
    import re

    for path in WF.glob("*.yml"):
        for ref in re.findall(r"uses:\s*(\S+)", path.read_text()):
            assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", ref), (path.name, ref)
