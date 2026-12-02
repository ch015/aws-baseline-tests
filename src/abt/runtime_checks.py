"""ours-runtime: CIS checks against the state of a (loopback) emulator, via boto3.

Each check reads the account the fixture was applied to and returns a verdict plus the
(API, attribute) observations used for Attribute Support (DESIGN §6.3). Semantics follow
the catalog `condition`, with one deliberate difference: a runtime check sees the whole
account, not the plan. An account-level setting the fixture does not manage is judged
as the account has it (for example, no password policy means AWS defaults, so 2.8 and
2.9 fail). Scoring compares only (fixture, item) pairs that have a reviewed expectation,
and Static-Runtime agreement compares only pairs where both sides decided.

Verdicts: pass, fail, na (nothing to judge), error (an API call failed or returned a
shape the check cannot read). Checks never write to the emulator.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import unquote

from botocore.exceptions import BotoCoreError, ClientError
from botocore.parsers import ResponseParserError

ADMIN_ARN = "arn:aws:iam::aws:policy/AdministratorAccess"


@dataclass
class Observation:
    service: str
    api: str
    attribute: str
    responded: bool
    value_present: bool
    # False when the call answered but there was nothing of that kind to read (no users,
    # no buckets, ...). Such calls say nothing about attribute support.
    exercised: bool = True


@dataclass
class CheckResult:
    verdict: str
    reason: str
    observations: list[Observation] = field(default_factory=list)
    resources: list[str] = field(default_factory=list)


class Ctx:
    """boto3 clients for one emulator, created lazily through abt.guard.client."""

    def __init__(self, factory: Callable[[str], object], *, region: str = "us-east-1",
                 memo: dict | None = None):
        self._factory = factory
        self._clients: dict[str, object] = {}
        self.region = region
        # Answers shared by several checks in one scan (credential report, account id, now).
        self.memo: dict = memo if memo is not None else {}

    def __call__(self, service: str):
        if service not in self._clients:
            self._clients[service] = self._factory(service)
        return self._clients[service]


def _code(exc: ClientError) -> str:
    return exc.response.get("Error", {}).get("Code", "")


def _as_list(v) -> list:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _doc(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    text = unquote(raw) if isinstance(raw, str) and raw.lstrip().startswith("%") else raw
    return json.loads(text)


def _statements(doc: dict) -> list[dict]:
    return [s for s in _as_list(doc.get("Statement")) if isinstance(s, dict)]


def _paginate(client, op: str, key: str, **kw) -> list:
    return _paginate_seen(client, op, key, **kw)[0]


def _paginate_seen(client, op: str, key: str, **kw) -> tuple[list, bool]:
    """Items over every page, and whether every page carried `key` (Attribute Support:
    an answer without the attribute is not support; review IMPL-v0.2 M-02)."""
    out, seen = [], True
    for page in client.get_paginator(op).paginate(**kw):
        seen = seen and key in page
        out.extend(page.get(key, []))
    return out, seen


# --------------------------------------------------------------------- IAM password

def _password_policy(ctx: Ctx, attr: str, minimum: int) -> CheckResult:
    obs = Observation("iam", "GetAccountPasswordPolicy", f"PasswordPolicy.{attr}", False, False)
    try:
        pol = ctx("iam").get_account_password_policy()["PasswordPolicy"]
    except ClientError as exc:
        if _code(exc) == "NoSuchEntity":
            # Nothing to read: says nothing about attribute support.
            obs.responded, obs.exercised = True, False
            return CheckResult("fail", "no account password policy: AWS defaults apply", [obs])
        raise
    obs.responded = True
    obs.value_present = attr in pol
    value = pol.get(attr, 0)
    verdict = "pass" if isinstance(value, int) and value >= minimum else "fail"
    return CheckResult(verdict, f"{attr}={pol.get(attr, 'absent')}", [obs], ["account"])


def check_2_8(ctx: Ctx) -> CheckResult:
    return _password_policy(ctx, "MinimumPasswordLength", 14)


def check_2_9(ctx: Ctx) -> CheckResult:
    return _password_policy(ctx, "PasswordReusePrevention", 24)


# --------------------------------------------------------------------- IAM principals

def check_2_13(ctx: Ctx) -> CheckResult:
    iam = ctx("iam")
    users = [u["UserName"] for u in _paginate(iam, "list_users", "Users")]
    o_att = Observation("iam", "ListAttachedUserPolicies", "AttachedPolicies", False, False)
    o_inl = Observation("iam", "ListUserPolicies", "PolicyNames", False, False)
    if not users:
        return CheckResult("na", "no IAM users", [o_att, o_inl])
    direct = []
    for name in users:
        # Every page (review IMPL-v0.2 m-02: AWS pages these lists at MaxItems=100).
        att, att_seen = _paginate_seen(iam, "list_attached_user_policies", "AttachedPolicies", UserName=name)
        o_att.responded, o_att.value_present = True, o_att.value_present or att_seen
        inl, inl_seen = _paginate_seen(iam, "list_user_policies", "PolicyNames", UserName=name)
        o_inl.responded, o_inl.value_present = True, o_inl.value_present or inl_seen
        if att or inl:
            direct.append(name)
    if direct:
        return CheckResult("fail", f"direct policies on {', '.join(sorted(direct))}", [o_att, o_inl], direct)
    return CheckResult("pass", f"{len(users)} user(s), no direct policies", [o_att, o_inl], users)


def _is_admin_statement(s: dict) -> bool:
    return (s.get("Effect") == "Allow" and "*" in _as_list(s.get("Action"))
            and "*" in _as_list(s.get("Resource")))


def check_2_14(ctx: Ctx) -> CheckResult:
    iam = ctx("iam")
    o_list = Observation("iam", "ListPolicies(OnlyAttached)", "Policies", False, False)
    o_ver = Observation("iam", "GetPolicyVersion", "PolicyVersion.Document", False, False)
    docs: list[tuple[str, dict]] = []
    attached: set[str] = set()

    kinds = (("user", "list_users", "Users", "UserName"),
             ("group", "list_groups", "Groups", "GroupName"),
             ("role", "list_roles", "Roles", "RoleName"))
    for kind, op, key, name_key in kinds:
        for p in _paginate(iam, op, key):
            name = p[name_key]
            names = _paginate(iam, f"list_{kind}_policies", "PolicyNames", **{name_key: name})
            for pn in names:
                doc = getattr(iam, f"get_{kind}_policy")(**{name_key: name, "PolicyName": pn})
                docs.append((f"{kind}/{name}/inline/{pn}", _doc(doc["PolicyDocument"])))
            for ap in _paginate(iam, f"list_attached_{kind}_policies", "AttachedPolicies", **{name_key: name}):
                attached.add(ap["PolicyArn"])

    listed, seen = _paginate_seen(iam, "list_policies", "Policies", OnlyAttached=True)
    o_list.responded, o_list.value_present = True, seen
    if not seen:
        return CheckResult("error", "ListPolicies(OnlyAttached) answered without Policies", [o_list, o_ver])
    attached |= {p["Arn"] for p in listed}
    local = _paginate(iam, "list_policies", "Policies", Scope="Local")
    for arn in sorted(attached):
        if arn == ADMIN_ARN:
            docs.append((arn, {"Statement": [{"Effect": "Allow", "Action": "*", "Resource": "*"}]}))
            continue
        pol = iam.get_policy(PolicyArn=arn)["Policy"]
        ver = iam.get_policy_version(PolicyArn=arn, VersionId=pol["DefaultVersionId"])["PolicyVersion"]
        o_ver.responded = True
        o_ver.value_present = o_ver.value_present or "Document" in ver
        docs.append((arn, _doc(ver["Document"])))

    if not docs and not local:
        return CheckResult("na", "no IAM policies", [o_list, o_ver])
    admin = sorted({src for src, doc in docs if any(_is_admin_statement(s) for s in _statements(doc))})
    if admin:
        return CheckResult("fail", f"full admin via {', '.join(admin)}", [o_list, o_ver], admin)
    return CheckResult("pass", f"{len(docs)} attached or inline document(s), none full admin",
                       [o_list, o_ver], [src for src, _ in docs])


# --------------------------------------------------------------------- EC2

def check_2_16(ctx: Ctx) -> CheckResult:
    obs = Observation("ec2", "DescribeInstances", "Reservations[].Instances[].IamInstanceProfile", False, False)
    res = _paginate(ctx("ec2"), "describe_instances", "Reservations",
                    Filters=[{"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}])
    obs.responded = True
    instances = [i for r in res for i in r.get("Instances", [])]
    if not instances:
        return CheckResult("na", "no instances", [obs])
    missing = [i["InstanceId"] for i in instances if not i.get("IamInstanceProfile", {}).get("Arn")]
    obs.value_present = any("IamInstanceProfile" in i for i in instances)
    if missing:
        return CheckResult("fail", f"no instance profile on {', '.join(missing)}", [obs], missing)
    return CheckResult("pass", f"{len(instances)} instance(s) with a profile", [obs],
                       [i["InstanceId"] for i in instances])


# --------------------------------------------------------------------- S3

def _buckets(ctx: Ctx) -> list[str]:
    return sorted(b["Name"] for b in ctx("s3").list_buckets().get("Buckets", []))


def _any_principal(principal) -> bool:
    """Same shapes as the static policy (i3_1_1.rego `any_principal`): "*" or AWS "*"."""
    if principal == "*":
        return True
    return isinstance(principal, dict) and "*" in _as_list(principal.get("AWS"))


def _denies_insecure_transport(s: dict) -> bool:
    if s.get("Effect") != "Deny":
        return False
    if not _any_principal(s.get("Principal")):
        return False
    if not {"s3:*", "*"} & set(_as_list(s.get("Action"))):
        return False
    cond = s.get("Condition") or {}
    for op in ("Bool", "BoolIfExists"):
        for key, val in (cond.get(op) or {}).items():
            if key.lower() == "aws:securetransport" and [str(v).lower() for v in _as_list(val)] == ["false"]:
                return True
    return False


def check_3_1_1(ctx: Ctx) -> CheckResult:
    obs = Observation("s3", "GetBucketPolicy", "Policy", False, False)
    buckets = _buckets(ctx)
    if not buckets:
        return CheckResult("na", "no buckets", [obs])
    failing = []
    for b in buckets:
        try:
            resp = ctx("s3").get_bucket_policy(Bucket=b)
        except ClientError as exc:
            if _code(exc) != "NoSuchBucketPolicy":
                raise
            obs.responded = True
            failing.append(b)
            continue
        obs.responded = True
        if "Policy" not in resp:
            return CheckResult("error", f"GetBucketPolicy answered without Policy for {b}", [obs])
        obs.value_present = True
        raw = resp["Policy"]
        if not any(_denies_insecure_transport(s) for s in _statements(_doc(raw))):
            failing.append(b)
    # Answers without the attribute returned `error` above, so no value here means every
    # bucket answered NoSuchBucketPolicy: nothing to read, not missing support.
    obs.exercised = obs.value_present
    if failing:
        return CheckResult("fail", f"no TLS-only deny on {', '.join(failing)}", [obs], failing)
    return CheckResult("pass", f"{len(buckets)} bucket(s) deny insecure transport", [obs], buckets)


_PAB = "PublicAccessBlockConfiguration"
_PAB_KEYS = ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")


def _all_true(cfg: dict) -> bool:
    return all(cfg.get(k) is True for k in _PAB_KEYS)


def check_3_1_4(ctx: Ctx) -> CheckResult:
    o_b = Observation("s3", "GetPublicAccessBlock", "PublicAccessBlockConfiguration", False, False)
    o_a = Observation("s3control", "GetPublicAccessBlock", "PublicAccessBlockConfiguration", False, False)
    buckets = _buckets(ctx)
    if not buckets:
        return CheckResult("na", "no buckets", [o_b, o_a])
    account_id = ctx("sts").get_caller_identity()["Account"]
    try:
        resp = ctx("s3control").get_public_access_block(AccountId=account_id)
        o_a.responded = True
        if _PAB not in resp:
            return CheckResult("error", f"s3control GetPublicAccessBlock answered without {_PAB}", [o_b, o_a])
        o_a.value_present, acct = True, resp[_PAB]
    except ClientError as exc:
        if _code(exc) != "NoSuchPublicAccessBlockConfiguration":
            raise
        o_a.responded, acct = True, {}
    o_a.exercised = o_a.value_present  # NoSuch...Configuration: nothing to read
    if _all_true(acct):
        return CheckResult("pass", "account-level public access block on", [o_b, o_a], ["account"])
    failing = []
    for b in buckets:
        try:
            resp = ctx("s3").get_public_access_block(Bucket=b)
            o_b.responded = True
            if _PAB not in resp:
                return CheckResult("error", f"s3 GetPublicAccessBlock answered without {_PAB} for {b}", [o_b, o_a])
            o_b.value_present, cfg = True, resp[_PAB]
        except ClientError as exc:
            if _code(exc) != "NoSuchPublicAccessBlockConfiguration":
                raise
            o_b.responded, cfg = True, {}
        if not _all_true(cfg):
            failing.append(b)
    o_b.exercised = o_b.value_present
    if failing:
        return CheckResult("fail", f"public access not fully blocked on {', '.join(failing)}", [o_b, o_a], failing)
    return CheckResult("pass", f"{len(buckets)} bucket(s) fully blocked", [o_b, o_a], buckets)


# --------------------------------------------------------------------- RDS, EFS

def _db_instances(ctx: Ctx) -> list[dict]:
    return _paginate(ctx("rds"), "describe_db_instances", "DBInstances")


def _bool_attr(items: list[dict], attr: str, want: bool, ident: str, obs: Observation) -> tuple[list, list]:
    if not items:
        obs.exercised = False  # nothing of that kind to read: says nothing about support
    obs.value_present = obs.value_present or any(attr in i for i in items)
    bad = [i[ident] for i in items if i.get(attr) is not want]
    return bad, [i[ident] for i in items]


def check_3_2_1(ctx: Ctx) -> CheckResult:
    o_i = Observation("rds", "DescribeDBInstances", "DBInstances[].StorageEncrypted", False, False)
    o_c = Observation("rds", "DescribeDBClusters", "DBClusters[].StorageEncrypted", False, False)
    # Cluster members inherit storage from the cluster, so they are judged via the cluster
    # (catalog condition: aws_db_instance and aws_rds_cluster).
    instances = [i for i in _db_instances(ctx) if not i.get("DBClusterIdentifier")]
    o_i.responded = True
    clusters = _paginate(ctx("rds"), "describe_db_clusters", "DBClusters")
    o_c.responded = True
    if not instances and not clusters:
        return CheckResult("na", "no DB instances or clusters", [o_i, o_c])
    bad_i, all_i = _bool_attr(instances, "StorageEncrypted", True, "DBInstanceIdentifier", o_i)
    bad_c, all_c = _bool_attr(clusters, "StorageEncrypted", True, "DBClusterIdentifier", o_c)
    if bad_i or bad_c:
        return CheckResult("fail", f"unencrypted: {', '.join(bad_i + bad_c)}", [o_i, o_c], bad_i + bad_c)
    return CheckResult("pass", f"{len(all_i) + len(all_c)} encrypted", [o_i, o_c], all_i + all_c)


def _instance_flag(ctx: Ctx, attr: str, want: bool, label: str) -> CheckResult:
    obs = Observation("rds", "DescribeDBInstances", f"DBInstances[].{attr}", False, False)
    instances = _db_instances(ctx)
    obs.responded = True
    if not instances:
        return CheckResult("na", "no DB instances", [obs])
    bad, everyone = _bool_attr(instances, attr, want, "DBInstanceIdentifier", obs)
    if bad:
        return CheckResult("fail", f"{label}: {', '.join(bad)}", [obs], bad)
    return CheckResult("pass", f"{len(everyone)} instance(s) ok", [obs], everyone)


def check_3_2_2(ctx: Ctx) -> CheckResult:
    return _instance_flag(ctx, "AutoMinorVersionUpgrade", True, "auto minor upgrade off")


def check_3_2_3(ctx: Ctx) -> CheckResult:
    return _instance_flag(ctx, "PubliclyAccessible", False, "publicly accessible")


def check_3_3_1(ctx: Ctx) -> CheckResult:
    obs = Observation("efs", "DescribeFileSystems", "FileSystems[].Encrypted", False, False)
    fss = _paginate(ctx("efs"), "describe_file_systems", "FileSystems")
    obs.responded = True
    if not fss:
        return CheckResult("na", "no file systems", [obs])
    bad, everyone = _bool_attr(fss, "Encrypted", True, "FileSystemId", obs)
    if bad:
        return CheckResult("fail", f"unencrypted: {', '.join(bad)}", [obs], bad)
    return CheckResult("pass", f"{len(everyone)} encrypted", [obs], everyone)


CHECKS: dict[str, Callable[[Ctx], CheckResult]] = {
    "2.8": check_2_8, "2.9": check_2_9, "2.13": check_2_13, "2.14": check_2_14,
    "2.16": check_2_16, "3.1.1": check_3_1_1, "3.1.4": check_3_1_4, "3.2.1": check_3_2_1,
    "3.2.2": check_3_2_2, "3.2.3": check_3_2_3, "3.3.1": check_3_3_1,
}


def run_check(cis_id: str, ctx: Ctx) -> CheckResult:
    try:
        result = CHECKS[cis_id](ctx)
        if result.verdict == "na":
            for o in result.observations:
                o.exercised = False
        return result
    except (ClientError, BotoCoreError, ResponseParserError, KeyError, ValueError, TypeError) as exc:
        detail = _code(exc) if isinstance(exc, ClientError) else exc.__class__.__name__
        return CheckResult("error", f"{exc.__class__.__name__}: {detail}"[:300])
