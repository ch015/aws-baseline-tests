"""`abt scan account` (v0.3) against an in-process Moto server on loopback.

The scan goes through abt.readonly.ReadOnlySession in emulator mode, the same code path a
real account scan uses apart from credentials and endpoint. Resources are created with a
separate, plain boto3 client (the scan session itself cannot write).
"""

import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import boto3
import pytest

from abt.account_checks import ACCOUNT_CHECKS
from abt.catalog import load_catalog
from abt.readonly import ALLOWED, NAMED_EXCEPTIONS, READ_PREFIXES, ReadOnlySession, ReadOnlyViolation, iam_policy
from abt.scan import scan_account, scan_items

moto_server = pytest.importorskip("moto.server")
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def endpoint():
    mp = pytest.MonkeyPatch()
    mp.setenv("MOTO_IAM_LOAD_MANAGED_POLICIES", "true")
    srv = moto_server.ThreadedMotoServer(ip_address="127.0.0.1", port=0, verbose=False)
    srv.start()
    host, port = srv.get_host_and_port()
    yield f"http://{host}:{port}"
    srv.stop()
    mp.undo()


@pytest.fixture()
def aws(endpoint):
    """Writer clients for test setup only, after a reset of the emulator."""
    import urllib.request

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    opener.open(urllib.request.Request(f"{endpoint}/moto-api/reset", data=b"", method="POST"), timeout=10)

    def make(service, region="us-east-1"):
        return boto3.client(service, endpoint_url=endpoint, region_name=region, aws_access_key_id="testing",
                            aws_secret_access_key="testing")

    return make


def scan(endpoint, items, regions=("us-east-1",), now=None):
    session = ReadOnlySession(endpoint_url=endpoint)
    report = scan_account(session, list(regions), items=items, log=lambda *_: None, now=now)
    return {(r.cis_id, r.region): r for r in report.results}, report


def status(endpoint, q, region="us-east-1", **kw):
    got, _ = scan(endpoint, [q], **kw)
    key = (q, None) if (q, None) in got else (q, region)
    return got[key].status, got[key]


# ------------------------------------------------------------------ read-only guard

def test_allow_list_is_read_only_by_name():
    for (svc, op) in ALLOWED:
        assert op.startswith(READ_PREFIXES) or (svc, op) in NAMED_EXCEPTIONS, (svc, op)


def test_scan_session_refuses_writes_before_sending(endpoint, aws):
    s = ReadOnlySession(endpoint_url=endpoint)
    with pytest.raises(ReadOnlyViolation):
        s.client("iam").create_user(UserName="x")
    with pytest.raises(ReadOnlyViolation):
        s.client("ec2").authorize_security_group_ingress(GroupId="sg-1", IpPermissions=[])
    with pytest.raises(ReadOnlyViolation):
        s.client("s3control").put_public_access_block(AccountId="123456789012", PublicAccessBlockConfiguration={})
    assert aws("iam").list_users()["Users"] == []  # nothing reached the emulator


def test_emulator_session_is_loopback_only_and_ignores_profiles():
    from abt.guard import GuardError

    with pytest.raises(GuardError):
        ReadOnlySession(endpoint_url="http://10.0.0.1:4566")
    with pytest.raises(GuardError):
        ReadOnlySession(endpoint_url="https://127.0.0.1:4566")
    with pytest.raises(GuardError):
        ReadOnlySession(endpoint_url="http://127.0.0.1:4566", profile="prod")


def test_every_check_api_is_on_the_allow_list():
    """The catalog's apis for account items are all allow-listed (or IAM-free)."""
    cat = load_catalog()
    ops = {(svc, op) for svc, op in ALLOWED}
    for q in scan_items("account"):
        for api in cat[q]["apis"]:
            name = api["api"].split("(")[0]
            assert (api["service"], name) in ops, (q, api)


def test_published_iam_policy_matches_the_allow_list():
    published = json.loads((ROOT / "docs" / "iam-policy.json").read_text())
    assert published == iam_policy()
    actions = published["Statement"][0]["Action"]
    assert all(":" in a and not a.split(":")[1].startswith(("Put", "Create", "Delete", "Update", "Attach")) for a in actions)


