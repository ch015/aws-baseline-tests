"""The exit-code contract of `abt scan` (README, `abt scan --help`):

0 nothing failed and every item was decided; 1 at least one item failed;
2 abt could not run (input, credentials, missing tool, crash); 3 nothing failed but some
item was not decided (error, or undetermined because a value is known only after apply).

Each case asserts the exact code, not just "non-zero": a crash that exits 1 would read as
"findings" to a CI step that tolerates 1.
"""

import json
import subprocess
import sys

import pytest

import abt.scan as scan_mod
from abt.scan import Result, ScanInputError, ScanReport, load_plan_file, scan_plan


def cli(*args, **kw):
    return subprocess.run([sys.executable, "-m", "abt.cli", *args], capture_output=True, text=True,
                          timeout=600, **kw)


def _pkg(q, verdict, targets=(), failing=(), undetermined=()):
    return {"cis_id": q, "result": {"verdict": verdict, "targets": list(targets), "failing": list(failing),
                                    "undetermined": list(undetermined)}}


# ------------------------------------------------------------------ undetermined vs n/a

def test_undetermined_is_not_decided_and_exits_3():
    rep = ScanReport("iac", {}, [Result("6.3", "t", "Level 1", "pass", "ok"),
                                 Result("4.7", "t", "Level 2", "undetermined", "known after apply", ["aws_vpc.v"])])
    assert rep.summary()["undetermined"] == 1
    assert rep.exit_code() == 3


def test_scan_plan_separates_nothing_to_judge_from_undetermined(monkeypatch):
    pkgs = {"4.7": _pkg("4.7", "na", targets=["aws_vpc.v"], undetermined=["aws_vpc.v"]),
            "6.3": _pkg("6.3", "na")}
    monkeypatch.setattr(scan_mod, "evaluate_plan", lambda plan, items: pkgs)
    plan = {"planned_values": {"root_module": {"resources": [{"address": "aws_vpc.v", "type": "aws_vpc"}]}}}
    rep = scan_plan(plan, target={}, items=["4.7", "6.3"])
    by = {r.cis_id: r for r in rep.results}
    assert by["4.7"].status == "undetermined" and by["4.7"].resources == ["aws_vpc.v"]
    assert by["6.3"].status == "na"
    assert rep.exit_code() == 3


def test_markdown_lists_undetermined_items_under_check_by_hand():
    from abt.scan_output import to_html, to_markdown, to_sarif

    rep = ScanReport("iac", {"kind": "plan", "path": "p.json"},
                     [Result("4.7", "VPC flow logs", "Level 2", "undetermined", "1 of 1 known only after apply",
                             ["aws_vpc.v"]),
                      Result("6.3", "SG", "Level 1", "na", "no resource")])
    md = to_markdown(rep)
    assert "| undetermined | 4.7 |" in md and "| n/a | 6.3 |" in md
    assert "## Check by hand" in md and "`aws_vpc.v`" in md
    assert "undetermined" in to_html(rep)
    sarif = json.loads(to_sarif(rep))
    assert [r["level"] for r in sarif["runs"][0]["results"]] == ["note"]


# ------------------------------------------------------------------ malformed and empty input

def _write(tmp_path, doc):
    p = tmp_path / "plan.json"
    p.write_text(json.dumps(doc))
    return p


@pytest.mark.parametrize("doc", [
    {"format_version": "1.0", "planned_values": {}},
    {"format_version": "1.0", "planned_values": {"root_module": {"resources": "x"}}},
    {"format_version": "1.0", "planned_values": {"root_module": {"resources": [{"type": "aws_vpc"}]}}},
    {"format_version": "1.0", "planned_values": {"root_module": {"child_modules": {"a": 1}}}},
    {"format_version": "1.0", "planned_values": []},
])
def test_malformed_plan_is_an_input_error(tmp_path, doc):
    with pytest.raises(ScanInputError):
        load_plan_file(_write(tmp_path, doc))


@pytest.mark.opa
def test_cli_malformed_plan_exits_2(opa_path, tmp_path):
    p = cli("scan", "iac", str(_write(tmp_path, {"format_version": "1.0", "planned_values": {}})))
    assert p.returncode == 2, p.stderr
    p = cli("scan", "iac", str(_write(tmp_path, {"format_version": "1.0",
                                                 "planned_values": {"root_module": {"resources": "x"}}})))
    assert p.returncode == 2, p.stderr


@pytest.mark.opa
def test_cli_plan_without_resources_warns_and_fail_on_empty_exits_2(opa_path, tmp_path):
    empty = _write(tmp_path, {"format_version": "1.0", "planned_values": {"root_module": {}}})
    p = cli("scan", "iac", str(empty), "--stdout", "none")
    assert p.returncode == 0, p.stderr
    assert "no resources" in p.stderr
    p = cli("scan", "iac", str(empty), "--stdout", "none", "--fail-on-empty")
    assert p.returncode == 2, p.stderr


# ------------------------------------------------------------------ crashes are exit 2

@pytest.mark.opa
def test_unknown_only_item_exits_2(opa_path, tmp_path):
    p = cli("scan", "iac", str(_write(tmp_path, {"format_version": "1.0", "planned_values": {"root_module": {}}})),
            "--only", "9.9")
    assert p.returncode == 2 and "not a iac check" in p.stderr


@pytest.mark.opa
def test_unwritable_out_dir_exits_2_without_traceback(opa_path, tmp_path):
    src = _write(tmp_path, {"format_version": "1.0", "planned_values": {"root_module": {}}})
    blocker = tmp_path / "file"
    blocker.write_text("x")
    p = cli("scan", "iac", str(src), "--out", str(blocker / "sub"), "--stdout", "none")
    assert p.returncode == 2, p.stderr
    assert "Traceback" not in p.stderr and "abt scan iac:" in p.stderr


def test_unexpected_exception_in_a_command_exits_2(monkeypatch, capsys):
    from abt import cli as cli_mod

    def boom(_args):
        raise ValueError("something odd")

    monkeypatch.setattr(cli_mod, "_cmd_scan_list", boom)  # build_parser binds it when called
    assert cli_mod.main(["scan", "list-checks"]) == 2
    assert "something odd" in capsys.readouterr().err


def test_account_item_with_unparseable_response_is_an_error_not_a_crash(monkeypatch):
    from botocore.parsers import ResponseParserError

    import abt.account_checks as ac

    def bad(_ctx):
        raise ResponseParserError("Unable to parse response (not XML)")

    monkeypatch.setitem(ac.ACCOUNT_CHECKS, "2.8", (bad, ac.GLOBAL))

    class Session:
        kind, endpoint_url = "emulator", "http://127.0.0.1:9"

        def identity(self):
            return {"account": "123456789012", "arn": "arn:aws:iam::123456789012:user/t"}

        def client(self, *_a):
            raise AssertionError("not reached")

    rep = scan_mod.scan_account(Session(), ["us-east-1"], items=["2.8"], log=lambda *_: None)
    assert rep.results[0].status == "error" and "ResponseParserError" in rep.results[0].reason
    assert rep.exit_code() == 3
