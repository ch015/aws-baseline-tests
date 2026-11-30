"""Review IMPL-v0.2 m-01: 2.14 treats an Allow */* statement as full admin whatever its
Condition (catalog `partial`), in both implementations. AWS's managed
AWSMcpServiceActionsFullAccess (v3, AWS managed policy reference, read 2026-11-30) is such
a statement; Floci lists it as attached because it ignores ListPolicies(OnlyAttached)."""

import json
import subprocess

import pytest

from abt.paths import POLICIES_DIR
from abt.runtime_checks import _is_admin_statement

MCP = {"Sid": "AllowAllMCPServiceActions", "Effect": "Allow", "Action": "*", "Resource": "*",
       "Condition": {"Bool": {"aws:IsMcpServiceAction": "true"}}}
CASES = [
    ("unconditional", {k: v for k, v in MCP.items() if k != "Condition"}, True),
    ("conditional-mcp", MCP, True),
    ("scoped-action", {**MCP, "Action": "s3:*"}, False),
]


@pytest.mark.parametrize("case,stmt,admin", CASES, ids=[c[0] for c in CASES])
def test_runtime_and_static_agree_on_admin_statements(opa_path, tmp_path, case, stmt, admin):
    assert _is_admin_statement(stmt) is admin
    doc = json.dumps({"Version": "2012-10-17", "Statement": [stmt]})
    plan = {"planned_values": {"root_module": {"resources": [
        {"address": "aws_iam_user.u", "mode": "managed", "type": "aws_iam_user", "name": "u",
         "values": {"name": "abt-u"}},
        {"address": "aws_iam_user_policy.p", "mode": "managed", "type": "aws_iam_user_policy", "name": "p",
         "values": {"user": "abt-u", "name": "p", "policy": doc}}]}},
        "configuration": {"root_module": {"resources": []}}, "resource_changes": []}
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    proc = subprocess.run([str(opa_path), "eval", "--format", "raw", "--data", str(POLICIES_DIR / "lib"),
                           "--data", str(POLICIES_DIR / "cis_7_0" / "i2_14.rego"), "--input",
                           str(tmp_path / "plan.json"), "data.abt.cis_7_0.i2_14.result.verdict"],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == ("fail" if admin else "pass")