def test_registry_covers_exactly_the_catalog_account_items():
    assert set(ACCOUNT_CHECKS) == set(scan_items("account"))


# ------------------------------------------------------------------ checks

def test_password_policy_and_console_mfa(endpoint, aws):
    iam = aws("iam")
    iam.update_account_password_policy(MinimumPasswordLength=14, PasswordReusePrevention=24)
    iam.create_user(UserName="alice")
    iam.create_login_profile(UserName="alice", Password="abt-test-" + "a" * 8)  # dummy, emulator only
    got, _ = scan(endpoint, ["2.8", "2.9", "2.10"])
    assert got[("2.8", None)].status == "pass" and got[("2.9", None)].status == "pass"
    assert got[("2.10", None)].status == "fail" and got[("2.10", None)].resources == ["alice"]


def test_root_checks(endpoint, aws):
    assert status(endpoint, "2.5")[0] == "fail"  # Moto: root has no MFA
    st, r = status(endpoint, "2.4")
    assert st == "pass", r.reason  # Moto has no root row: GetAccountSummary fallback


def test_security_groups_and_default_group(endpoint, aws):
    ec2 = aws("ec2")
    vpc = ec2.create_vpc(CidrBlock="10.1.0.0/16")["Vpc"]["VpcId"]
    sg = ec2.create_security_group(GroupName="ssh", Description="t", VpcId=vpc)["GroupId"]
    ec2.authorize_security_group_ingress(GroupId=sg, IpPermissions=[
        {"IpProtocol": "tcp", "FromPort": 20, "ToPort": 25, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]}])
    v6 = ec2.create_security_group(GroupName="rdp6", Description="t", VpcId=vpc)["GroupId"]
    ec2.authorize_security_group_ingress(GroupId=v6, IpPermissions=[
        {"IpProtocol": "tcp", "FromPort": 3389, "ToPort": 3389, "Ipv6Ranges": [{"CidrIpv6": "::/0"}]}])
    web = ec2.create_security_group(GroupName="web", Description="t", VpcId=vpc)["GroupId"]
    ec2.authorize_security_group_ingress(GroupId=web, IpPermissions=[
        {"IpProtocol": "tcp", "FromPort": 443, "ToPort": 443, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]}])
    got, _ = scan(endpoint, ["6.3", "6.4", "6.5"])
    assert got[("6.3", "us-east-1")].resources == [sg]
    assert got[("6.4", "us-east-1")].resources == [v6]
    assert got[("6.5", "us-east-1")].status == "fail"  # default groups keep their default rules


def test_nacl_default_allows_all_and_fails(endpoint, aws):
    aws("ec2").create_vpc(CidrBlock="10.2.0.0/16")
    assert status(endpoint, "6.2")[0] == "fail"


def test_nacl_rules_are_read_in_rule_number_order(endpoint, aws):
    """Review v0.3 m-02: the first matching rule decides. Denies for 22 and 3389 before an
    allow-all close both ports; an allow-all before a deny leaves them open."""
    ec2 = aws("ec2")
    vpc = ec2.create_vpc(CidrBlock="10.3.0.0/16")["Vpc"]["VpcId"]

    def acl(entries):
        a = ec2.create_network_acl(VpcId=vpc)["NetworkAcl"]["NetworkAclId"]
        for no, action, proto, ports, cidr in entries:
            kw = {"PortRange": {"From": ports[0], "To": ports[1]}} if ports else {}
            ec2.create_network_acl_entry(NetworkAclId=a, RuleNumber=no, Protocol=proto, RuleAction=action,
                                         Egress=False, **({"Ipv6CidrBlock": cidr} if ":" in cidr else
                                                          {"CidrBlock": cidr}), **kw)
        return a

    closed = acl([(50, "deny", "6", (22, 22), "0.0.0.0/0"), (60, "deny", "6", (3389, 3389), "0.0.0.0/0"),
                  (100, "allow", "-1", None, "0.0.0.0/0")])
    open_first = acl([(50, "allow", "-1", None, "0.0.0.0/0"), (100, "deny", "6", (22, 22), "0.0.0.0/0")])
    one_open = acl([(50, "deny", "6", (22, 22), "0.0.0.0/0"), (100, "allow", "6", (0, 65535), "0.0.0.0/0")])
    narrow_deny = acl([(50, "deny", "6", (22, 22), "203.0.113.0/24"), (60, "deny", "6", (3389, 3389), "0.0.0.0/0"),
                       (100, "allow", "-1", None, "0.0.0.0/0")])
    v6_closed = acl([(50, "deny", "-1", None, "::/0"), (100, "allow", "-1", None, "::/0")])
    got, _ = scan(endpoint, ["6.2"])
    bad = set(got[("6.2", "us-east-1")].resources)
    assert closed not in bad and v6_closed not in bad
    assert {open_first, one_open, narrow_deny} <= bad


