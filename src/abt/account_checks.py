"""Account checks for `abt scan account` beyond the v0.2 runtime set.

Each check reads one account (and one region, for regional checks) through a Ctx whose
clients are read-only (abt.readonly). Verdicts are the runtime ones: pass, fail, na
(nothing to judge) and error (an API call failed, for example AccessDenied). The judged
condition of every check is in its catalog entry (`specs/cis/v7.0.0/<id>.yaml`, field
`condition`); these functions implement exactly that.

The v0.2 runtime checks (abt.runtime_checks) are reused unchanged for their items.
"""

from __future__ import annotations

import csv
import io
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from botocore.exceptions import ClientError

from .runtime_checks import CHECKS as RUNTIME_CHECKS
from .runtime_checks import CheckResult, Ctx, Observation, _code, _paginate

ADMIN_PORTS = (22, 3389)
WORLD_V4, WORLD_V6 = "0.0.0.0/0", "::/0"
SUPPORT_POLICY_ARN = "arn:aws:iam::aws:policy/AWSSupportAccess"


def _now(ctx: Ctx) -> datetime:
    return ctx.memo.get("now") or datetime.now(UTC)


def _obs(service: str, api: str, attribute: str) -> Observation:
    return Observation(service, api, attribute, False, False)


# --------------------------------------------------------------------- credential report

def credential_report(ctx: Ctx, *, wait_s: float = 60.0) -> list[dict]:
    """IAM credential report rows (cached per scan). The report is built on request and may
    be up to four hours old; AWS documents that it is regenerated at most every 4 hours."""
    if "credential_report" in ctx.memo:
        return ctx.memo["credential_report"]
    iam = ctx("iam")
    deadline = time.monotonic() + wait_s
    while True:
        state = iam.generate_credential_report().get("State")
        if state == "COMPLETE":
            break
        if time.monotonic() > deadline:
            raise TimeoutError(f"credential report still {state} after {wait_s:.0f}s")
        time.sleep(2)
    content = iam.get_credential_report()["Content"]
    text = content.decode("utf-8") if isinstance(content, bytes) else content
    rows = list(csv.DictReader(io.StringIO(text)))
    ctx.memo["credential_report"] = rows
    return rows


def _flag(row: dict, key: str) -> bool:
    return str(row.get(key, "")).strip().lower() == "true"


def _date(value: str | None) -> datetime | None:
    if not value or value.strip().lower() in ("n/a", "no_information", "not_supported", ""):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _root(rows: list[dict]) -> dict | None:
    return next((r for r in rows if r.get("user") == "<root_account>"), None)


def check_2_4(ctx: Ctx) -> CheckResult:
    """Root user has no active access key."""
    obs = _obs("iam", "GetCredentialReport", "access_key_1_active,access_key_2_active")
    rows = credential_report(ctx)
    obs.responded = True
    root = _root(rows)
    if root is None:
        # AWS always lists the root user; some emulators do not. Fall back to the summary.
        o_s = _obs("iam", "GetAccountSummary", "SummaryMap.AccountAccessKeysPresent")
        summary = ctx("iam").get_account_summary()["SummaryMap"]
        o_s.responded = True
        o_s.value_present = "AccountAccessKeysPresent" in summary
        if not o_s.value_present:
            return CheckResult("error", "no <root_account> row in the credential report and no "
                               "AccountAccessKeysPresent in GetAccountSummary", [obs, o_s])
        if summary["AccountAccessKeysPresent"]:
            return CheckResult("fail", "root user has an access key (GetAccountSummary)", [obs, o_s], ["root"])
        return CheckResult("pass", "root user has no access key (GetAccountSummary; the credential report "
                           "had no root row)", [obs, o_s], ["root"])
    obs.value_present = "access_key_1_active" in root
    active = [k for k in ("access_key_1_active", "access_key_2_active") if _flag(root, k)]
    if active:
        return CheckResult("fail", f"root user has {len(active)} active access key(s)", [obs], ["root"])
    return CheckResult("pass", "root user has no active access key", [obs], ["root"])


