"""Read-only AWS access for `abt scan account`.

Every boto3 client abt creates for an account scan carries a `before-call` hook that
checks the (service, operation) pair against ALLOWED before anything is signed or sent.
A pair that is not on the list raises ReadOnlyViolation, so no write call can leave
abt, whatever a check does. Every entry is a List/Get/Describe/Head call, plus
iam:GenerateCredentialReport (it only asks IAM to build the credential report, which
GetCredentialReport then reads; it changes no account setting).

`iam_policy()` derives the least-privilege IAM policy from the same list, so the policy
document in docs/iam-policy.json and the code cannot drift apart (tests compare them).

Two kinds of session:
- `aws`: the user's own credentials (profile, environment or SSO, as boto3 finds them).
  Requests go to the AWS endpoints boto3 picks for the region.
- `emulator`: a local emulator for testing (`--endpoint-url http://127.0.0.1:<port>`).
  The endpoint must be loopback, credentials are fake, the user's profiles and
  environment credentials are never read, and a before-send hook refuses any URL whose
  host is not loopback.
"""

from __future__ import annotations

from . import guard

# (botocore service name, operation name) -> IAM action. None: no permission needed.
ALLOWED: dict[tuple[str, str], str | None] = {
    ("sts", "GetCallerIdentity"): None,
    # IAM (global)
    ("iam", "GetAccountPasswordPolicy"): "iam:GetAccountPasswordPolicy",
    ("iam", "GetAccountSummary"): "iam:GetAccountSummary",
    ("iam", "GenerateCredentialReport"): "iam:GenerateCredentialReport",
    ("iam", "GetCredentialReport"): "iam:GetCredentialReport",
    ("iam", "ListUsers"): "iam:ListUsers",
    ("iam", "ListGroups"): "iam:ListGroups",
    ("iam", "ListRoles"): "iam:ListRoles",
    ("iam", "ListUserPolicies"): "iam:ListUserPolicies",
    ("iam", "ListGroupPolicies"): "iam:ListGroupPolicies",
    ("iam", "ListRolePolicies"): "iam:ListRolePolicies",
    ("iam", "GetUserPolicy"): "iam:GetUserPolicy",
    ("iam", "GetGroupPolicy"): "iam:GetGroupPolicy",
    ("iam", "GetRolePolicy"): "iam:GetRolePolicy",
    ("iam", "ListAttachedUserPolicies"): "iam:ListAttachedUserPolicies",
    ("iam", "ListAttachedGroupPolicies"): "iam:ListAttachedGroupPolicies",
    ("iam", "ListAttachedRolePolicies"): "iam:ListAttachedRolePolicies",
    ("iam", "ListPolicies"): "iam:ListPolicies",
    ("iam", "GetPolicy"): "iam:GetPolicy",
    ("iam", "GetPolicyVersion"): "iam:GetPolicyVersion",
    ("iam", "ListEntitiesForPolicy"): "iam:ListEntitiesForPolicy",
    ("iam", "ListServerCertificates"): "iam:ListServerCertificates",
    # S3 (bucket calls are routed to the bucket's region by botocore, which may HeadBucket)
    ("s3", "ListBuckets"): "s3:ListAllMyBuckets",
    ("s3", "HeadBucket"): "s3:ListBucket",
    ("s3", "GetBucketPolicy"): "s3:GetBucketPolicy",
    ("s3", "GetPublicAccessBlock"): "s3:GetBucketPublicAccessBlock",
    ("s3", "GetBucketLogging"): "s3:GetBucketLogging",
    ("s3control", "GetPublicAccessBlock"): "s3:GetAccountPublicAccessBlock",
    # EC2 and VPC (regional)
    ("ec2", "DescribeRegions"): "ec2:DescribeRegions",
    ("ec2", "DescribeInstances"): "ec2:DescribeInstances",
    ("ec2", "DescribeSecurityGroups"): "ec2:DescribeSecurityGroups",
    ("ec2", "DescribeNetworkAcls"): "ec2:DescribeNetworkAcls",
    ("ec2", "DescribeVpcs"): "ec2:DescribeVpcs",
    ("ec2", "DescribeFlowLogs"): "ec2:DescribeFlowLogs",
    ("ec2", "GetEbsEncryptionByDefault"): "ec2:GetEbsEncryptionByDefault",
    # RDS, EFS (regional)
    ("rds", "DescribeDBInstances"): "rds:DescribeDBInstances",
    ("rds", "DescribeDBClusters"): "rds:DescribeDBClusters",
    ("efs", "DescribeFileSystems"): "elasticfilesystem:DescribeFileSystems",
    # Logging and monitoring
    ("cloudtrail", "DescribeTrails"): "cloudtrail:DescribeTrails",
    ("cloudtrail", "GetTrailStatus"): "cloudtrail:GetTrailStatus",
    ("cloudtrail", "GetEventSelectors"): "cloudtrail:GetEventSelectors",
    ("config", "DescribeConfigurationRecorders"): "config:DescribeConfigurationRecorders",
    ("config", "DescribeConfigurationRecorderStatus"): "config:DescribeConfigurationRecorderStatus",
    ("kms", "ListKeys"): "kms:ListKeys",
    ("kms", "DescribeKey"): "kms:DescribeKey",
    ("kms", "GetKeyRotationStatus"): "kms:GetKeyRotationStatus",
    ("securityhub", "DescribeHub"): "securityhub:DescribeHub",
    ("accessanalyzer", "ListAnalyzers"): "access-analyzer:ListAnalyzers",
}

