"""M-02, m-03, m-04: runner failures must surface as `error`, never as silent `na`."""

import shutil
import stat

import pytest

from abt.fixtures import Fixture, load_fixtures
from abt.paths import POLICIES_DIR
from abt.runners import CheckovRunner, OpaRunner


def _fixture(fid="rds/m-enc-false"):
    return next(f for f in load_fixtures() if f.id == fid)


def _fake_checkov(tmp_path, monkeypatch, body):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    exe = bindir / "checkov"
    exe.write_text("#!/bin/sh\n" + body + "\n")
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{bindir}:/usr/bin:/bin")
    return exe


@pytest.mark.parametrize("body", [
    "exit 2",                                   # crashed, no output
    "echo 'WARNING: something'; exit 0",        # not JSON
])
def test_checkov_failure_is_error_not_na(tmp_path, monkeypatch, body):
    _fake_checkov(tmp_path, monkeypatch, body)
    runner = CheckovRunner("narrow")
    recs = {r["cis_id"]: r["verdict"] for r in runner.evaluate(_fixture(), ["3.2.1", "3.2.2"])}
    assert recs == {"3.2.1": "error", "3.2.2": "error"}
    assert runner.error_log, "the failure cause must be kept"


def test_checkov_exit_1_with_findings_is_parsed(tmp_path, monkeypatch):
    report = '{"results": {"failed_checks": [{"check_id": "CKV_AWS_16", "resource": "aws_db_instance.db"}], "passed_checks": []}}'
    _fake_checkov(tmp_path, monkeypatch, f"echo '{report}'; exit 1")
    recs = {r["cis_id"]: r["verdict"] for r in CheckovRunner("narrow").evaluate(_fixture(), ["3.2.1"])}
    assert recs == {"3.2.1": "fail"}


def test_opa_failure_keeps_stderr(opa_path, tmp_path):
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "plan.json").write_text("{not json")
    fixture = Fixture("bad/fixture", bad, {"kind": "compliant", "variant": "baseline",
                                           "description": "x", "expected": {"2.8": "pass"}})
    runner = OpaRunner(opa_path)
    recs = runner.evaluate(fixture, ["2.8"])
    assert [r["verdict"] for r in recs] == ["error"]
    assert runner.error_log and "bad/fixture" in runner.error_log[0]["fixture_id"]
    assert runner.error_log[0]["stderr"].strip()


def test_duplicate_cis_id_in_policies_is_rejected(opa_path, tmp_path):
    policies = tmp_path / "policies"
    shutil.copytree(POLICIES_DIR / "lib", policies / "lib")
    (policies / "cis_7_0").mkdir()
    for pkg in ("i2_8", "i2_8_copy"):
        (policies / "cis_7_0" / f"{pkg}.rego").write_text(
            f'package abt.cis_7_0.{pkg}\n\ncis_id := "2.8"\n\nresult := {{"verdict": "pass", "failing": []}}\n')
    with pytest.raises(ValueError, match="2.8"):
        OpaRunner(opa_path, policies_dir=policies).evaluate(_fixture(), ["2.8"])


def test_report_lists_error_causes():
    from abt.report import error_section

    lines = error_section({"ours-static": [{"fixture_id": "a/b", "command": "opa eval",
                                            "returncode": 1, "stderr": "rego_parse_error | x"}]})
    assert "## Errors" in lines
    assert any("a/b" in line and "rego_parse_error" in line for line in lines)
