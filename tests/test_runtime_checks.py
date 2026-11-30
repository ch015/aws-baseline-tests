"""ours-runtime checks against an in-process Moto server on loopback (no tofu, offline).

Resources are created with boto3 through abt.guard.client, then each check is asserted
on hand-built pass, fail and na states.
"""

import json

import pytest

from abt import guard
from abt.egress import EgressGate
from abt.catalog import load_catalog
from abt.runtime_checks import CHECKS, Ctx, run_check

moto_server = pytest.importorskip("moto.server")

TLS_DENY = {"Version": "2012-10-17", "Statement": [{
    "Effect": "Deny", "Principal": "*", "Action": "s3:*", "Resource": ["arn:aws:s3:::abt-bucket", "arn:aws:s3:::abt-bucket/*"],
    "Condition": {"Bool": {"aws:SecureTransport": "false"}}}]}
ADMIN = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "*", "Resource": "*"}]}
READ = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "s3:Get*", "Resource": "*"}]}
TRUST = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "sts:AssumeRole",
                                                  "Principal": {"Service": "ec2.amazonaws.com"}}]}


@pytest.fixture(scope="module")
def server():
    mp = pytest.MonkeyPatch()
    mp.setenv("MOTO_IAM_LOAD_MANAGED_POLICIES", "true")
    srv = moto_server.ThreadedMotoServer(ip_address="127.0.0.1", port=0, verbose=False)
    srv.start()
    host, port = srv.get_host_and_port()
    gate = EgressGate(f"http://{host}:{port}").start()
    yield f"http://{host}:{port}", gate
    gate.stop()
    srv.stop()
    mp.undo()


@pytest.fixture()
def ctx(server):
    import urllib.request

    endpoint, gate = server
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    opener.open(urllib.request.Request(f"{endpoint}/moto-api/reset", data=b"", method="POST"), timeout=10)
    gate.refused.clear()  # refusals from an earlier test (the closed-port case) are not this test's
    yield Ctx(lambda svc: guard.client(svc, endpoint, proxy=gate.url))
    assert gate.refused == [], "a check tried to reach something other than the emulator"


def v(q, ctx):
    return run_check(q, ctx).verdict


def test_checks_match_the_catalog_runtime_items_and_apis():
    cat = load_catalog()
    runtime_items = {q for q in cat.ids() if cat[q]["implemented"].get("runtime")}
    assert runtime_items == set(CHECKS)
    for q in CHECKS:
        assert set(cat[q]["class"]) & {"E", "E-inproc"}, q


def test_observations_name_exactly_the_catalog_apis(ctx):
    cat = load_catalog()
    ctx("s3").create_bucket(Bucket="abt-bucket")
    for q in CHECKS:
        res = run_check(q, ctx)
        got = sorted((o.service, o.api) for o in res.observations)
        want = sorted((a["service"], a["api"]) for a in cat[q]["apis"])
        assert got == want, q


def test_password_policy_items(ctx):
    assert v("2.8", ctx) == v("2.9", ctx) == "fail"  # no policy: AWS defaults
    ctx("iam").update_account_password_policy(MinimumPasswordLength=14, PasswordReusePrevention=24)
    assert v("2.8", ctx) == v("2.9", ctx) == "pass"
    ctx("iam").update_account_password_policy(MinimumPasswordLength=13, PasswordReusePrevention=23)
    assert v("2.8", ctx) == v("2.9", ctx) == "fail"


def test_2_13_direct_user_policies(ctx):
    iam = ctx("iam")
    assert v("2.13", ctx) == "na"
    iam.create_user(UserName="alice")
    assert v("2.13", ctx) == "pass"
    iam.put_user_policy(UserName="alice", PolicyName="p", PolicyDocument=json.dumps(READ))
    assert v("2.13", ctx) == "fail"
    iam.delete_user_policy(UserName="alice", PolicyName="p")
    iam.attach_user_policy(UserName="alice", PolicyArn="arn:aws:iam::aws:policy/ReadOnlyAccess")
    assert v("2.13", ctx) == "fail"


def test_2_14_full_admin_on_every_carrier(ctx):
    iam = ctx("iam")
    assert v("2.14", ctx) == "na"
    arn = iam.create_policy(PolicyName="admin", PolicyDocument=json.dumps(ADMIN))["Policy"]["Arn"]
    assert v("2.14", ctx) == "pass"  # unattached customer policy is ignored
    iam.create_group(GroupName="ops")
    iam.attach_group_policy(GroupName="ops", PolicyArn=arn)
    assert v("2.14", ctx) == "fail"
    iam.detach_group_policy(GroupName="ops", PolicyArn=arn)
    iam.create_role(RoleName="r", AssumeRolePolicyDocument=json.dumps(TRUST))
    iam.put_role_policy(RoleName="r", PolicyName="inline", PolicyDocument=json.dumps(ADMIN))
    assert v("2.14", ctx) == "fail"
    iam.delete_role_policy(RoleName="r", PolicyName="inline")
    iam.attach_role_policy(RoleName="r", PolicyArn="arn:aws:iam::aws:policy/AdministratorAccess")
    assert v("2.14", ctx) == "fail"
    iam.detach_role_policy(RoleName="r", PolicyArn="arn:aws:iam::aws:policy/AdministratorAccess")
    iam.attach_role_policy(RoleName="r", PolicyArn="arn:aws:iam::aws:policy/ReadOnlyAccess")
    assert v("2.14", ctx) == "pass"


