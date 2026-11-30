"""End-to-end emulator runs with the pinned OpenTofu (provider must already be cached)."""

import json
import re
import subprocess

import pytest

from abt import deploy, guard
from abt.backends import MotoPypi
from abt.egress import EgressGate
from abt.iac import PROVIDER_DIR
from abt.paths import WORK_DIR
from abt.runtime import run_runtime

pytestmark = [pytest.mark.tofu, pytest.mark.opa]


def test_sample_runtime_run_is_correct_isolated_and_deterministic(tmp_path, tofu_ready, opa_path):
    exp = tmp_path / "exp.yaml"
    exp.write_text("name: e2e\ncis_version: 7.0.0\nseed: 1\nbootstrap_resamples: 200\n"
                   "backends: [B-moto-pypi]\nworkers_per_backend: 2\ntime_cap_seconds: 900\n"
                   "fixtures: [iam_password/baseline, iam_password/m-length-8, s3/equiv-account-pab, "
                   "s3/m-pab-dropped]\n")
    out = run_runtime(exp, out_root=tmp_path / "results", log=lambda *_: None)
    scores = json.loads((out / "scores.json").read_text())
    rt = scores["runtime"]
    assert (rt["deploy_success"]["B-moto-pypi"]["k"], rt["deploy_success"]["B-moto-pypi"]["n"]) == (4, 4)
    assert rt["egress"]["B-moto-pypi"]["refused"] == 0
    got = {(r["fixture_id"], r["cis_id"]): r["verdict"] for r in map(json.loads, (out / "verdicts.jsonl").read_text().splitlines())
           if r["tool"] == "ours-runtime@B-moto-pypi"}
    assert got[("iam_password/baseline", "2.8")] == "pass"
    assert got[("iam_password/m-length-8", "2.8")] == "fail"
    assert got[("s3/equiv-account-pab", "3.1.4")] == "pass"
    assert got[("s3/m-pab-dropped", "3.1.4")] == "fail"
    assert got[("s3/equiv-account-pab", "3.2.1")] == "na"
    assert json.loads((out / "deviations.json").read_text()) == []
    before = {n: (out / n).read_text() for n in ("verdicts.jsonl", "scores.json", "deviations.json", "report.md")}
    # Same inputs, fresh emulator: identical outputs, or _write_outputs refuses.
    out2 = run_runtime(exp, out_root=tmp_path / "results", log=lambda *_: None)
    assert out2 == out
    assert before == {n: (out / n).read_text() for n in before}


def test_provider_sends_non_loopback_hosts_to_the_gate(tmp_path, tofu_ready):
    """A provider endpoint that is not loopback must go to the gate and be refused there.

    The host is under .invalid (never resolves), so even if routing were broken the
    request could not reach anything.
    """
    with MotoPypi() as backend, EgressGate(backend.endpoint) as gate:
        work = tmp_path / "w"
        work.mkdir()
        (work / "main.tf").write_text('resource "aws_iam_user" "u" {\n  name = "abt-egress-probe"\n}\n')
        text = deploy.provider_tf(backend.endpoint)
        text = re.sub(r'^(\s+iam\s+= )"[^"]+"$', r'\1"https://iam.amazonaws.com.invalid"', text, flags=re.M)
        (work / "provider.tf").write_text(text)
        (work / ".terraform.lock.hcl").write_bytes((PROVIDER_DIR / ".terraform.lock.hcl").read_bytes())
        env = guard.runtime_env(backend.endpoint, gate.url, home=str(work), extra={
            "TF_PLUGIN_CACHE_DIR": str(WORK_DIR / "plugin-cache"), "TF_IN_AUTOMATION": "1"})
        for cmd in (["init", "-input=false", "-lockfile=readonly", "-backend=false"],
                    ["apply", "-input=false", "-auto-approve", "-no-color"]):
            proc = subprocess.run([str(tofu_ready), *cmd], cwd=work, env=env, capture_output=True, text=True,
                                  timeout=300)
        assert proc.returncode != 0
        assert any(r["method"] == "CONNECT" and r["target"].startswith("iam.amazonaws.com.invalid")
                   for r in gate.refused), gate.refused
