"""M-04: every provider path that can attach a policy must be watched by 2.14 (and,
for users, by 2.13). The list comes from the provider schema (specs/provider/)."""

import json

from abt.catalog import load_catalog
from abt.paths import SPECS_DIR

CARRIERS = json.loads((SPECS_DIR / "provider" / "aws-6.74.0-iam-policy-carriers.json").read_text())["carriers"]


def _watched(q):
    return {(w["type"], w["attr"]) for w in load_catalog()[q]["iac_watch"]}


def test_every_policy_carrier_is_watched_by_2_14():
    missing = [(c["type"], c["attr"]) for c in CARRIERS if (c["type"], c["attr"]) not in _watched("2.14")]
    assert missing == []


def test_every_user_level_carrier_is_watched_by_2_13():
    user = [c for c in CARRIERS if c["type"].startswith("aws_iam_user_")]
    watched_types = {t for t, _ in _watched("2.13")}
    assert [c["type"] for c in user if c["type"] not in watched_types] == []