def test_2_16_instance_profiles(ctx):
    ec2, iam = ctx("ec2"), ctx("iam")
    assert v("2.16", ctx) == "na"
    iam.create_role(RoleName="app", AssumeRolePolicyDocument=json.dumps(TRUST))
    iam.create_instance_profile(InstanceProfileName="app")
    iam.add_role_to_instance_profile(InstanceProfileName="app", RoleName="app")
    ec2.run_instances(ImageId="ami-0abcdef1234567890", MinCount=1, MaxCount=1,
                      IamInstanceProfile={"Name": "app"})
    assert v("2.16", ctx) == "pass"
    ec2.run_instances(ImageId="ami-0abcdef1234567890", MinCount=1, MaxCount=1)
    assert v("2.16", ctx) == "fail"


def test_3_1_1_tls_policy_variants(ctx):
    s3 = ctx("s3")
    assert v("3.1.1", ctx) == "na"
    s3.create_bucket(Bucket="abt-bucket")
    assert v("3.1.1", ctx) == "fail"  # no policy
    s3.put_bucket_policy(Bucket="abt-bucket", Policy=json.dumps(TLS_DENY))
    assert v("3.1.1", ctx) == "pass"
    lower = json.loads(json.dumps(TLS_DENY).replace("aws:SecureTransport", "aws:securetransport")
                       .replace('"Bool"', '"BoolIfExists"'))
    s3.put_bucket_policy(Bucket="abt-bucket", Policy=json.dumps(lower))
    assert v("3.1.1", ctx) == "pass"
    wrong = json.loads(json.dumps(TLS_DENY).replace('"false"', '"true"'))
    s3.put_bucket_policy(Bucket="abt-bucket", Policy=json.dumps(wrong))
    assert v("3.1.1", ctx) == "fail"


def test_3_1_4_bucket_or_account_block(ctx):
    s3, s3c = ctx("s3"), ctx("s3control")
    assert v("3.1.4", ctx) == "na"
    s3.create_bucket(Bucket="abt-bucket")
    assert v("3.1.4", ctx) == "fail"
    on = {k: True for k in ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")}
    s3.put_public_access_block(Bucket="abt-bucket", PublicAccessBlockConfiguration=on)
    assert v("3.1.4", ctx) == "pass"
    s3.put_public_access_block(Bucket="abt-bucket", PublicAccessBlockConfiguration={**on, "RestrictPublicBuckets": False})
    assert v("3.1.4", ctx) == "fail"
    s3c.put_public_access_block(AccountId="123456789012", PublicAccessBlockConfiguration=on)
    assert v("3.1.4", ctx) == "pass"


def _db(rds, ident, **kw):
    rds.create_db_instance(DBInstanceIdentifier=ident, DBInstanceClass="db.t3.micro", Engine="postgres",
                           MasterUsername="abtadmin", MasterUserPassword="not-a-secret-1", AllocatedStorage=20, **kw)


def test_rds_items(ctx):
    rds = ctx("rds")
    for q in ("3.2.1", "3.2.2", "3.2.3"):
        assert v(q, ctx) == "na"
    _db(rds, "good", StorageEncrypted=True, AutoMinorVersionUpgrade=True, PubliclyAccessible=False)
    assert [v(q, ctx) for q in ("3.2.1", "3.2.2", "3.2.3")] == ["pass", "pass", "pass"]
    _db(rds, "bad", StorageEncrypted=False, AutoMinorVersionUpgrade=False, PubliclyAccessible=True)
    assert [v(q, ctx) for q in ("3.2.1", "3.2.2", "3.2.3")] == ["fail", "fail", "fail"]


def test_3_2_1_judges_cluster_members_through_the_cluster(ctx):
    rds = ctx("rds")
    rds.create_db_cluster(DBClusterIdentifier="c", Engine="aurora-postgresql", MasterUsername="abtadmin",
                          MasterUserPassword="not-a-secret-1", StorageEncrypted=True)
    rds.create_db_instance(DBInstanceIdentifier="c-1", DBInstanceClass="db.t4g.medium",
                           Engine="aurora-postgresql", DBClusterIdentifier="c")
    assert v("3.2.1", ctx) == "pass"


def test_3_3_1_efs(ctx):
    efs = ctx("efs")
    assert v("3.3.1", ctx) == "na"
    efs.create_file_system(CreationToken="a", Encrypted=True)
    assert v("3.3.1", ctx) == "pass"
    efs.create_file_system(CreationToken="b", Encrypted=False)
    assert v("3.3.1", ctx) == "fail"


def test_api_failure_becomes_error_not_na(server):
    bad = Ctx(lambda svc: guard.client(svc, "http://127.0.0.1:9", proxy=server[1].url))  # closed port
    res = run_check("2.8", bad)
    assert res.verdict == "error"


def test_guard_violation_is_not_swallowed(server, monkeypatch):
    def boom(_ctx):
        raise guard.GuardError("blocked")
    monkeypatch.setitem(CHECKS, "2.8", boom)
    with pytest.raises(guard.GuardError):
        run_check("2.8", Ctx(lambda svc: None))


def _support(q, res):
    from abt.runtime import attribute_support

    return attribute_support(load_catalog(), {("x", q): [o.__dict__ for o in res.observations]}, [q])[q]


def test_nothing_to_read_is_not_counted_as_unsupported(ctx):
    """An empty list or a NoSuch* answer means the account has nothing of that kind; it says
    nothing about Attribute Support (found in the M-04 rerun: 3.2.1 left Q_v,b on a sample
    with DB instances but no cluster)."""
    _db(ctx("rds"), "abt-db", StorageEncrypted=True)
    res = run_check("3.2.1", ctx)
    assert res.verdict == "pass" and _support("3.2.1", res)["unsupported"] == []
    ctx("s3").create_bucket(Bucket="abt-bucket")
    for q in ("3.1.1", "3.1.4"):
        res = run_check(q, ctx)
        assert res.verdict == "fail" and _support(q, res)["unsupported"] == [], q