def check_2_5(ctx: Ctx) -> CheckResult:
    """Root user has MFA (any kind)."""
    obs = _obs("iam", "GetAccountSummary", "SummaryMap.AccountMFAEnabled")
    summary = ctx("iam").get_account_summary()["SummaryMap"]
    obs.responded = True
    obs.value_present = "AccountMFAEnabled" in summary
    if not obs.value_present:
        return CheckResult("error", "GetAccountSummary answered without AccountMFAEnabled", [obs])
    if summary["AccountMFAEnabled"] == 1:
        return CheckResult("pass", "root user MFA is on", [obs], ["root"])
    return CheckResult("fail", "root user has no MFA device", [obs], ["root"])


def _users(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r.get("user") != "<root_account>"]


def check_2_10(ctx: Ctx) -> CheckResult:
    """Every IAM user with a console password has MFA."""
    obs = _obs("iam", "GetCredentialReport", "password_enabled,mfa_active")
    users = _users(credential_report(ctx))
    obs.responded = True
    console = [u for u in users if _flag(u, "password_enabled")]
    if not console:
        return CheckResult("na", "no IAM user has a console password", [obs])
    obs.value_present = all("mfa_active" in u for u in console)
    bad = sorted(u["user"] for u in console if not _flag(u, "mfa_active"))
    if bad:
        return CheckResult("fail", f"console users without MFA: {', '.join(bad)}", [obs], bad)
    return CheckResult("pass", f"{len(console)} console user(s), all with MFA", [obs],
                       sorted(u["user"] for u in console))


def _stale(ctx: Ctx, last_used: datetime | None, created: datetime | None, days: int) -> bool:
    """Unused for `days`: last use older than that, or never used and created before that."""
    limit = _now(ctx) - timedelta(days=days)
    ref = last_used or created
    return ref is not None and ref < limit


def check_2_11(ctx: Ctx) -> CheckResult:
    """No console password or active access key unused for 45 days or more."""
    obs = _obs("iam", "GetCredentialReport", "password_last_used,access_key_N_last_used_date")
    users = _users(credential_report(ctx))
    obs.responded = True
    judged, bad = [], []
    for u in users:
        created = _date(u.get("user_creation_time"))
        if _flag(u, "password_enabled"):
            judged.append(u["user"])
            if _stale(ctx, _date(u.get("password_last_used")), _date(u.get("password_last_changed")) or created, 45):
                bad.append(f"{u['user']} (password)")
        for n in ("1", "2"):
            if _flag(u, f"access_key_{n}_active"):
                judged.append(u["user"])
                if _stale(ctx, _date(u.get(f"access_key_{n}_last_used_date")),
                          _date(u.get(f"access_key_{n}_last_rotated")) or created, 45):
                    bad.append(f"{u['user']} (access key {n})")
    if not judged:
        return CheckResult("na", "no IAM user has a password or an active access key", [obs])
    obs.value_present = True
    if bad:
        return CheckResult("fail", f"unused for 45+ days: {', '.join(sorted(bad))}", [obs], sorted(bad))
    return CheckResult("pass", f"{len(set(judged))} user(s), every credential used in the last 45 days", [obs],
                       sorted(set(judged)))


def check_2_12(ctx: Ctx) -> CheckResult:
    """Every active access key was created or rotated in the last 90 days."""
    obs = _obs("iam", "GetCredentialReport", "access_key_N_last_rotated")
    users = _users(credential_report(ctx))
    obs.responded = True
    keys, bad = [], []
    limit = _now(ctx) - timedelta(days=90)
    for u in users:
        for n in ("1", "2"):
            if _flag(u, f"access_key_{n}_active"):
                keys.append(f"{u['user']} (access key {n})")
                rotated = _date(u.get(f"access_key_{n}_last_rotated"))
                if rotated is not None and rotated < limit:
                    bad.append(f"{u['user']} (access key {n})")
    if not keys:
        return CheckResult("na", "no active access keys", [obs])
    obs.value_present = True
    if bad:
        return CheckResult("fail", f"older than 90 days: {', '.join(sorted(bad))}", [obs], sorted(bad))
    return CheckResult("pass", f"{len(keys)} active key(s), all younger than 90 days", [obs], sorted(keys))


# --------------------------------------------------------------------- IAM, other

