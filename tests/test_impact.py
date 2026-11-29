from abt.catalog import load_catalog
from abt.impact import candidates, changed_attributes


def plan(*resources):
    return {"planned_values": {"root_module": {"resources": [
        {"address": f"{t}.{n}", "mode": "managed", "type": t, "name": n, "values": v}
        for t, n, v in resources]}}}


def test_attribute_change_is_detected():
    a = plan(("aws_efs_file_system", "x", {"encrypted": True}))
    b = plan(("aws_efs_file_system", "x", {"encrypted": False}))
    assert changed_attributes(a, b) == {"aws_efs_file_system": {"encrypted"}}


def test_added_resource_marks_all_attributes():
    a = plan()
    b = plan(("aws_iam_user_policy_attachment", "x", {"user": "u"}))
    assert changed_attributes(a, b) == {"aws_iam_user_policy_attachment": {"*"}}


def test_candidates_match_watch_lists():
    cat = load_catalog()
    assert candidates(cat, {"aws_iam_account_password_policy": {"minimum_password_length"}}) == {"2.8"}
    assert candidates(cat, {"aws_iam_user_policy_attachment": {"*"}}) == {"2.13", "2.14"}
    assert candidates(cat, {"aws_db_instance": {"*"}}) == {"3.2.1", "3.2.2", "3.2.3"}
    assert candidates(cat, {"aws_db_instance": {"storage_encrypted"}}) == {"3.2.1"}
    assert candidates(cat, {"aws_s3_bucket_public_access_block": {"block_public_policy"}}) == {"3.1.4"}
    assert candidates(cat, {"aws_iam_group": {"name"}}) == set()
