"""Plan fixtures with the pinned OpenTofu and record reproducible plan JSON.

`abt fixtures plan` is a networked, opt-in step: the first `tofu init` downloads the
pinned AWS provider (hash-checked against fixtures/_provider/.terraform.lock.hcl).
The resulting plan.json files are committed so tests run offline. `abt fixtures
verify` (offline) checks that every committed plan still matches its inputs.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from . import guard
from .fixtures import Fixture, load_fixtures
from .paths import FIXTURES_DIR, WORK_DIR
from .tools import find_tool, load_lock

PROVIDER_DIR = FIXTURES_DIR / "_provider"
PLANS_LOCK = FIXTURES_DIR / "plans.lock.json"
PROVIDER_VERSION = "6.74.0"

# Keys that change from run to run or machine to machine and carry no fixture meaning.
_VOLATILE_KEYS = ("timestamp",)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def input_digest(fixture: Fixture) -> dict[str, str]:
    return {
        "main_tf": _sha256(fixture.main_tf.read_bytes()),
        "provider_tf": _sha256((PROVIDER_DIR / "provider.tf").read_bytes()),
        "provider_lock": _sha256((PROVIDER_DIR / ".terraform.lock.hcl").read_bytes()),
    }


def normalize_plan(raw: dict) -> dict:
    plan = {k: v for k, v in raw.items() if k not in _VOLATILE_KEYS}
    return plan


def canonical_json(obj: dict) -> bytes:
    return (json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def _run(cmd: list[str], cwd: Path, env: dict[str, str], timeout: float) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed in {cwd}:\n{proc.stdout}\n{proc.stderr}")
    return proc


def plan_fixture(fixture: Fixture, tofu: Path, *, timeout: float = 600.0) -> bytes:
    workdir = WORK_DIR / "plan" / fixture.id
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True)
    shutil.copy(fixture.main_tf, workdir / "main.tf")
    shutil.copy(PROVIDER_DIR / "provider.tf", workdir / "provider.tf")
    shutil.copy(PROVIDER_DIR / ".terraform.lock.hcl", workdir / ".terraform.lock.hcl")
    cache = WORK_DIR / "plugin-cache"
    cache.mkdir(parents=True, exist_ok=True)
    env = guard.isolated_env(
        {"TF_PLUGIN_CACHE_DIR": str(cache), "TF_IN_AUTOMATION": "1", "TF_INPUT": "0"},
        home=str(workdir),
    )
    _run([str(tofu), "init", "-input=false", "-lockfile=readonly", "-backend=false"], workdir, env, timeout)
    _run([str(tofu), "plan", "-input=false", "-refresh=false", "-lock=false", "-out=plan.bin"], workdir, env, timeout)
    shown = _run([str(tofu), "show", "-json", "plan.bin"], workdir, env, timeout)
    return canonical_json(normalize_plan(json.loads(shown.stdout)))


def plan_all(*, only: str | None = None) -> dict:
    tofu = find_tool("tofu")
    if tofu is None:
        raise RuntimeError("OpenTofu not fetched: run `abt tools fetch --with-tofu`")
    lock = json.loads(PLANS_LOCK.read_text()) if PLANS_LOCK.exists() else {"fixtures": {}}
    lock["tofu"] = load_lock()["tofu"]["version"]
    lock["aws_provider"] = PROVIDER_VERSION
    for fixture in load_fixtures():
        if only and not fixture.id.startswith(only):
            continue
        data = plan_fixture(fixture, tofu)
        fixture.plan_json.write_bytes(data)
        lock["fixtures"][fixture.id] = {**input_digest(fixture), "plan_json": _sha256(data)}
        print(f"planned {fixture.id}")
    lock["fixtures"] = dict(sorted(lock["fixtures"].items()))
    PLANS_LOCK.write_bytes(canonical_json(lock))
    return lock


def verify_plans() -> list[str]:
    """Offline: every fixture has a plan.json whose inputs and bytes match plans.lock.json."""
    problems: list[str] = []
    lock = json.loads(PLANS_LOCK.read_text())["fixtures"]
    fixtures = load_fixtures()
    for fixture in fixtures:
        rec = lock.get(fixture.id)
        if rec is None:
            problems.append(f"{fixture.id}: not in plans.lock.json (run `abt fixtures plan`)")
            continue
        if not fixture.plan_json.is_file():
            problems.append(f"{fixture.id}: plan.json missing")
            continue
        for key, value in input_digest(fixture).items():
            if rec.get(key) != value:
                problems.append(f"{fixture.id}: {key} changed since the plan was generated")
        if rec.get("plan_json") != _sha256(fixture.plan_json.read_bytes()):
            problems.append(f"{fixture.id}: plan.json bytes differ from plans.lock.json")
    known = {f.id for f in fixtures}
    problems += [f"{fid}: in plans.lock.json but no fixture" for fid in lock if fid not in known]
    return problems
