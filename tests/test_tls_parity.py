"""Review IMPL-v0.2 M-01: ours-static (Rego) and ours-runtime (boto3) recognise the same
3.1.1 statement shapes. One case table, both implementations."""

import json
import subprocess

import pytest

from abt.paths import POLICIES_DIR
from abt.runtime_checks import _denies_insecure_transport

BASE = {"Effect": "Deny", "Principal": "*", "Action": "s3:*", "Resource": "*",
        "Condition": {"Bool": {"aws:SecureTransport": "false"}}}

# (case id, statement overrides, recognised as "denies insecure transport")
CASES = [
    ("principal-star", {}, True),
    ("principal-aws-star", {"Principal": {"AWS": "*"}}, True),
    ("principal-aws-star-list", {"Principal": {"AWS": ["*"]}}, True),
    ("principal-one-account", {"Principal": {"AWS": "arn:aws:iam::123456789012:root"}}, False),
    ("principal-service", {"Principal": {"Service": "s3.amazonaws.com"}}, False),
    ("principal-missing", {"Principal": None}, False),
    ("action-star", {"Action": "*"}, True),
    ("action-get-only", {"Action": "s3:GetObject"}, False),
    ("bool-if-exists-lowercase-key", {"Condition": {"BoolIfExists": {"aws:securetransport": "false"}}}, True),
    ("value-list", {"Condition": {"Bool": {"aws:SecureTransport": ["false"]}}}, True),
    ("value-true", {"Condition": {"Bool": {"aws:SecureTransport": "true"}}}, False),
    ("effect-allow", {"Effect": "Allow"}, False),
]


def _statement(over: dict) -> dict:
    s = {**BASE, **over}
    return {k: v for k, v in s.items() if v is not None}


@pytest.mark.parametrize("case,over,want", CASES, ids=[c[0] for c in CASES])
def test_runtime_recognises_the_case_table(case, over, want):
    assert _denies_insecure_transport(_statement(over)) is want


def _static_verdict(opa_path, tmp_path, statement: dict) -> str:
    doc = json.dumps({"Version": "2012-10-17", "Statement": [statement]})
    plan = {"planned_values": {"root_module": {"resources": [
        {"address": "aws_s3_bucket.b", "mode": "managed", "type": "aws_s3_bucket", "name": "b",
         "values": {"bucket": "abt-b"}},
        {"address": "aws_s3_bucket_policy.p", "mode": "managed", "type": "aws_s3_bucket_policy", "name": "p",
         "values": {"bucket": "abt-b", "policy": doc}}]}},
        "configuration": {"root_module": {"resources": []}}, "resource_changes": []}
    inp = tmp_path / "plan.json"
    inp.write_text(json.dumps(plan))
    proc = subprocess.run([str(opa_path), "eval", "--format", "raw", "--data", str(POLICIES_DIR / "lib"),
                           "--data", str(POLICIES_DIR / "cis_7_0" / "i3_1_1.rego"), "--input", str(inp),
                           "data.abt.cis_7_0.i3_1_1.result.verdict"], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


@pytest.mark.parametrize("case,over,want", CASES, ids=[c[0] for c in CASES])
def test_static_recognises_the_case_table(opa_path, tmp_path, case, over, want):
    assert _static_verdict(opa_path, tmp_path, _statement(over)) == ("pass" if want else "fail")
