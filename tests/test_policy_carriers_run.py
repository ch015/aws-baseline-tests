"""M-04: each carrier has a mutant fixture proving the policy judges it."""

from abt.fixtures import load_fixtures


def test_role_level_admin_paths_have_mutants():
    ids = {f.id for f in load_fixtures()}
    for fid in ("iam_principals/m-admin-role-inline-block", "iam_principals/m-admin-role-managed-arns",
                "iam_principals/m-admin-role-attach-exclusive", "iam_principals/m-user-attach-exclusive"):
        assert fid in ids