def test_ebs_default_encryption_per_region(endpoint, aws):
    aws("ec2", "eu-west-1").enable_ebs_encryption_by_default()
    got, _ = scan(endpoint, ["6.1.1"], regions=("us-east-1", "eu-west-1"))
    assert got[("6.1.1", "us-east-1")].status == "fail"
    assert got[("6.1.1", "eu-west-1")].status == "pass"


def test_kms_rotation(endpoint, aws):
    kms = aws("kms")
    on = kms.create_key()["KeyMetadata"]["KeyId"]
    kms.enable_key_rotation(KeyId=on)
    assert status(endpoint, "4.6")[0] == "pass"
    off = kms.create_key()["KeyMetadata"]["KeyId"]
    kms.create_key(KeySpec="RSA_2048", KeyUsage="SIGN_VERIFY")  # not judged
    st, r = status(endpoint, "4.6")
    assert st == "fail" and r.resources == [off]


class _Denying:
    """A read-only scan client whose `op` answers AccessDenied for the calls `match` picks:
    what a KMS key policy or a bucket policy that excludes the scanning principal does."""

    def __init__(self, client, op, match):
        self._c, self._op, self._match = client, op, match

    def __getattr__(self, name):
        attr = getattr(self._c, name)
        if name != self._op:
            return attr

        def call(**kw):
            if self._match(kw):
                from botocore.exceptions import ClientError

                raise ClientError({"Error": {"Code": "AccessDeniedException", "Message": "denied"}}, name)
            return attr(**kw)

        return call


def _ctx(endpoint, service, op, match):
    from abt.runtime_checks import Ctx

    session = ReadOnlySession(endpoint_url=endpoint)

    def factory(svc):
        c = session.client(svc, "us-east-1")
        return _Denying(c, op, match) if svc == service else c

    return Ctx(factory, region="us-east-1")


def test_kms_key_denied_does_not_hide_the_other_keys(endpoint, aws):
    """Review v0.3 m-03: one key that refuses DescribeKey / GetKeyRotationStatus must not turn
    4.6 into an error for the whole region."""
    import abt.account_checks as ac

    kms = aws("kms")
    off = kms.create_key()["KeyMetadata"]["KeyId"]
    hidden = kms.create_key()["KeyMetadata"]["KeyId"]
    r = ac.check_4_6(_ctx(endpoint, "kms", "describe_key", lambda kw: kw["KeyId"] == hidden))
    assert r.verdict == "fail" and r.resources == [off]
    assert hidden in r.reason  # named as not read
    kms.enable_key_rotation(KeyId=off)
    r = ac.check_4_6(_ctx(endpoint, "kms", "get_key_rotation_status", lambda kw: kw["KeyId"] == hidden))
    assert r.verdict == "error" and hidden in r.reason and "AccessDenied" in r.reason


def test_bucket_policy_denied_does_not_hide_the_other_buckets(endpoint, aws):
    import abt.account_checks as ac

    s3 = aws("s3")
    s3.create_bucket(Bucket="abt-open")
    s3.create_bucket(Bucket="abt-locked")
    r = ac.ACCOUNT_CHECKS["3.1.1"][0](_ctx(endpoint, "s3", "get_bucket_policy",
                                           lambda kw: kw["Bucket"] == "abt-locked"))
    assert r.verdict == "fail" and r.resources == ["abt-open"] and "abt-locked" in r.reason
    s3.put_bucket_policy(Bucket="abt-open", Policy=json.dumps({"Version": "2012-10-17", "Statement": [{
        "Effect": "Deny", "Principal": "*", "Action": "s3:*", "Resource": ["arn:aws:s3:::abt-open/*"],
        "Condition": {"Bool": {"aws:SecureTransport": "false"}}}]}))
    r = ac.ACCOUNT_CHECKS["3.1.1"][0](_ctx(endpoint, "s3", "get_bucket_policy",
                                           lambda kw: kw["Bucket"] == "abt-locked"))
    assert r.verdict == "error" and "abt-locked" in r.reason


