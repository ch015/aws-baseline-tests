"""Tests that need the pinned OPA binary (skipped until `abt tools fetch`)."""

import json
import subprocess

import pytest

from abt.fixtures import load_fixtures
from abt.paths import POLICIES_DIR, ROOT
from abt.run import run_experiment
from abt.runners import OpaRunner

# Fixture/item pairs where ours-static disagrees with the reviewed expectation (review m-05).
# Each entry is classified:
#   static-undecidable: the plan does not carry enough information; the verdict must be `na`.
#   policy-gap: the plan carries the information but the policy does not judge it yet.
#               Tested as strict xfail, so fixing the policy forces removing the entry.
KNOWN_DISAGREEMENTS = {
    ("efs/m-enc-unset", "3.3.1"): ("static-undecidable",
        "encrypted omitted; CreateFileSystem documents no default "
        "(https://docs.aws.amazon.com/efs/latest/ug/API_CreateFileSystem.html)"),
    ("iam_password/m-reuse-unset", "2.9"): ("policy-gap", "omitted -> AWS default 0 (UpdateAccountPasswordPolicy)"),
    ("rds/equiv-aurora-defaults", "3.2.3"): ("policy-gap", "omitted -> Aurora default false (CreateDBInstance)"),
    ("rds/m-minor-cluster-instance", "3.2.3"): ("policy-gap", "omitted -> Aurora default false"),
    ("rds/m-public-aurora-default-subnet", "3.2.3"): ("policy-gap", "omitted + subnet group 'default' -> true"),
    ("s3/equiv-account-pab", "3.1.1"): ("policy-gap", "policy comes from a data source; its configuration is in the plan"),
    ("s3/equiv-lowercase-key", "3.1.1"): ("policy-gap", "condition keys are case-insensitive"),
    ("s3/equiv-boolifexists", "3.1.1"): ("policy-gap", "BoolIfExists form not recognised"),
    ("iam_principals/m-admin-role-inline-block", "2.14"): ("policy-gap", "aws_iam_role.inline_policy not judged"),
    ("iam_principals/m-admin-role-managed-arns", "2.14"): ("policy-gap", "aws_iam_role.managed_policy_arns not judged"),
    ("iam_principals/m-admin-role-attach-exclusive", "2.14"): ("policy-gap", "*_policy_attachments_exclusive not judged"),
    ("iam_principals/m-user-attach-exclusive", "2.13"): ("policy-gap", "user exclusive attachments not judged"),
}

POLICY_GAPS = sorted(k for k, (kind, _) in KNOWN_DISAGREEMENTS.items() if kind == "policy-gap")


def test_opa_unit_tests(opa_path):
    proc = subprocess.run([str(opa_path), "test", str(POLICIES_DIR)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def _ours_static_verdicts(opa_path):
    runner = OpaRunner(opa_path)
    out = {}
    for f in load_fixtures():
        for rec in runner.evaluate(f, sorted(f.expected)):
            out[(f.id, rec["cis_id"])] = (rec["verdict"], f.expected[rec["cis_id"]])
    return out


def test_ours_static_against_expectations(opa_path):
    for key, (got, want) in _ours_static_verdicts(opa_path).items():
        if got == want:
            assert key not in KNOWN_DISAGREEMENTS or KNOWN_DISAGREEMENTS[key][0] == "policy-gap", key
            continue
        assert key in KNOWN_DISAGREEMENTS, (key, got, want)
        if KNOWN_DISAGREEMENTS[key][0] == "static-undecidable":
            assert got == "na", (key, got)


@pytest.mark.parametrize("key", [pytest.param(k, marks=pytest.mark.xfail(strict=True, reason=KNOWN_DISAGREEMENTS[k][1]),
                                              id=f"{k[0]}:{k[1]}") for k in POLICY_GAPS])
def test_policy_gap_still_open(opa_path, key):
    got, want = _ours_static_verdicts(opa_path)[key]
    assert got == want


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