def check_2_15(ctx: Ctx) -> CheckResult:
    """A role (or user/group) has the AWSSupportAccess managed policy."""
    obs = _obs("iam", "ListEntitiesForPolicy", "PolicyRoles")
    iam = ctx("iam")
    roles, users, groups = [], [], []
    for page in iam.get_paginator("list_entities_for_policy").paginate(PolicyArn=SUPPORT_POLICY_ARN):
        obs.responded = True
        obs.value_present = obs.value_present or "PolicyRoles" in page
        roles += [r["RoleName"] for r in page.get("PolicyRoles", [])]
        users += [u["UserName"] for u in page.get("PolicyUsers", [])]
        groups += [g["GroupName"] for g in page.get("PolicyGroups", [])]
    if roles:
        return CheckResult("pass", f"AWSSupportAccess on role(s) {', '.join(sorted(roles))}", [obs], sorted(roles))
    who = users + groups
    extra = f" (attached to {', '.join(sorted(who))}, but no role)" if who else ""
    return CheckResult("fail", f"no role has AWSSupportAccess{extra}", [obs], ["account"])


def check_2_17(ctx: Ctx) -> CheckResult:
    """No expired server certificate is stored in IAM."""
    obs = _obs("iam", "ListServerCertificates", "ServerCertificateMetadataList[].Expiration")
    certs = _paginate(ctx("iam"), "list_server_certificates", "ServerCertificateMetadataList")
    obs.responded = True
    if not certs:
        return CheckResult("na", "no server certificates in IAM", [obs])
    obs.value_present = all("Expiration" in c for c in certs)
    now = _now(ctx)
    bad = sorted(c["ServerCertificateName"] for c in certs if c.get("Expiration") and c["Expiration"] < now)
    if bad:
        return CheckResult("fail", f"expired: {', '.join(bad)}", [obs], bad)
    return CheckResult("pass", f"{len(certs)} certificate(s), none expired", [obs],
                       sorted(c["ServerCertificateName"] for c in certs))


def check_2_18(ctx: Ctx) -> CheckResult:
    """IAM Access Analyzer has an active analyzer in this region."""
    obs = _obs("accessanalyzer", "ListAnalyzers", "analyzers[].status")
    analyzers = _paginate(ctx("accessanalyzer"), "list_analyzers", "analyzers")
    obs.responded = True
    obs.value_present = all("status" in a for a in analyzers)
    active = sorted(a["name"] for a in analyzers if a.get("status") == "ACTIVE")
    if active:
        return CheckResult("pass", f"active analyzer(s): {', '.join(active)}", [obs], active)
    return CheckResult("fail", f"no active analyzer in {ctx.region}", [obs], [ctx.region])


# --------------------------------------------------------------------- CloudTrail

def _scanned_regions(ctx: Ctx) -> list[str]:
    return list(ctx.memo.get("regions") or [ctx.region])


def _trails(ctx: Ctx) -> list[dict]:
    """Every trail visible from the scanned regions, once each (by ARN).

    DescribeTrails in one region returns that region's trails and the multi-region trails
    of other home regions (shadow trails), but not single-region trails of other regions.
    The CloudTrail items are account-wide, so they ask every scanned region and merge.
    Single-region trails in regions that were not scanned stay invisible; reasons name the
    regions that were asked."""
    if "trails" not in ctx.memo:
        factory = ctx.memo.get("region_ctx")
        seen: dict[str, dict] = {}
        for region in _scanned_regions(ctx):
            c = factory(region) if factory else ctx
            for t in c("cloudtrail").describe_trails(includeShadowTrails=True).get("trailList", []):
                seen.setdefault(t["TrailARN"], t)
        ctx.memo["trails"] = [seen[k] for k in sorted(seen)]
    return ctx.memo["trails"]


def _no_trail(ctx: Ctx) -> str:
    return f"no CloudTrail trail visible from {', '.join(_scanned_regions(ctx))}"


def _home_ctx(ctx: Ctx, trail: dict) -> Ctx:
    """Trail status and selectors are read in the trail's home region."""
    home = trail.get("HomeRegion") or ctx.region
    factories = ctx.memo.get("region_ctx")
    if home == ctx.region or factories is None:
        return ctx
    return factories(home)


def _logs_management_events(c: Ctx, trail: dict) -> bool:
    sel = c("cloudtrail").get_event_selectors(TrailName=trail["TrailARN"])
    if not sel.get("EventSelectors") and not sel.get("AdvancedEventSelectors"):
        # No selectors at all: the documented default of a trail, all management events.
        return True
    for es in sel.get("EventSelectors") or []:
        if es.get("IncludeManagementEvents", True) and es.get("ReadWriteType", "All") == "All":
            return True
    for adv in sel.get("AdvancedEventSelectors") or []:
        fields = {f["Field"]: f for f in adv.get("FieldSelectors", [])}
        cat = fields.get("eventCategory", {})
        if "Management" in cat.get("Equals", []) and "readOnly" not in fields:
            return True
    return False