def test_flow_logs(endpoint, aws):
    ec2 = aws("ec2")
    aws("s3").create_bucket(Bucket="abt-flow")  # Moto checks that the destination exists
    vpcs = [v["VpcId"] for v in ec2.describe_vpcs()["Vpcs"]]
    for v in vpcs:
        ec2.create_flow_logs(ResourceIds=[v], ResourceType="VPC", TrafficType="ALL", LogDestinationType="s3",
                             LogDestination="arn:aws:s3:::abt-flow")
    assert status(endpoint, "4.7")[0] == "pass"
    extra = ec2.create_vpc(CidrBlock="10.3.0.0/16")["Vpc"]["VpcId"]
    st, r = status(endpoint, "4.7")
    assert st == "fail" and r.resources == [extra]


def test_cloudtrail_items(endpoint, aws):
    s3 = aws("s3")
    s3.create_bucket(Bucket="abt-trail")
    ct = aws("cloudtrail")
    ct.create_trail(Name="single", S3BucketName="abt-trail")
    ct.start_logging(Name="single")
    got, _ = scan(endpoint, ["4.1", "4.2", "4.4", "4.5"])
    assert got[("4.1", None)].status == "fail"
    assert got[("4.2", None)].status == "fail" and got[("4.5", None)].status == "fail"
    assert got[("4.4", None)].status == "fail"
    ct.create_trail(Name="org", S3BucketName="abt-trail", IsMultiRegionTrail=True, EnableLogFileValidation=True,
                    KmsKeyId="alias/abt")
    ct.start_logging(Name="org")
    s3.create_bucket(Bucket="abt-logs")
    s3.put_bucket_policy(Bucket="abt-logs", Policy=json.dumps({"Version": "2012-10-17", "Statement": [{
        "Effect": "Allow", "Principal": {"Service": "logging.s3.amazonaws.com"}, "Action": "s3:PutObject",
        "Resource": "arn:aws:s3:::abt-logs/*"}]}))
    s3.put_bucket_logging(Bucket="abt-trail", BucketLoggingStatus={"LoggingEnabled": {
        "TargetBucket": "abt-logs", "TargetPrefix": "t/"}})
    got, _ = scan(endpoint, ["4.1", "4.2", "4.4"])
    assert got[("4.1", None)].status == "pass", got[("4.1", None)].reason
    assert got[("4.2", None)].resources == ["single"]  # the single-region trail still lacks validation
    assert got[("4.4", None)].status == "pass"


def test_cloudtrail_items_see_trails_of_every_scanned_region(endpoint, aws):
    """Review v0.3 M-03: a single-region trail in the second scanned region is not
    visible from the first one. It must be judged, not reported as "no trail"."""
    aws("s3", "eu-west-1").create_bucket(Bucket="abt-eu-trail",
                                         CreateBucketConfiguration={"LocationConstraint": "eu-west-1"})
    ct = aws("cloudtrail", "eu-west-1")
    ct.create_trail(Name="eu-only", S3BucketName="abt-eu-trail")
    ct.start_logging(Name="eu-only")
    got, _ = scan(endpoint, ["4.1", "4.2", "4.4", "4.5"], regions=("us-east-1", "eu-west-1"))
    assert got[("4.1", None)].status == "fail" and "eu-only: single region" in got[("4.1", None)].reason
    assert got[("4.2", None)].status == "fail" and got[("4.2", None)].resources == ["eu-only"]
    assert got[("4.5", None)].status == "fail" and got[("4.5", None)].resources == ["eu-only"]
    assert got[("4.4", None)].status == "fail" and got[("4.4", None)].resources == ["abt-eu-trail"]
    # Scanning only us-east-1 cannot see it; the reason says where abt looked.
    got, _ = scan(endpoint, ["4.1", "4.2"], regions=("us-east-1",))
    assert "us-east-1" in got[("4.1", None)].reason and "us-east-1" in got[("4.2", None)].reason


