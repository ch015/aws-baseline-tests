"""m-01: wrong expectations must stop a run instead of silently shrinking Q_v."""

import pytest
import yaml

from abt.fixtures import load_fixtures
from helpers import abt, repo_copy


def test_compliant_fixture_cannot_expect_fail(tmp_path):
    d = tmp_path / "fam" / "x"
    d.mkdir(parents=True)
    (d / "expected.yaml").write_text(yaml.safe_dump({
        "kind": "compliant", "variant": "baseline", "description": "x", "expected": {"2.8": "fail"}}))
    with pytest.raises(ValueError):
        load_fixtures(tmp_path)


def test_run_stops_on_fixture_problems_unless_allowed(tmp_path, opa_path):
    repo = repo_copy(tmp_path)
    exp = repo / "fixtures/rds/m-minor-second-db/expected.yaml"
    doc = yaml.safe_load(exp.read_text())
    del doc["expected"]["3.2.1"]          # a candidate item left unreviewed
    exp.write_text(yaml.safe_dump(doc))
    proc = abt(repo, "run", "experiments/v0.1-static.yaml", check=False)
    assert proc.returncode != 0
    assert "fixture problems" in proc.stderr
    ok = abt(repo, "run", "experiments/v0.1-static.yaml", "--allow-fixture-problems", check=False)
    assert ok.returncode == 0, ok.stderr
    assert "## Fixture problems" in ok.stdout
