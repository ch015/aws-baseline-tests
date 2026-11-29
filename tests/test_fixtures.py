import re

import pytest

from abt.catalog import load_catalog
from abt.fixtures import load_fixtures
from abt.iac import verify_plans
from abt.impact import compute_impacts
from abt.scoring import MIN_NEG, MIN_POS, item_sets


@pytest.fixture(scope="module")
def data():
    catalog = load_catalog()
    fixtures = load_fixtures()
    return catalog, fixtures, compute_impacts(catalog, fixtures)


def test_committed_plans_match_inputs():
    assert verify_plans() == []


def test_every_mutant_review_is_consistent(data):
    _, _, impacts = data
    problems = {fid: imp.problems for fid, imp in impacts.items() if imp.problems}
    assert problems == {}


def test_v01_dod_minimum_fixture_counts(data):
    catalog, fixtures, impacts = data
    sets = item_sets(catalog, fixtures, impacts)
    for q in catalog.implemented_static():
        assert len(sets.negatives[q]) >= MIN_NEG, q
        assert len(sets.positives[q]) >= MIN_POS, q


def test_mutants_use_two_operator_kinds_per_item(data):
    catalog, fixtures, impacts = data
    by_id = {f.id: f for f in fixtures}
    sets = item_sets(catalog, fixtures, impacts)
    for q, mutants in sets.negatives.items():
        assert len({by_id[m].expected_doc["operator"] for m in mutants}) >= 2, q


def test_numeric_items_have_boundary_fixtures(data):
    catalog, fixtures, _ = data
    by_id = {f.id: f for f in fixtures}
    assert by_id["iam_password/m-length-13"].expected == {"2.8": "fail"}
    assert by_id["iam_password/m-reuse-23"].expected == {"2.9": "fail"}
    assert 'minimum_password_length        = 14' in by_id["iam_password/baseline"].main_tf.read_text()


def test_fixtures_use_no_real_identifiers():
    for f in load_fixtures():
        text = f.main_tf.read_text()
        assert "AKIA" not in text
        # RDS fixtures use manage_master_user_password; no literal passwords anywhere.
        assert not re.search(r"^\s*(master_)?password\s*=", text, re.M), f.id
