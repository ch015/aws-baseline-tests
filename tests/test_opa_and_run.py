"""Tests that need the pinned OPA binary (skipped until `abt tools fetch`)."""

import json
import subprocess

import pytest

from abt.fixtures import load_fixtures
from abt.paths import POLICIES_DIR, ROOT
from abt.run import run_experiment
from abt.runners import OpaRunner

# Static checks cannot decide these: the value is only known after apply.
# They are measured results, kept here so a change in either direction is noticed.
KNOWN_ABSTENTIONS = {
    ("efs/m-enc-unset", "3.3.1"),              # encrypted omitted -> computed
    ("iam_password/m-reuse-unset", "2.9"),     # password_reuse_prevention omitted -> computed
    ("rds/equiv-aurora-defaults", "3.2.3"),    # cluster instance publicly_accessible -> computed
    ("rds/m-minor-cluster-instance", "3.2.3"),
    ("s3/equiv-account-pab", "3.1.1"),         # policy from a data source deferred to apply
}


def test_opa_unit_tests(opa_path):
    proc = subprocess.run([str(opa_path), "test", str(POLICIES_DIR)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_ours_static_against_expectations(opa_path):
    runner = OpaRunner(opa_path)
    mismatches = set()
    for f in load_fixtures():
        for rec in runner.evaluate(f, sorted(f.expected)):
            if rec["verdict"] != f.expected[rec["cis_id"]]:
                assert rec["verdict"] == "na", (f.id, rec)
                mismatches.add((f.id, rec["cis_id"]))
    assert mismatches == KNOWN_ABSTENTIONS


def test_run_is_deterministic_and_baselines_are_sane(opa_path, tmp_path):
    exp = ROOT / "experiments" / "v0.1-static.yaml"
    a = run_experiment(exp, out_root=tmp_path / "a")
    b = run_experiment(exp, out_root=tmp_path / "b")
    assert a.name == b.name
    for name in ("scores.json", "report.md", "verdicts.jsonl"):
        assert (a / name).read_bytes() == (b / name).read_bytes(), name
    scores = json.loads((a / "scores.json").read_text())
    fail, pas = scores["accuracy"]["b0-always-fail"], scores["accuracy"]["b0-always-pass"]
    assert fail["macro_VDR"]["value"] == 1.0 and fail["macro_FPR"]["value"] == 1.0
    assert pas["macro_VDR"]["value"] == 0.0 and pas["macro_FPR"]["value"] == 0.0
    assert len(scores["accuracy"]["ours-static"]["Q_v"]) == 11


def test_verdict_records_are_whitelisted(opa_path, tmp_path):
    out = run_experiment(ROOT / "experiments" / "v0.1-static.yaml", out_root=tmp_path)
    allowed = {"run_id", "fixture_id", "cis_id", "tool", "backend", "verdict",
               "resource_logical_ids", "check_ids"}
    for line in (out / "verdicts.jsonl").read_text().splitlines():
        assert set(json.loads(line)) == allowed


@pytest.mark.checkov
def test_checkov_baseline_runs_offline(opa_path, checkov_available, tmp_path):
    out = run_experiment(ROOT / "experiments" / "v0.1-static.yaml",
                         extra_tools=["b1-checkov-narrow"], out_root=tmp_path)
    scores = json.loads((out / "scores.json").read_text())
    acc = scores["accuracy"]["b1-checkov-narrow"]
    # Researcher map has no Checkov check for these items: reported, not scored (review M-01).
    assert acc["not_covered"] == ["2.16", "3.1.1"]
    assert "2.16" not in acc["Q_v"] and "3.1.1" not in acc["Q_v"]
    assert "2.16" not in scores["common_Q_v"]
    assert scores["errors"] == {}
