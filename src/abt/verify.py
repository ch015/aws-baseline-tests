"""`abt verify account`: check `abt scan account` end to end on a local emulator.

1. Start the backend (Moto PyPI, Moto Docker or Floci) on 127.0.0.1 and its egress gate.
2. `tofu apply` the demo account (examples/account-demo/main.tf) with the pinned
   OpenTofu and AWS provider; every endpoint is the emulator, credentials are fake.
3. Run the account scan through abt.readonly in emulator mode: the same allow-listed
   clients and checks as a real scan, only the endpoint and credentials differ.
4. Compare every item with examples/account-demo/expected.yaml and write the scan
   outputs plus a comparison to results/v0.3-account-verify/<backend>/.

Nothing here can reach AWS: the guard refuses non-loopback endpoints, tofu runs behind
the egress gate, and the scan session's before-send hook refuses non-loopback URLs.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

import yaml

from . import guard
from .backends import make_backend
from .deploy import provider_tf
from .egress import EgressGate
from .iac import PROVIDER_DIR
from .paths import RESULTS_DIR, ROOT, WORK_DIR

DEMO_DIR = ROOT / "examples" / "account-demo"
DEMO_SERVICES = ("cloudtrail", "config", "ec2", "efs", "iam", "kms", "rds", "s3", "s3control", "securityhub", "sts")


def apply_demo(tofu: Path, endpoint: str, proxy: str, workdir: Path, timeout: float = 1800.0) -> dict:
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True)
    shutil.copy(DEMO_DIR / "main.tf", workdir / "main.tf")
    (workdir / "provider.tf").write_text(provider_tf(endpoint, DEMO_SERVICES))
    shutil.copy(PROVIDER_DIR / ".terraform.lock.hcl", workdir / ".terraform.lock.hcl")
    cache = WORK_DIR / "plugin-cache"
    if not (cache / "registry.opentofu.org" / "hashicorp" / "aws").is_dir():
        raise RuntimeError("AWS provider not cached: run `abt runtime prepare` (network, once)")
    env = guard.runtime_env(endpoint, proxy, home=str(workdir), extra={"TF_IN_AUTOMATION": "1", "TF_INPUT": "0"})
    t0 = time.monotonic()
    for cmd in ([str(tofu), "init", "-input=false", "-lockfile=readonly", "-backend=false", f"-plugin-dir={cache}"],
                [str(tofu), "apply", "-input=false", "-auto-approve", "-lock=false", "-no-color", "-parallelism=4"]):
        proc = subprocess.run(cmd, cwd=workdir, env=env, capture_output=True, text=True, timeout=timeout)
        (workdir / f"{cmd[1]}.log").write_text(proc.stdout + "\n" + proc.stderr)
        if proc.returncode != 0:
            errors = [ln.strip(" │╷╵") for ln in (proc.stdout + proc.stderr).splitlines() if "Error" in ln]
            return {"ok": False, "seconds": round(time.monotonic() - t0, 1), "errors": errors[:20]}
    state = json.loads(subprocess.run([str(tofu), "show", "-json"], cwd=workdir, env=env, capture_output=True,
                                      text=True, timeout=timeout).stdout or "{}")
    n = len((state.get("values") or {}).get("root_module", {}).get("resources", []))
    return {"ok": True, "seconds": round(time.monotonic() - t0, 1), "resources": n}


def verify_account(backend_id: str, tofu: Path, *, out_root: Path = RESULTS_DIR, log=print) -> dict:
    from .readonly import ReadOnlySession
    from .scan import scan_account
    from .scan_output import write_all

    expected = {str(k): v for k, v in yaml.safe_load((DEMO_DIR / "expected.yaml").read_text()).items()}
    out = out_root / "v0.3-account-verify" / backend_id
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    backend = make_backend(backend_id)
    backend.start()
    try:
        with EgressGate(backend.endpoint) as gate:
            log(f"{backend_id}: emulator on {backend.endpoint}; applying the demo account")
            applied = apply_demo(tofu, backend.endpoint, gate.url, WORK_DIR / "verify-account" / backend_id)
            log(f"{backend_id}: apply {'ok' if applied['ok'] else 'FAILED'} in {applied['seconds']}s")
            refused = list(gate.refused)
        t0 = time.monotonic()
        session = ReadOnlySession(endpoint_url=backend.endpoint)
        report = scan_account(session, ["us-east-1"], log=log)
        scan_s = round(time.monotonic() - t0, 1)
        peers = backend.peer_sample() if hasattr(backend, "peer_sample") else None
    finally:
        backend.stop()
    write_all(report, out, ["md", "html", "json", "sarif"])
    rows = []
    for r in report.results:
        exp = expected.get(r.cis_id)
        rows.append({"cis_id": r.cis_id, "region": r.region, "expected": exp, "observed": r.status,
                     "match": exp == r.status, "reason": r.reason})
    summary = {
        "backend": backend_id, "info": backend.info(), "apply": applied, "scan_seconds": scan_s,
        "egress_refused_during_apply": refused, "container_peers": peers,
        "items": len(rows), "match": sum(1 for x in rows if x["match"]),
        "mismatch": [x for x in rows if not x["match"]],
    }
    (out / "comparison.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=1, sort_keys=True,
                                                    default=str) + "\n")
    lines = [f"# abt verify account: {backend_id}", "",
             f"- apply: {'ok' if applied['ok'] else 'failed'} in {applied['seconds']} s"
             + (f", {applied.get('resources')} resources" if applied.get("resources") else ""),
             f"- scan: {scan_s} s, {summary['match']}/{summary['items']} items as expected",
             f"- egress gate refusals during apply: {len(refused)}",
             "", "| item | expected | observed | detail |", "|---|---|---|---|"]
    for x in rows:
        mark = "" if x["match"] else " **≠**"
        lines.append(f"| {x['cis_id']} | {x['expected']} | {x['observed']}{mark} | {x['reason'].replace('|', '/')} |")
    if not applied["ok"]:
        lines += ["", "Apply errors:", ""] + [f"- {e}" for e in applied["errors"]]
    (out / "comparison.md").write_text("\n".join(lines) + "\n")
    summary["out"] = str(out)
    return summary