def check_4_1(ctx: Ctx) -> CheckResult:
    """At least one multi-region trail that is logging and records all management events."""
    o_t = _obs("cloudtrail", "DescribeTrails", "trailList[].IsMultiRegionTrail")
    o_s = _obs("cloudtrail", "GetTrailStatus", "IsLogging")
    trails = _trails(ctx)
    o_t.responded = True
    if not trails:
        return CheckResult("fail", _no_trail(ctx), [o_t, o_s], ["account"])
    o_t.value_present = all("IsMultiRegionTrail" in t for t in trails)
    good, notes = [], []
    for t in trails:
        if not t.get("IsMultiRegionTrail"):
            notes.append(f"{t['Name']}: single region")
            continue
        hc = _home_ctx(ctx, t)
        status = hc("cloudtrail").get_trail_status(Name=t["TrailARN"])
        o_s.responded = True
        o_s.value_present = o_s.value_present or "IsLogging" in status
        if not status.get("IsLogging"):
            notes.append(f"{t['Name']}: not logging")
            continue
        if not _logs_management_events(hc, t):
            notes.append(f"{t['Name']}: management events not fully recorded")
            continue
        good.append(t["Name"])
    if good:
        return CheckResult("pass", f"multi-region trail(s) logging: {', '.join(sorted(set(good)))}", [o_t, o_s],
                           sorted(set(good)))
    return CheckResult("fail", "; ".join(sorted(set(notes))), [o_t, o_s], sorted({t["Name"] for t in trails}))


def _per_trail(ctx: Ctx, attr: str, ok: Callable[[dict], bool], label: str) -> CheckResult:
    obs = _obs("cloudtrail", "DescribeTrails", f"trailList[].{attr}")
    trails = {t["TrailARN"]: t for t in _trails(ctx)}.values()
    obs.responded = True
    if not trails:
        return CheckResult("na", _no_trail(ctx), [obs])
    obs.value_present = any(attr in t for t in trails)
    bad = sorted(t["Name"] for t in trails if not ok(t))
    names = sorted(t["Name"] for t in trails)
    if bad:
        return CheckResult("fail", f"{label}: {', '.join(bad)}", [obs], bad)
    return CheckResult("pass", f"{len(names)} trail(s) ok", [obs], names)


def check_4_2(ctx: Ctx) -> CheckResult:
    """Every trail validates log files (digest files)."""
    return _per_trail(ctx, "LogFileValidationEnabled", lambda t: t.get("LogFileValidationEnabled") is True,
                      "log file validation off")


def check_4_5(ctx: Ctx) -> CheckResult:
    """Every trail encrypts its logs with a KMS key."""
    return _per_trail(ctx, "KmsKeyId", lambda t: bool(t.get("KmsKeyId")), "no KMS key")


def check_4_4(ctx: Ctx) -> CheckResult:
    """The S3 bucket of every trail has server access logging on."""
    o_t = _obs("cloudtrail", "DescribeTrails", "trailList[].S3BucketName")
    o_l = _obs("s3", "GetBucketLogging", "LoggingEnabled")
    trails = {t["TrailARN"]: t for t in _trails(ctx)}.values()
    o_t.responded = True
    buckets = sorted({t["S3BucketName"] for t in trails if t.get("S3BucketName")})
    if not buckets:
        return CheckResult("na", f"no trail visible from {', '.join(_scanned_regions(ctx))} delivers to S3",
                           [o_t, o_l])
    o_t.value_present = True
    bad, errors = [], []
    for b in buckets:
        try:
            resp = ctx("s3").get_bucket_logging(Bucket=b)
        except ClientError as exc:
            errors.append(f"{b}: {_code(exc)}")
            continue
        o_l.responded = True
        o_l.value_present = o_l.value_present or "LoggingEnabled" in resp
        if not resp.get("LoggingEnabled"):
            bad.append(b)
    if bad:
        return CheckResult("fail", f"no access logging on trail bucket(s) {', '.join(bad)}", [o_t, o_l], bad)
    if errors:
        return CheckResult("error", f"could not read: {'; '.join(errors)} (bucket in another account?)",
                           [o_t, o_l], buckets)
    return CheckResult("pass", f"access logging on {', '.join(buckets)}", [o_t, o_l], buckets)


