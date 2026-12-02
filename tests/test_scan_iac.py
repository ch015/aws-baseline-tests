"""`abt scan iac` (v0.3): input checks, results on the committed fixture plans, the four
output formats and the exit-code contract. OPA is needed for evaluation tests."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from abt.fixtures import load_fixtures
from abt.iacplan import copy_root, local_module_dirs, override_tf, provider_aliases
from abt.scan import Result, ScanInputError, ScanReport, load_plan_file, scan_items, scan_plan
from abt.scan_output import to_html, to_json, to_markdown, to_sarif
from abt.sourcemap import locate

ROOT = Path(__file__).resolve().parents[1]


def cli(*args, cwd=None):
    return subprocess.run([sys.executable, "-m", "abt.cli", *args], capture_output=True, text=True,
                          timeout=600, cwd=cwd)


# ------------------------------------------------------------------ input checks

def test_rejects_binary_plan_with_the_conversion_command(tmp_path):
    p = tmp_path / "plan.out"
    p.write_bytes(b"PK\x03\x04binary")
    with pytest.raises(ScanInputError, match="terraform show -json plan.out"):
        load_plan_file(p)


def test_rejects_non_json_with_position(tmp_path):
    p = tmp_path / "x.json"
    p.write_text('{"format_version": "1.2",\n oops}')
    with pytest.raises(ScanInputError, match="line 2"):
        load_plan_file(p)


def test_rejects_json_that_is_not_terraform_output(tmp_path):
    p = tmp_path / "x.json"
    p.write_text('{"hello": 1}')
    with pytest.raises(ScanInputError, match="format_version"):
        load_plan_file(p)


def test_size_limit(tmp_path):
    p = tmp_path / "x.json"
    p.write_text('{"format_version": "1.2", "planned_values": {}}' + " " * 2048)
    with pytest.raises(ScanInputError, match="max-input-mb"):
        load_plan_file(p, max_bytes=1024)


def test_state_json_is_accepted_as_resources(tmp_path):
    state = {"format_version": "1.0", "terraform_version": "1.13.10", "values": {"root_module": {"resources": [
        {"address": "aws_iam_account_password_policy.p", "mode": "managed", "type": "aws_iam_account_password_policy",
         "name": "p", "values": {"minimum_password_length": 8, "password_reuse_prevention": 24}}]}}}
    p = tmp_path / "state.json"
    p.write_text(json.dumps(state))
    plan, kind = load_plan_file(p)
    assert kind == "state" and plan["planned_values"]["root_module"]["resources"]


# ------------------------------------------------------------------ evaluation (OPA)

def _fixture(fid):
    return next(f for f in load_fixtures() if f.id == fid)


@pytest.mark.opa
def test_scan_plan_on_a_fixture(opa_path):
    f = _fixture("iam_password/m-length-13")
    plan = json.loads(f.plan_json.read_text())
    report = scan_plan(plan, target={"kind": "plan", "path": str(f.plan_json)}, items=["2.8", "2.9", "6.3"])
    by = {r.cis_id: r for r in report.results}
    assert by["2.8"].status == "fail" and by["6.3"].status == "na"
    assert report.exit_code() == 1
    assert by["2.8"].fix and by["2.8"].docs[0].startswith("https://docs.aws.amazon.com/")


@pytest.mark.opa
def test_cli_scan_iac_plan_file_exit_codes(opa_path, tmp_path):
    bad = _fixture("iam_password/m-length-13").plan_json
    good = _fixture("iam_password/baseline").plan_json
    p = cli("scan", "iac", str(bad), "--only", "2.8", "--stdout", "none")
    assert p.returncode == 1, p.stderr
    p = cli("scan", "iac", str(good), "--only", "2.8,2.9", "--stdout", "json", "--out", str(tmp_path))
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout)["summary"] == {"fail": 0, "error": 0, "undetermined": 0, "pass": 2, "na": 0}
    sarif = json.loads((tmp_path / "findings.sarif").read_text())
    assert sarif["version"] == "2.1.0" and sarif["runs"][0]["results"] == []
    p = cli("scan", "iac", str(tmp_path / "missing.json"))
    assert p.returncode == 2 and "abt scan iac:" in p.stderr
    p = cli("scan", "iac", str(good), "--only", "9.9")
    assert p.returncode == 2 and "not a iac check" in p.stderr


@pytest.mark.opa
def test_every_iac_item_has_a_policy(opa_path):
    from abt.scan import evaluate_plan

    plan = json.loads(_fixture("iam_password/baseline").plan_json.read_text())
    got = evaluate_plan(plan, scan_items("iac"))
    assert set(got) == set(scan_items("iac"))


# ------------------------------------------------------------------ outputs

def _report():
    r = [Result("6.3", "No security group allows SSH or RDP from 0.0.0.0/0", "Level 1", "fail", "1 of 2 fail",
                ["module.sg.aws_security_group.this[0]", "aws_security_group.<script>"], why="w", fix="f",
                docs=["https://docs.aws.amazon.com/vpc/latest/userguide/security-group-rules.html"],
                locations={"module.sg.aws_security_group.this[0]": "main.tf:12"}),
         Result("4.2", "CloudTrail log file validation is on", "Level 2", "pass", "1 pass", ["aws_cloudtrail.t"]),
         Result("2.18", "IAM Access Analyzer is enabled in each region", "Level 1", "error",
                "ListAnalyzers: AccessDenied", region="eu-west-1")]
    return ScanReport("iac", {"kind": "directory", "path": "infra"}, r)


def test_exit_code_contract():
    rep = _report()
    assert rep.exit_code() == 1
    rep.results = [x for x in rep.results if x.status != "fail"]
    assert rep.exit_code() == 3
    rep.results = [x for x in rep.results if x.status != "error"]
    assert rep.exit_code() == 0


def test_html_is_single_file_and_escaped():
    out = to_html(_report())
    assert "<script>" not in out and "&lt;script&gt;" in out
    assert "<link" not in out and "src=" not in out  # no external resources


def test_markdown_lists_failures_with_locations():
    md = to_markdown(_report())
    assert "| FAIL | 6.3 |" in md and "(main.tf:12)" in md and "Fix: f" in md


def test_sarif_shape():
    doc = json.loads(to_sarif(_report()))
    run = doc["runs"][0]
    assert doc["version"] == "2.1.0" and run["tool"]["driver"]["name"] == "abt"
    rules = {r["id"] for r in run["tool"]["driver"]["rules"]}
    assert rules == {"CIS-AWS-6.3", "CIS-AWS-4.2", "CIS-AWS-2.18"}
    levels = sorted(r["level"] for r in run["results"])
    assert levels == ["error", "error", "note"]  # two failing resources (Level 1), one undecided
    phys = [loc.get("physicalLocation") for r in run["results"] for loc in r["locations"]]
    assert {"artifactLocation": {"uri": "main.tf", "uriBaseId": "%SRCROOT%"}, "region": {"startLine": 12}} in phys
    for r in run["results"]:
        assert r["ruleId"] in rules and r["message"]["text"] and r["partialFingerprints"]


def test_json_has_summary_and_exit_code():
    doc = json.loads(to_json(_report()))
    assert doc["summary"]["fail"] == 1 and doc["exit_code"] == 1 and doc["results"][0]["cis_id"] == "6.3"


# ------------------------------------------------------------------ directory planning helpers

def _tree(tmp_path):
    (tmp_path / "modules" / "net").mkdir(parents=True)
    (tmp_path / "env" / "prod").mkdir(parents=True)
    (tmp_path / "modules" / "net" / "main.tf").write_text('resource "aws_security_group" "this" {\n  name = "x"\n}\n')
    (tmp_path / "env" / "prod" / "main.tf").write_text(
        'provider "aws" {\n  region = "eu-west-1"\n}\nprovider "aws" {\n  alias = "use1"\n  region = "us-east-1"\n}\n'
        'module "net" {\n  source = "../../modules/net"\n}\n'
        'module "remote" {\n  source = "terraform-aws-modules/vpc/aws"\n}\n'
        'resource "aws_s3_bucket" "logs" {\n  bucket = "l"\n}\n')
    return tmp_path / "env" / "prod"


def test_copy_root_includes_local_modules(tmp_path):
    prod = _tree(tmp_path)
    assert {p.name for p in local_module_dirs(prod)} == {"prod", "net"}
    assert copy_root(prod) == tmp_path.resolve()


def test_override_keeps_every_aws_provider_local(tmp_path):
    prod = _tree(tmp_path)
    assert provider_aliases(prod) == [None, "use1"]
    text = override_tf(provider_aliases(prod), tmp_path / "s.tfstate")
    assert text.count('provider "aws"') == 2 and 'alias                       = "use1"' in text
    assert 'access_key                  = "testing"' in text and "profile                     = null" in text
    assert 'backend "local"' in text


def test_sourcemap_follows_local_modules_and_stops_at_registry_modules(tmp_path):
    prod = _tree(tmp_path)
    plan = {"configuration": {"root_module": {"module_calls": {
        "net": {"source": "../../modules/net", "module": {}},
        "remote": {"source": "terraform-aws-modules/vpc/aws", "module": {}}}}}}
    got = locate(plan, ["aws_s3_bucket.logs", "module.net.aws_security_group.this", "module.remote.aws_vpc.this[0]"],
                 prod)
    assert got["aws_s3_bucket.logs"] == "main.tf:14"
    assert got["module.net.aws_security_group.this"] == "../../modules/net/main.tf:1"
    assert got["module.remote.aws_vpc.this[0]"] == "main.tf:11"


def test_directory_without_tf_files_is_a_clear_error(tmp_path):
    p = cli("scan", "iac", str(tmp_path))
    assert p.returncode == 2
    assert "no *.tf files" in p.stderr or "OpenTofu" in p.stderr


@pytest.mark.tofu
def test_plan_directory_end_to_end_without_aws(tofu_ready, tmp_path):
    """A local module and a data source answered by the throwaway Moto server; no request
    leaves loopback (the egress gate refusals are part of the result)."""
    from abt.iacplan import plan_directory

    prod = _tree(tmp_path)
    (prod / "main.tf").write_text(
        'terraform {\n  required_providers {\n    aws = {\n      source  = "hashicorp/aws"\n'
        '      version = "= 6.74.0"\n    }\n  }\n}\n'
        'provider "aws" {\n  region  = "eu-west-1"\n  profile = "production"\n}\n'
        'data "aws_caller_identity" "me" {}\n'
        'module "net" {\n  source = "../../modules/net"\n}\n'
        'resource "aws_security_group_rule" "ssh" {\n  type = "ingress"\n  from_port = 22\n  to_port = 22\n'
        '  protocol = "tcp"\n  cidr_blocks = ["0.0.0.0/0"]\n  security_group_id = module.net.id\n}\n')
    (tmp_path / "modules" / "net" / "main.tf").write_text(
        'resource "aws_security_group" "this" {\n  name = "x"\n}\noutput "id" {\n  value = aws_security_group.this.id\n}\n')
    from abt.paths import WORK_DIR

    run = plan_directory(prod, tofu_ready, work_root=tmp_path / "work", log=lambda *_: None,
                         plugin_cache=WORK_DIR / "plugin-cache")
    assert run.egress_refused == []
    addrs = {r["address"] for r in run.plan["resource_changes"]}
    assert {"aws_security_group_rule.ssh", "module.net.aws_security_group.this"} <= addrs
    report = scan_plan(run.plan, target={"kind": "directory", "path": str(prod)}, items=["6.3"], source_dir=prod)
    r = report.results[0]
    assert r.status == "fail" and r.locations["aws_security_group_rule.ssh"].startswith("main.tf:")
    assert not (prod / ".terraform").exists()  # the user's tree was not written to


@pytest.mark.tofu
def test_cidr_known_only_after_apply_is_undetermined_not_pass(tofu_ready, tmp_path):
    """Review v0.3 M-02: CIDRs that come from a resource created in the same plan are unknown
    in the plan JSON. 6.2 and 6.3 must not pass such rules (tests/data/unknown-cidr)."""
    from abt.iacplan import plan_directory
    from abt.paths import WORK_DIR

    src = ROOT / "tests" / "data" / "unknown-cidr"
    run = plan_directory(src, tofu_ready, work_root=tmp_path / "work", log=lambda *_: None,
                         plugin_cache=WORK_DIR / "plugin-cache")
    report = scan_plan(run.plan, target={"kind": "directory", "path": "unknown-cidr"}, items=["6.2", "6.3", "6.4"],
                       source_dir=src)
    by = {r.cis_id: r for r in report.results}
    assert by["6.3"].status == "undetermined"
    assert by["6.3"].resources == ["aws_security_group.dynamic_unknown_length", "aws_security_group.unknown_cidr",
                                   "aws_security_group_rule.r"]  # not no_inline_rules (computed list)
    assert by["6.2"].status == "undetermined" and by["6.2"].resources == ["aws_network_acl.n"]
    assert by["6.4"].status == "pass"  # the IPv6 lists are known (empty)
    assert report.exit_code() == 3


# ------------------------------------------------------------------ *.tf.json (review v0.3 m-04)

def _json_tree(tmp_path):
    root, mod = tmp_path / "root", tmp_path / "mods" / "net"
    root.mkdir()
    mod.mkdir(parents=True)
    (root / "main.tf.json").write_text(json.dumps({
        "provider": {"aws": [{"region": "eu-west-1"}, {"alias": "use1", "region": "us-east-1"}]},
        "module": {"net": {"source": "../mods/net"}},
        "resource": {"aws_security_group_rule": {"ssh": {
            "type": "ingress", "from_port": 22, "to_port": 22, "protocol": "tcp",
            "cidr_blocks": ["0.0.0.0/0"], "security_group_id": "${module.net.id}"}}},
    }, indent=2))
    (mod / "main.tf.json").write_text(json.dumps({
        "provider": [{"aws": {"alias": "inner", "region": "us-west-2"}}],
        "resource": {"aws_security_group": {"this": {"name": "x"}}},
        "output": {"id": {"value": "${aws_security_group.this.id}"}},
    }, indent=2))
    return root


def test_tf_json_local_modules_and_aliases_are_found(tmp_path):
    root = _json_tree(tmp_path)
    assert {p.name for p in local_module_dirs(root)} == {"root", "net"}
    assert provider_aliases(root) == [None, "use1"]


def test_tf_json_sourcemap_points_at_the_resource(tmp_path):
    root = _json_tree(tmp_path)
    plan = {"configuration": {"root_module": {"module_calls": {"net": {"source": "../mods/net", "module": {}}}}}}
    got = locate(plan, ["aws_security_group_rule.ssh", "module.net.aws_security_group.this"], root)
    text = (root / "main.tf.json").read_text().splitlines()
    path, line = got["aws_security_group_rule.ssh"].split(":")
    assert path == "main.tf.json" and '"ssh"' in text[int(line) - 1]
    assert got["module.net.aws_security_group.this"].startswith("../mods/net/main.tf.json:")


@pytest.mark.tofu
def test_tf_json_directory_plans_and_is_judged(tofu_ready, tmp_path):
    from abt.iacplan import plan_directory
    from abt.paths import WORK_DIR

    root = _json_tree(tmp_path)
    vers = {"terraform": {"required_providers": {"aws": {"source": "hashicorp/aws", "version": "= 6.74.0"}}}}
    (root / "versions.tf.json").write_text(json.dumps(vers))
    (tmp_path / "mods" / "net" / "versions.tf.json").write_text(json.dumps(vers))
    run = plan_directory(root, tofu_ready, work_root=tmp_path / "work", log=lambda *_: None,
                         plugin_cache=WORK_DIR / "plugin-cache")
    assert run.egress_refused == []
    report = scan_plan(run.plan, target={"kind": "directory", "path": "root"}, items=["6.3"], source_dir=root)
    r = report.results[0]
    assert r.status == "fail" and r.locations["aws_security_group_rule.ssh"].startswith("main.tf.json:")


# ------------------------------------------------------------------ SARIF paths (review v0.3 m-01)

def test_sarif_uris_are_relative_to_the_repository_root():
    rep = _report()
    rep.source_prefix = "examples/complete"
    rep.results[0].locations["aws_security_group.<script>"] = "../../modules/net/main.tf:3"
    phys = [loc["physicalLocation"] for r in json.loads(to_sarif(rep))["runs"][0]["results"]
            for loc in r["locations"] if "physicalLocation" in loc]
    uris = sorted(p["artifactLocation"]["uri"] for p in phys)
    assert uris == ["examples/complete/main.tf", "modules/net/main.tf"]
    assert all(p["artifactLocation"]["uriBaseId"] == "%SRCROOT%" for p in phys)
    # Markdown keeps the paths relative to the scanned directory, as the user typed it.
    assert "(main.tf:12)" in to_markdown(rep)


def test_sarif_root_defaults_to_the_enclosing_git_work_tree(tmp_path):
    from abt.cli import sarif_prefix

    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "infra" / "prod").mkdir(parents=True)
    assert sarif_prefix(repo / "infra" / "prod", None, cwd=tmp_path) == "infra/prod"
    assert sarif_prefix(repo / "infra" / "prod", repo / "infra", cwd=tmp_path) == "prod"
    plain = tmp_path / "plain" / "x"
    plain.mkdir(parents=True)
    assert sarif_prefix(plain, None, cwd=tmp_path / "plain") == "x"  # no git: the current directory


@pytest.mark.tofu
def test_cli_sarif_points_into_the_repository(tofu_ready, tmp_path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    infra = repo / "infra"
    infra.mkdir()
    (infra / "main.tf").write_text(
        'terraform {\n  required_providers {\n    aws = {\n      source  = "hashicorp/aws"\n'
        '      version = "= 6.74.0"\n    }\n  }\n}\n'
        'resource "aws_security_group" "ssh" {\n  ingress {\n    from_port = 22\n    to_port = 22\n'
        '    protocol = "tcp"\n    cidr_blocks = ["0.0.0.0/0"]\n  }\n}\n')
    p = cli("scan", "iac", "infra", "--only", "6.3", "--out", str(tmp_path / "out"), "--stdout", "none", cwd=repo)
    assert p.returncode == 1, p.stderr
    sarif = json.loads((tmp_path / "out" / "findings.sarif").read_text())
    loc = sarif["runs"][0]["results"][0]["locations"][0]["physicalLocation"]
    assert loc["artifactLocation"]["uri"] == "infra/main.tf" and loc["region"]["startLine"] == 9