READ_PREFIXES = ("Get", "List", "Describe", "Head")
# Not read-only by name, read-only in effect: asks IAM to (re)build the credential report.
NAMED_EXCEPTIONS = {("iam", "GenerateCredentialReport")}


class ReadOnlyViolation(RuntimeError):
    """abt refused an AWS call that is not on the read-only allow list."""


def check_allowed(service: str, operation: str) -> None:
    if (service, operation) not in ALLOWED:
        raise ReadOnlyViolation(f"refused {service}:{operation}: not on abt's read-only allow list "
                                "(src/abt/readonly.py)")


def _hook(service: str):
    def before_call(model, **_kwargs) -> None:
        check_allowed(service, model.name)

    return before_call


def iam_policy() -> dict:
    actions = sorted({a for a in ALLOWED.values() if a})
    return {"Version": "2012-10-17", "Statement": [{
        "Sid": "AbtScanAccountReadOnly", "Effect": "Allow", "Action": actions, "Resource": "*"}]}


class ReadOnlySession:
    """Creates allow-listed clients for one account. `kind` is "aws" or "emulator"."""

    def __init__(self, *, profile: str | None = None, endpoint_url: str | None = None,
                 default_region: str | None = None):
        import boto3
        from botocore.config import Config

        self.endpoint_url = guard.check_loopback(endpoint_url) if endpoint_url else None
        self.gate = None
        self.kind = "emulator" if self.endpoint_url else "aws"
        retries = {"max_attempts": 5, "mode": "adaptive"}
        if self.endpoint_url:
            if profile:
                raise guard.GuardError("--profile and --endpoint-url do not mix: an emulator scan uses fake credentials")
            self._session = boto3.session.Session(
                aws_access_key_id=guard.EMULATOR_ACCESS_KEY, aws_secret_access_key=guard.EMULATOR_SECRET_KEY,
                aws_session_token=None, region_name=default_region or "us-east-1",
                botocore_session=guard._bare_botocore_session())
            # S3 Control puts the account id in front of the host (123456789012.127.0.0.1).
            # As in the v0.2 runtime, such requests go through abt's egress gate, which
            # forwards only to this emulator and refuses everything else.
            from .egress import EgressGate

            self.gate = EgressGate(self.endpoint_url).start()
            self._config = Config(retries=retries, connect_timeout=5, read_timeout=120,
                                  proxies={"http": self.gate.url, "https": self.gate.url},
                                  s3={"addressing_style": "path"})
        else:
            self._session = boto3.session.Session(profile_name=profile, region_name=default_region)
            self._config = Config(retries=retries, connect_timeout=10, read_timeout=120,
                                  user_agent_extra=f"abt-scan/{_version()}")
        self.default_region = self._session.region_name

    def client(self, service: str, region: str | None = None):
        kwargs = {"region_name": region or self.default_region or "us-east-1", "config": self._config}
        if self.endpoint_url:
            kwargs["endpoint_url"] = self.endpoint_url
        c = self._session.client(service, **kwargs)
        # Each client has its own event emitter: "before-call" covers every operation of it.
        c.meta.events.register_first("before-call", _hook(service))
        if self.endpoint_url:
            c.meta.events.register_last("before-send", guard.refusal_hook(via_gate=True))
        return c

    def close(self) -> None:
        gate = getattr(self, "gate", None)
        if gate is not None:
            gate.stop()
            self.gate = None

    def identity(self) -> dict:
        ident = self.client("sts").get_caller_identity()
        return {"account": ident["Account"], "arn": ident["Arn"]}


def _version() -> str:
    from . import __version__

    return __version__