# --------------------------------------------------------------------- Config, KMS, Security Hub

def check_4_3(ctx: Ctx) -> CheckResult:
    """AWS Config records all supported resource types and is recording, in this region."""
    o_r = _obs("config", "DescribeConfigurationRecorders", "ConfigurationRecorders[].recordingGroup")
    o_s = _obs("config", "DescribeConfigurationRecorderStatus", "ConfigurationRecordersStatus[].recording")
    cfg = ctx("config")
    recorders = cfg.describe_configuration_recorders().get("ConfigurationRecorders", [])
    o_r.responded = True
    if not recorders:
        return CheckResult("fail", f"no configuration recorder in {ctx.region}", [o_r, o_s], [ctx.region])
    statuses = {s["name"]: s for s in cfg.describe_configuration_recorder_status().get("ConfigurationRecordersStatus", [])}
    o_s.responded = True
    o_r.value_present = all("recordingGroup" in r for r in recorders)
    o_s.value_present = any("recording" in s for s in statuses.values())
    notes, good = [], []
    for r in recorders:
        group = r.get("recordingGroup") or {}
        strategy = (group.get("recordingStrategy") or {}).get("useOnly", "ALL_SUPPORTED_RESOURCE_TYPES")
        if not group.get("allSupported", False) and strategy != "ALL_SUPPORTED_RESOURCE_TYPES":
            notes.append(f"{r['name']}: records only selected types")
        elif not statuses.get(r["name"], {}).get("recording"):
            notes.append(f"{r['name']}: not recording")
        else:
            good.append(r["name"])
    if good:
        return CheckResult("pass", f"recording all types: {', '.join(good)}", [o_r, o_s], [ctx.region])
    return CheckResult("fail", "; ".join(notes), [o_r, o_s], [ctx.region])


def check_4_6(ctx: Ctx) -> CheckResult:
    """Every enabled, symmetric, customer managed KMS key with AWS key material rotates.

    A key policy can refuse the scanning principal even when its IAM policy allows the
    call. Such keys are named as not read; the other keys are still judged (fail wins,
    otherwise the item is an error rather than a pass)."""
    o_d = _obs("kms", "DescribeKey", "KeyMetadata.KeyManager")
    o_r = _obs("kms", "GetKeyRotationStatus", "KeyRotationEnabled")
    kms = ctx("kms")
    keys = _paginate(kms, "list_keys", "Keys")
    o_d.responded = True
    judged, bad, unread = [], [], []
    for k in keys:
        try:
            meta = kms.describe_key(KeyId=k["KeyId"])["KeyMetadata"]
        except ClientError as exc:
            unread.append(f"{k['KeyId']} (DescribeKey: {_code(exc)})")
            continue
        o_d.value_present = o_d.value_present or "KeyManager" in meta
        if (meta.get("KeyManager") != "CUSTOMER" or meta.get("KeyState") != "Enabled"
                or meta.get("KeySpec", meta.get("CustomerMasterKeySpec")) != "SYMMETRIC_DEFAULT"
                or meta.get("Origin", "AWS_KMS") != "AWS_KMS"):
            continue
        try:
            status = kms.get_key_rotation_status(KeyId=k["KeyId"])
        except ClientError as exc:
            unread.append(f"{k['KeyId']} (GetKeyRotationStatus: {_code(exc)})")
            continue
        judged.append(k["KeyId"])
        o_r.responded = True
        o_r.value_present = o_r.value_present or "KeyRotationEnabled" in status
        if not status.get("KeyRotationEnabled"):
            bad.append(k["KeyId"])
    note = f"; not read: {', '.join(sorted(unread))}" if unread else ""
    if bad:
        return CheckResult("fail", f"rotation off: {', '.join(sorted(bad))}{note}", [o_d, o_r], sorted(bad))
    if unread:
        return CheckResult("error", f"{len(judged)} key(s) rotate{note}", [o_d, o_r], sorted(judged))
    if not judged:
        return CheckResult("na", f"no enabled symmetric customer managed key in {ctx.region}", [o_d, o_r])
    return CheckResult("pass", f"{len(judged)} key(s) rotate", [o_d, o_r], sorted(judged))


