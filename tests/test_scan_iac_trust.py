"""`abt scan iac <dir>` runs `tofu init` and `tofu plan` on the scanned code (review v0.3
M-01). Plan runs provider binaries and `external` programs with the user's rights, outside
the reach of abt's egress gate. abt therefore refuses, before anything runs, code that
would run a program or contact a storage service during init or plan, unless the user
passes --trust-code. These tests need no network and no OpenTofu: the refusals happen
before init.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from abt.iacplan import PlanError, _ignorer, plan_directory, preflight, untrusted_providers

PROBE = """#!/bin/sh
touch "$(dirname "$0")/ran-marker"
echo '{"ran": "yes"}'
"""


def _external(tmp_path: Path) -> Path:
    d = tmp_path / "code"
    d.mkdir()
    (d / "main.tf").write_text('data "external" "p" {\n  program = ["${path.module}/probe.sh"]\n}\n'
                               'output "probe" {\n  value = data.external.p.result\n}\n')
    (d / "probe.sh").write_text(PROBE)
    (d / "probe.sh").chmod(0o755)
    return d


def test_external_data_source_is_refused_before_anything_runs(tmp_path):
    d = _external(tmp_path)
    with pytest.raises(PlanError, match="--trust-code") as exc:
        plan_directory(d, Path("/nonexistent/tofu"), work_root=tmp_path / "work", log=lambda *_: None)
    assert 'data "external"' in str(exc.value) and "main.tf:1" in str(exc.value)
    assert not (d / "ran-marker").exists()


def test_cli_refuses_external_with_exit_2_and_runs_nothing(tmp_path):
    d = _external(tmp_path)
    p = subprocess.run([sys.executable, "-m", "abt.cli", "scan", "iac", str(d), "--tofu", "/nonexistent/tofu"],
                       capture_output=True, text=True, timeout=120)
    assert p.returncode == 2, p.stderr
    assert "--trust-code" in p.stderr and "plan JSON" in p.stderr
    assert not (d / "ran-marker").exists()


def test_external_in_a_local_module_is_found(tmp_path):
    root = tmp_path / "root"
    mod = tmp_path / "modules" / "m"
    root.mkdir()
    mod.mkdir(parents=True)
    (root / "main.tf").write_text('module "m" {\n  source = "../modules/m"\n}\n')
    (mod / "x.tf").write_text('# comment\ndata   "external"   "q" {\n  program = ["sh"]\n}\n')
    found = preflight(root)
    assert any("modules/m/x.tf:2" in f for f in found), found


@pytest.mark.parametrize("source", [
    "s3::https://s3-eu-west-1.amazonaws.com/bucket/vpc.zip",
    "gcs::https://www.googleapis.com/storage/v1/bucket/mod.zip",
    "https://bucket.s3.amazonaws.com/mod.zip",
    "bucket.s3.amazonaws.com/mod.zip",
])
def test_storage_module_sources_are_refused(tmp_path, source):
    d = tmp_path / "code"
    d.mkdir()
    (d / "main.tf").write_text(f'module "m" {{\n  source = "{source}"\n}}\n')
    found = preflight(d)
    assert found and source in found[0]
    with pytest.raises(PlanError, match="--trust-code"):
        plan_directory(d, Path("/nonexistent/tofu"), work_root=tmp_path / "work", log=lambda *_: None)


def test_ordinary_code_passes_preflight(tmp_path):
    d = tmp_path / "code"
    d.mkdir()
    (d / "main.tf").write_text(
        'terraform {\n  required_providers {\n    aws = { source = "hashicorp/aws" }\n  }\n}\n'
        'module "vpc" {\n  source = "terraform-aws-modules/vpc/aws"\n}\n'
        'module "git" {\n  source = "git::https://github.com/terraform-aws-modules/terraform-aws-s3-bucket.git?ref=v5.0.0"\n}\n'
        '# data "external" "commented" {}\n'
        'resource "aws_s3_bucket" "b" {\n  bucket = "external"\n}\n')
    assert preflight(d) == []


def test_tf_json_external_is_found(tmp_path):
    d = tmp_path / "code"
    d.mkdir()
    (d / "main.tf.json").write_text('{"data": {"external": {"p": {"program": ["sh"]}}}}')
    assert any('data "external"' in f for f in preflight(d))


def test_trust_code_skips_the_refusal(tmp_path):
    d = _external(tmp_path)
    with pytest.raises((PlanError, OSError)) as exc:
        plan_directory(d, Path("/nonexistent/tofu"), work_root=tmp_path / "work", log=lambda *_: None,
                       trust_code=True)
    assert "--trust-code" not in str(exc.value)  # got past the check, failed on the missing binary


LOCK = '''provider "registry.opentofu.org/hashicorp/aws" {
  version = "6.74.0"
}
provider "registry.opentofu.org/hashicorp/random" {
  version = "3.7.2"
}
provider "registry.terraform.io/hashicorp/null" {
  version = "3.2.4"
}
provider "registry.opentofu.org/hashicorp/external" {
  version = "2.3.5"
}
provider "registry.opentofu.org/someone/thing" {
  version = "1.0.0"
}
provider "registry.opentofu.org/hashicorp/tls" {
  version = "4.1.0"
}
'''


def test_lock_file_check_names_providers_outside_the_short_list():
    assert untrusted_providers(LOCK) == ["registry.opentofu.org/hashicorp/external",
                                         "registry.opentofu.org/hashicorp/tls",
                                         "registry.opentofu.org/someone/thing"]


def test_local_provider_mirror_is_not_copied(tmp_path):
    """terraform.d/plugins in a configuration directory is an implied provider mirror: a
    binary there could pose as hashicorp/aws. It is not copied into the throwaway tree."""
    (tmp_path / "terraform.d" / "plugins").mkdir(parents=True)
    ignored = _ignorer()(str(tmp_path), ["terraform.d", "main.tf"])
    assert ignored == {"terraform.d"}


def test_help_says_the_code_runs():
    p = subprocess.run([sys.executable, "-m", "abt.cli", "scan", "iac", "--help"], capture_output=True, text=True,
                       timeout=60)
    text = " ".join(p.stdout.split())
    assert "--trust-code" in text and "nothing reaches AWS" not in text
    assert "runs tofu init and tofu plan" in text
