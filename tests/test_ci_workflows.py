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
        assert f"cmp" in runs and name in runs, name
    for s in steps:
        if "abt runtime run" in s.get("run", ""):
            assert 0 < s.get("timeout-minutes", 0) <= 30, s["name"]