def check_5_16(ctx: Ctx) -> CheckResult:
    """Security Hub is enabled in this region."""
    obs = _obs("securityhub", "DescribeHub", "HubArn")
    try:
        hub = ctx("securityhub").describe_hub()
    except ClientError as exc:
        if _code(exc) in ("InvalidAccessException", "ResourceNotFoundException"):
            obs.responded, obs.exercised = True, False
            return CheckResult("fail", f"Security Hub not enabled in {ctx.region}", [obs], [ctx.region])
        raise
    obs.responded, obs.value_present = True, "HubArn" in hub
    return CheckResult("pass", f"Security Hub enabled in {ctx.region}", [obs], [ctx.region])


# --------------------------------------------------------------------- EC2 / VPC

def check_6_1_1(ctx: Ctx) -> CheckResult:
    """EBS encryption by default is on in this region."""
    obs = _obs("ec2", "GetEbsEncryptionByDefault", "EbsEncryptionByDefault")
    resp = ctx("ec2").get_ebs_encryption_by_default()
    obs.responded = True
    obs.value_present = "EbsEncryptionByDefault" in resp
    if not obs.value_present:
        return CheckResult("error", "GetEbsEncryptionByDefault answered without EbsEncryptionByDefault", [obs])
    if resp["EbsEncryptionByDefault"]:
        return CheckResult("pass", f"on in {ctx.region}", [obs], [ctx.region])
    return CheckResult("fail", f"off in {ctx.region}", [obs], [ctx.region])


def _covers_admin_port(proto: str, lo, hi) -> bool:
    proto = str(proto).lower()
    if proto in ("-1", "all"):
        return True
    if proto not in ("tcp", "6"):
        return False
    if lo is None or hi is None:
        return True
    return any(int(lo) <= p <= int(hi) for p in ADMIN_PORTS)


def _covers_port(proto: str, lo, hi, port: int) -> bool:
    proto = str(proto).lower()
    if proto in ("-1", "all"):
        return True
    if proto not in ("tcp", "6"):
        return False
    return lo is None or hi is None or int(lo) <= port <= int(hi)


def _nacl_open(entries: list[dict]) -> bool:
    """AWS reads an ACL's inbound entries in RuleNumber order and the first match decides.
    For each admin port and each of 0.0.0.0/0 and ::/0, the first entry that names that
    exact CIDR and covers the port decides. A narrower deny (one /24) does not close the
    port to the rest of the internet, so only world entries are considered."""
    inbound = sorted((e for e in entries if not e.get("Egress")), key=lambda e: e.get("RuleNumber", 32767))
    for key, world in (("CidrBlock", WORLD_V4), ("Ipv6CidrBlock", WORLD_V6)):
        for port in ADMIN_PORTS:
            for e in inbound:
                pr = e.get("PortRange") or {}
                if e.get(key) == world and _covers_port(e.get("Protocol", ""), pr.get("From"), pr.get("To"), port):
                    if e.get("RuleAction") == "allow":
                        return True
                    break
    return False


def check_6_2(ctx: Ctx) -> CheckResult:
    """No network ACL lets 0.0.0.0/0 or ::/0 reach port 22 or 3389 (entries in rule order)."""
    obs = _obs("ec2", "DescribeNetworkAcls", "NetworkAcls[].Entries")
    acls = _paginate(ctx("ec2"), "describe_network_acls", "NetworkAcls")
    obs.responded = True
    if not acls:
        return CheckResult("na", f"no network ACLs in {ctx.region}", [obs])
    obs.value_present = all("Entries" in a for a in acls)
    bad = sorted(a["NetworkAclId"] for a in acls if _nacl_open(a.get("Entries", [])))
    ids = sorted(a["NetworkAclId"] for a in acls)
    if bad:
        return CheckResult("fail", f"admin ports open to the internet: {', '.join(bad)}", [obs], bad)
    return CheckResult("pass", f"{len(ids)} network ACL(s) ok", [obs], ids)


def _open_groups(groups: list[dict], ranges_key: str, cidr_key: str, world: str) -> list[str]:
    bad = []
    for g in groups:
        for perm in g.get("IpPermissions", []):
            if not any(r.get(cidr_key) == world for r in perm.get(ranges_key, [])):
                continue
            if _covers_admin_port(perm.get("IpProtocol", ""), perm.get("FromPort"), perm.get("ToPort")):
                bad.append(g["GroupId"])
                break
    return sorted(bad)