def test_multi_region_trail_seen_from_several_regions_counts_once(endpoint, aws):
    aws("s3").create_bucket(Bucket="abt-org-trail")
    ct = aws("cloudtrail")
    ct.create_trail(Name="org", S3BucketName="abt-org-trail", IsMultiRegionTrail=True)
    ct.start_logging(Name="org")
    got, _ = scan(endpoint, ["4.1", "4.2"], regions=("us-east-1", "eu-west-1", "ap-northeast-2"))
    assert got[("4.1", None)].status == "pass" and got[("4.1", None)].resources == ["org"]
    assert got[("4.2", None)].resources == ["org"]


def test_config_recorder(endpoint, aws):
    assert status(endpoint, "4.3")[0] == "fail"
    cfg = aws("config")
    cfg.put_configuration_recorder(ConfigurationRecorder={
        "name": "default", "roleARN": "arn:aws:iam::123456789012:role/config",
        "recordingGroup": {"allSupported": True, "includeGlobalResourceTypes": True}})
    assert status(endpoint, "4.3")[0] == "fail"  # not recording yet
    aws("s3").create_bucket(Bucket="abt-config")
    cfg.put_delivery_channel(DeliveryChannel={"name": "default", "s3BucketName": "abt-config"})
    cfg.start_configuration_recorder(ConfigurationRecorderName="default")
    assert status(endpoint, "4.3")[0] == "pass"


def test_support_role(endpoint, aws):
    iam = aws("iam")
    assert status(endpoint, "2.15")[0] == "fail"
    iam.create_role(RoleName="support", AssumeRolePolicyDocument=json.dumps({"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Principal": {"AWS": "arn:aws:iam::123456789012:root"}, "Action": "sts:AssumeRole"}]}))
    iam.attach_role_policy(RoleName="support", PolicyArn="arn:aws:iam::aws:policy/AWSSupportAccess")
    assert status(endpoint, "2.15")[0] == "pass"


def test_imdsv2(endpoint, aws):
    ec2 = aws("ec2")
    ami = ec2.describe_images()["Images"][0]["ImageId"]
    req = ec2.run_instances(ImageId=ami, MinCount=1, MaxCount=1,
                            MetadataOptions={"HttpTokens": "required"})["Instances"][0]["InstanceId"]
    assert status(endpoint, "6.7")[0] == "pass"
    opt = ec2.run_instances(ImageId=ami, MinCount=1, MaxCount=1,
                            MetadataOptions={"HttpTokens": "optional"})["Instances"][0]["InstanceId"]
    st, r = status(endpoint, "6.7")
    assert st == "fail" and r.resources == [opt] and req not in r.resources


def test_security_hub_not_enabled_fails(endpoint, aws):
    assert status(endpoint, "5.16")[0] == "fail"
    aws("securityhub").enable_security_hub()
    assert status(endpoint, "5.16")[0] == "pass"


# ------------------------------------------------------------------ time-dependent (credential report)

def _report(rows):
    head = ("user,arn,user_creation_time,password_enabled,password_last_used,password_last_changed,"
            "mfa_active,access_key_1_active,access_key_1_last_rotated,access_key_1_last_used_date,"
            "access_key_2_active,access_key_2_last_rotated,access_key_2_last_used_date")
    return {"credential_report": [dict(zip(head.split(","), r.split(","), strict=True)) for r in rows]}


def test_unused_and_old_credentials_with_a_fixed_clock():
    from abt.account_checks import check_2_11, check_2_12
    from abt.runtime_checks import Ctx

    now = datetime(2026, 12, 1, tzinfo=UTC)
    old = (now - timedelta(days=120)).isoformat()
    recent = (now - timedelta(days=3)).isoformat()
    memo = _report([
        f"<root_account>,arn,{old},not_supported,{recent},not_supported,true,false,N/A,N/A,false,N/A,N/A",
        f"stale,arn,{old},true,{old},{old},true,true,{old},{old},false,N/A,N/A",
        f"fresh,arn,{old},true,{recent},{old},true,true,{recent},{recent},false,N/A,N/A",
        f"never,arn,{old},false,N/A,N/A,false,true,{old},N/A,false,N/A,N/A",
    ])
    memo["now"] = now
    ctx = Ctx(lambda svc: None, memo=memo)
    r11 = check_2_11(ctx)
    assert r11.verdict == "fail"
    assert r11.resources == ["never (access key 1)", "stale (access key 1)", "stale (password)"]
    r12 = check_2_12(ctx)
    assert r12.verdict == "fail" and r12.resources == ["never (access key 1)", "stale (access key 1)"]


