"""`abt scan iac` and `abt scan account`: check the user's own code or account.

Both modes produce one ScanReport: per CIS item a status (pass, fail, na, error), the
failing resources, the reason, and from the catalog the title, why it matters and how to
fix it. abt.scan_output renders it as Markdown, HTML, JSON and SARIF.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from . import __version__, CIS_VERSION
from .catalog import load_catalog

STATUSES = ("fail", "error", "pass", "na")
MAX_INPUT_BYTES_DEFAULT = 1024 * 1024 * 1024


class ScanInputError(RuntimeError):
    """The input cannot be scanned; the message says what to give instead."""


@dataclass
class Result:
    cis_id: str
    title: str
    level: str
    status: str
    reason: str
    resources: list[str] = field(default_factory=list)
    region: str | None = None
    why: str = ""
    fix: str = ""
    docs: list[str] = field(default_factory=list)
    locations: dict[str, str] = field(default_factory=dict)  # resource -> "path:line"


@dataclass
class ScanReport:
    mode: str  # iac | account
    target: dict
    results: list[Result]
    notes: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    tool: str = "abt"
    version: str = __version__
    cis_version: str = CIS_VERSION
    generated_at: str = field(default_factory=lambda: datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def summary(self) -> dict[str, int]:
        out = {s: 0 for s in STATUSES}
        for r in self.results:
            out[r.status] += 1
        return out

    def exit_code(self) -> int:
        """0: nothing failed and every check decided; 1: at least one fail;
        3: nothing failed but at least one check ended in error (not decided)."""
        s = self.summary()
        if s["fail"]:
            return 1
        if s["error"]:
            return 3
        return 0

    def to_dict(self) -> dict:
        d = asdict(self)
        d["summary"] = self.summary()
        d["exit_code"] = self.exit_code()
        return d


def _id_key(q: str) -> tuple[int, ...]:
    return tuple(int(p) for p in q.split("."))


def _meta(q: str) -> dict:
    cat = load_catalog()
    e = cat[q]
    return {"title": e.get("title") or e.get("summary_ko") or q, "level": e["profile"],
            "why": e.get("why", ""), "fix": e.get("fix", ""), "docs": list(e.get("docs", []))}


def scan_items(mode: str) -> list[str]:
    cat = load_catalog()
    return [q for q in cat.ids() if (cat[q].get("scan") or {}).get(mode)]


# ===================================================================== iac

def load_plan_file(path: Path, *, max_bytes: int = MAX_INPUT_BYTES_DEFAULT) -> tuple[dict, str]:
    """Plan JSON (`show -json <planfile>`) or state JSON (`show -json` with no plan).
    Returns the document as plan-shaped input and its kind ("plan" or "state")."""
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ScanInputError(f"{path}: {exc.strerror}") from None
    if size > max_bytes:
        raise ScanInputError(f"{path}: {size / 2**20:.0f} MiB is larger than --max-input-mb "
                             f"({max_bytes // 2**20} MiB); raise the limit if this is expected")
    with path.open("rb") as fh:
        head = fh.read(16)
    if head.startswith(b"PK"):
        raise ScanInputError(f"{path}: this is a binary plan file. Convert it first: "
                             f"terraform show -json {path.name} > plan.json")
    try:
        doc = json.loads(path.read_bytes())
    except json.JSONDecodeError as exc:
        raise ScanInputError(f"{path}: not JSON ({exc.msg} at line {exc.lineno}, column {exc.colno})") from None
    except UnicodeDecodeError:
        raise ScanInputError(f"{path}: not UTF-8 JSON") from None
    if not isinstance(doc, dict) or "format_version" not in doc:
        raise ScanInputError(f"{path}: not Terraform/OpenTofu JSON output (no format_version). "
                             "Make it with: terraform show -json <planfile> > plan.json")
    if "planned_values" in doc:
        return doc, "plan"
    if "values" in doc and isinstance(doc.get("values"), dict) and "root_module" in doc["values"]:
        # State JSON: the resources as they exist. No configuration, so no references.
        return {"format_version": doc["format_version"], "planned_values": doc["values"],
                "configuration": {"root_module": {}}, "resource_changes": []}, "state"
    if "values" in doc or "terraform_version" in doc:
        raise ScanInputError(f"{path}: Terraform JSON without resources (an empty state). Nothing to check.")
    raise ScanInputError(f"{path}: JSON without planned_values. Make it with: terraform show -json <planfile>")


def evaluate_plan(plan: dict, items: list[str], *, opa: Path | None = None) -> dict[str, dict]:
    """OPA over one plan document. Returns cis_id -> policy result."""
    import subprocess
    import tempfile

    from . import guard
    from .paths import POLICIES_DIR
    from .tools import find_tool

    opa = opa or find_tool("opa")
    if opa is None:
        raise ScanInputError("OPA is not installed for abt yet: run `abt tools fetch` once "
                             "(downloads the pinned OPA binary and checks its SHA-256)")
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(plan, fh)
        tmp = fh.name
    try:
        proc = subprocess.run([str(opa), "eval", "--format", "json", "--data", str(POLICIES_DIR / "lib"),
                               "--data", str(POLICIES_DIR / "cis_7_0"), "--input", tmp, "data.abt.cis_7_0"],
                              capture_output=True, text=True, timeout=3600, env=guard.isolated_env())
    finally:
        Path(tmp).unlink(missing_ok=True)
    if proc.returncode != 0:
        raise RuntimeError(f"opa eval failed: {' '.join((proc.stderr or proc.stdout).split())[:500]}")
    value = json.loads(proc.stdout)["result"][0]["expressions"][0]["value"]
    out = {}
    for pkg in value.values():
        if "result" in pkg and pkg.get("cis_id") in items:
            out[pkg["cis_id"]] = pkg
    return out


def _reason(q: str, pkg: dict) -> str:
    res = pkg["result"]
    verdict, targets = res["verdict"], res["targets"]
    if verdict == "na" and not targets:
        return "no resource in the plan that this item judges"
    if verdict == "na":
        return (f"{len(res['undetermined'])} of {len(targets)} resource(s) depend on values known only after "
                "apply; not decided")
    if verdict == "fail":
        return f"{len(res['failing'])} of {len(targets)} resource(s) fail"
    return f"{len(targets)} resource(s) pass"


def scan_plan(plan: dict, *, target: dict, items: list[str] | None = None, source_dir: Path | None = None,
              notes: list[str] | None = None) -> ScanReport:
    items = items or scan_items("iac")
    started = time.monotonic()
    pkgs = evaluate_plan(plan, items)
    eval_s = time.monotonic() - started
    from .sourcemap import locate

    results = []
    for q in sorted(items, key=_id_key):
        meta = _meta(q)
        pkg = pkgs.get(q)
        if pkg is None:
            results.append(Result(q, meta["title"], meta["level"], "error", "policy returned no result",
                                  why=meta["why"], fix=meta["fix"], docs=meta["docs"]))
            continue
        res = pkg["result"]
        shown = res["failing"] if res["verdict"] == "fail" else (
            res["undetermined"] if res["verdict"] == "na" else res["targets"])
        locs = locate(plan, shown, source_dir) if source_dir else {}
        results.append(Result(q, meta["title"], meta["level"], res["verdict"], _reason(q, pkg),
                              sorted(shown), why=meta["why"], fix=meta["fix"], docs=meta["docs"], locations=locs))
    resources = sum(1 for _ in _iter_resources(plan.get("planned_values", {}).get("root_module", {})))
    stats = {"resources_in_plan": resources, "opa_eval_s": round(eval_s, 3)}
    return ScanReport("iac", target, results, notes=list(notes or []), stats=stats)


def _iter_resources(module: dict):
    yield from module.get("resources", []) or []
    for child in module.get("child_modules", []) or []:
        yield from _iter_resources(child)


# ===================================================================== account

def scan_account(session, regions: list[str], *, items: list[str] | None = None, log=print,
                 now: datetime | None = None) -> ScanReport:
    from botocore.exceptions import BotoCoreError, ClientError

    from .account_checks import ACCOUNT_CHECKS, GLOBAL
    from .readonly import ReadOnlyViolation
    from .runtime_checks import Ctx

    items = items or scan_items("account")
    memo: dict = {"now": now} if now else {}
    ctxs: dict[str, Ctx] = {}

    def ctx_for(region: str) -> Ctx:
        if region not in ctxs:
            ctxs[region] = Ctx(lambda svc, r=region: session.client(svc, r), region=region, memo=memo)
        return ctxs[region]

    memo["region_ctx"] = ctx_for
    ident = session.identity()
    results, calls_started = [], time.monotonic()
    timings: dict[str, float] = {}
    for q in sorted(items, key=_id_key):
        fn, scope = ACCOUNT_CHECKS[q]
        meta = _meta(q)
        for region in ([regions[0]] if scope == GLOBAL else regions):
            t0 = time.monotonic()
            try:
                cr = fn(ctx_for(region))
                status, reason, resources = cr.verdict, cr.reason, cr.resources
            except ReadOnlyViolation:
                raise
            except ClientError as exc:
                err = exc.response.get("Error", {})
                code, op = err.get("Code", "?"), exc.operation_name
                hint = " (the scanning identity lacks this permission; see `abt scan account --print-iam-policy`)" \
                    if code in ("AccessDenied", "AccessDeniedException", "UnauthorizedOperation") else ""
                status, reason, resources = "error", f"{op}: {code}{hint}", []
            except (BotoCoreError, TimeoutError, KeyError, ValueError, TypeError) as exc:
                status, reason, resources = "error", f"{exc.__class__.__name__}: {' '.join(str(exc).split())[:200]}", []
            timings[f"{q}@{region}" if scope != GLOBAL else q] = round(time.monotonic() - t0, 3)
            results.append(Result(q, meta["title"], meta["level"], status, reason, sorted(resources),
                                  region=None if scope == GLOBAL else region, why=meta["why"], fix=meta["fix"],
                                  docs=meta["docs"]))
            log(f"  {q:<6} {region if scope != GLOBAL else 'global':<14} {status}")
    target = {"account": ident["account"], "principal": ident["arn"], "regions": regions,
              "session": session.kind, **({"endpoint_url": session.endpoint_url} if session.endpoint_url else {})}
    stats = {"seconds": round(time.monotonic() - calls_started, 3), "per_check_s": timings}
    return ScanReport("account", target, results, stats=stats)