def _sg_check(ctx: Ctx, ranges_key: str, cidr_key: str, world: str) -> CheckResult:
    obs = _obs("ec2", "DescribeSecurityGroups", f"SecurityGroups[].IpPermissions[].{ranges_key}")
    groups = _paginate(ctx("ec2"), "describe_security_groups", "SecurityGroups")
    obs.responded = True
    if not groups:
        return CheckResult("na", f"no security groups in {ctx.region}", [obs])
    obs.value_present = all("IpPermissions" in g for g in groups)
    bad = _open_groups(groups, ranges_key, cidr_key, world)
    if bad:
        return CheckResult("fail", f"22/3389 open to {world}: {', '.join(bad)}", [obs], bad)
    return CheckResult("pass", f"{len(groups)} security group(s) ok", [obs], sorted(g["GroupId"] for g in groups))


def check_6_3(ctx: Ctx) -> CheckResult:
    """No security group allows inbound 22 or 3389 from 0.0.0.0/0."""
    return _sg_check(ctx, "IpRanges", "CidrIp", WORLD_V4)


def check_6_4(ctx: Ctx) -> CheckResult:
    """No security group allows inbound 22 or 3389 from ::/0."""
    return _sg_check(ctx, "Ipv6Ranges", "CidrIpv6", WORLD_V6)


def check_6_5(ctx: Ctx) -> CheckResult:
    """Every VPC's default security group has no inbound and no outbound rule."""
    obs = _obs("ec2", "DescribeSecurityGroups", "SecurityGroups[group-name=default].IpPermissions(Egress)")
    groups = _paginate(ctx("ec2"), "describe_security_groups", "SecurityGroups",
                       Filters=[{"Name": "group-name", "Values": ["default"]}])
    obs.responded = True
    if not groups:
        return CheckResult("na", f"no default security groups in {ctx.region}", [obs])
    obs.value_present = all("IpPermissions" in g and "IpPermissionsEgress" in g for g in groups)
    bad = sorted(g["GroupId"] for g in groups if g.get("IpPermissions") or g.get("IpPermissionsEgress"))
    if bad:
        return CheckResult("fail", f"default security group with rules: {', '.join(bad)}", [obs], bad)
    return CheckResult("pass", f"{len(groups)} default security group(s) without rules", [obs],
                       sorted(g["GroupId"] for g in groups))