# ------------------------------------------------------------------ whole scan and CLI

def test_full_scan_runs_every_item_and_reports_errors_not_crashes(endpoint, aws):
    _, report = scan(endpoint, None, regions=("us-east-1", "eu-west-1"))
    items = {r.cis_id for r in report.results}
    assert items == set(scan_items("account"))
    by = {(r.cis_id, r.region): r for r in report.results}
    # Moto has no IAM Access Analyzer: an error with the operation named, not a crash.
    assert by[("2.18", "us-east-1")].status == "error" and "ListAnalyzers" in by[("2.18", "us-east-1")].reason
    assert report.exit_code() == 1


def test_cli_scan_account_writes_all_formats_and_exit_code(endpoint, aws, tmp_path):
    aws("iam").update_account_password_policy(MinimumPasswordLength=8)
    proc = subprocess.run([sys.executable, "-m", "abt.cli", "scan", "account", "--endpoint-url", endpoint,
                           "--region", "us-east-1", "--yes", "--only", "2.8,2.9", "--out", str(tmp_path),
                           "--stdout", "json"], capture_output=True, text=True, timeout=300)
    assert proc.returncode == 1, proc.stderr
    assert "Account:   123456789012" in proc.stderr
    doc = json.loads(proc.stdout)
    assert doc["summary"]["fail"] == 2 and doc["target"]["session"] == "emulator"
    assert {p.name for p in tmp_path.iterdir()} == {"report.md", "report.html", "findings.json", "findings.sarif"}


def test_cli_without_yes_on_a_pipe_refuses(endpoint):
    proc = subprocess.run([sys.executable, "-m", "abt.cli", "scan", "account", "--endpoint-url", endpoint,
                           "--region", "us-east-1"], capture_output=True, text=True, timeout=120,
                          stdin=subprocess.DEVNULL)
    assert proc.returncode == 2 and "pass --yes" in proc.stderr


def test_cli_prints_the_iam_policy():
    proc = subprocess.run([sys.executable, "-m", "abt.cli", "scan", "account", "--print-iam-policy"],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0 and json.loads(proc.stdout) == iam_policy()


def test_demo_account_expectations_cover_every_account_item():
    """examples/account-demo/expected.yaml (abt verify account): ids stay strings (an
    unquoted 2.10 would load as the float 2.1) and cover exactly the account items."""
    import yaml

    raw = yaml.safe_load((ROOT / "examples" / "account-demo" / "expected.yaml").read_text())
    assert all(isinstance(k, str) for k in raw)
    assert set(raw) == set(scan_items("account"))
    assert set(raw.values()) <= {"pass", "fail", "na"}


def test_real_account_session_refuses_writes_too(monkeypatch, tmp_path):
    """The `aws` session kind (user credentials) carries the same hook. The test never
    reaches AWS: fake credentials, no config files, and every endpoint is a closed
    loopback port, so even a broken hook could not send anything out."""
    for k in ("AWS_PROFILE", "AWS_SESSION_TOKEN", "AWS_DEFAULT_PROFILE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "ABTTESTNOTAKEY000000")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "abt-test-not-a-secret")
    monkeypatch.setenv("AWS_CONFIG_FILE", str(tmp_path / "none"))
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "none"))
    monkeypatch.setenv("AWS_ENDPOINT_URL", "http://127.0.0.1:9")
    s = ReadOnlySession(default_region="us-east-1")
    assert s.kind == "aws"
    with pytest.raises(ReadOnlyViolation):
        s.client("iam").delete_account_password_policy()
    with pytest.raises(ReadOnlyViolation):
        s.client("ec2").modify_instance_metadata_options(InstanceId="i-1", HttpTokens="optional")