def check_6_7(ctx: Ctx) -> CheckResult:
    """Every instance requires IMDSv2 tokens (or has the metadata endpoint off)."""
    obs = _obs("ec2", "DescribeInstances", "Reservations[].Instances[].MetadataOptions.HttpTokens")
    res = _paginate(ctx("ec2"), "describe_instances", "Reservations",
                    Filters=[{"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}])
    obs.responded = True
    instances = [i for r in res for i in r.get("Instances", [])]
    if not instances:
        return CheckResult("na", f"no instances in {ctx.region}", [obs])
    obs.value_present = all("MetadataOptions" in i for i in instances)

    def ok(i: dict) -> bool:
        mo = i.get("MetadataOptions") or {}
        return mo.get("HttpTokens") == "required" or mo.get("HttpEndpoint") == "disabled"

    bad = sorted(i["InstanceId"] for i in instances if not ok(i))
    if bad:
        return CheckResult("fail", f"IMDSv1 allowed on {', '.join(bad)}", [obs], bad)
    return CheckResult("pass", f"{len(instances)} instance(s) require IMDSv2", [obs],
                       sorted(i["InstanceId"] for i in instances))


def check_4_7(ctx: Ctx) -> CheckResult:
    """Every VPC has at least one flow log."""
    o_v = _obs("ec2", "DescribeVpcs", "Vpcs[].VpcId")
    o_f = _obs("ec2", "DescribeFlowLogs", "FlowLogs[].ResourceId")
    ec2 = ctx("ec2")
    vpcs = sorted(v["VpcId"] for v in _paginate(ec2, "describe_vpcs", "Vpcs"))
    o_v.responded = True
    if not vpcs:
        return CheckResult("na", f"no VPCs in {ctx.region}", [o_v, o_f])
    o_v.value_present = True
    logs = _paginate(ec2, "describe_flow_logs", "FlowLogs")
    o_f.responded = True
    o_f.value_present = all("ResourceId" in f for f in logs) if logs else False
    o_f.exercised = bool(logs)
    covered = {f.get("ResourceId") for f in logs}
    bad = [v for v in vpcs if v not in covered]
    if bad:
        return CheckResult("fail", f"no flow log: {', '.join(bad)}", [o_v, o_f], bad)
    return CheckResult("pass", f"{len(vpcs)} VPC(s) with flow logs", [o_v, o_f], vpcs)


# --------------------------------------------------------------------- S3 (account variant)

def check_3_1_1(ctx: Ctx) -> CheckResult:
    """Every bucket's policy denies requests without TLS. Same judgment as the v0.2 runtime
    check, but a bucket whose policy the scanning principal may not read is named as not
    read instead of turning the whole item into an error. The runtime check (research) is
    unchanged."""
    from .runtime_checks import _buckets, _denies_insecure_transport, _doc, _statements

    obs = Observation("s3", "GetBucketPolicy", "Policy", False, False)
    buckets = _buckets(ctx)
    if not buckets:
        return CheckResult("na", "no buckets", [obs])
    failing, ok, unread = [], [], []
    for b in buckets:
        try:
            resp = ctx("s3").get_bucket_policy(Bucket=b)
        except ClientError as exc:
            if _code(exc) == "NoSuchBucketPolicy":
                obs.responded = True
                failing.append(b)
            else:
                unread.append(f"{b} ({_code(exc)})")
            continue
        obs.responded = True
        if "Policy" not in resp:
            unread.append(f"{b} (answer without Policy)")
            continue
        obs.value_present = True
        if any(_denies_insecure_transport(st) for st in _statements(_doc(resp["Policy"]))):
            ok.append(b)
        else:
            failing.append(b)
    obs.exercised = obs.value_present
    note = f"; not read: {', '.join(unread)}" if unread else ""
    if failing:
        return CheckResult("fail", f"no TLS-only deny on {', '.join(failing)}{note}", [obs], failing)
    if unread:
        return CheckResult("error", f"{len(ok)} bucket(s) deny insecure transport{note}", [obs], ok)
    return CheckResult("pass", f"{len(buckets)} bucket(s) deny insecure transport", [obs], buckets)


# --------------------------------------------------------------------- registry

GLOBAL, REGIONAL = "global", "regional"


def _rt(q: str) -> Callable[[Ctx], CheckResult]:
    return RUNTIME_CHECKS[q]


# CIS id -> (check, scope). Global checks run once (in the first region); regional checks
# run in every scanned region. The CloudTrail items (4.1, 4.2, 4.4, 4.5) are global but read
# the trails of every scanned region (_trails).
ACCOUNT_CHECKS: dict[str, tuple[Callable[[Ctx], CheckResult], str]] = {
    "2.4": (check_2_4, GLOBAL), "2.5": (check_2_5, GLOBAL),
    "2.8": (_rt("2.8"), GLOBAL), "2.9": (_rt("2.9"), GLOBAL),
    "2.10": (check_2_10, GLOBAL), "2.11": (check_2_11, GLOBAL), "2.12": (check_2_12, GLOBAL),
    "2.13": (_rt("2.13"), GLOBAL), "2.14": (_rt("2.14"), GLOBAL), "2.15": (check_2_15, GLOBAL),
    "2.16": (_rt("2.16"), REGIONAL), "2.17": (check_2_17, GLOBAL), "2.18": (check_2_18, REGIONAL),
    "3.1.1": (check_3_1_1, GLOBAL), "3.1.4": (_rt("3.1.4"), GLOBAL),
    "3.2.1": (_rt("3.2.1"), REGIONAL), "3.2.2": (_rt("3.2.2"), REGIONAL), "3.2.3": (_rt("3.2.3"), REGIONAL),
    "3.3.1": (_rt("3.3.1"), REGIONAL),
    "4.1": (check_4_1, GLOBAL), "4.2": (check_4_2, GLOBAL), "4.3": (check_4_3, REGIONAL),
    "4.4": (check_4_4, GLOBAL), "4.5": (check_4_5, GLOBAL), "4.6": (check_4_6, REGIONAL),
    "4.7": (check_4_7, REGIONAL), "5.16": (check_5_16, REGIONAL),
    "6.1.1": (check_6_1_1, REGIONAL), "6.2": (check_6_2, REGIONAL), "6.3": (check_6_3, REGIONAL),
    "6.4": (check_6_4, REGIONAL), "6.5": (check_6_5, REGIONAL), "6.7": (check_6_7, REGIONAL),
}
