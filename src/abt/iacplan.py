"""Turn a user's Terraform/OpenTofu directory into plan JSON without touching AWS.

`abt scan iac <dir>` runs `tofu plan` on a throwaway copy of the directory:

1. Copy. The directory is copied to a work directory, together with every local module it
   calls (`source = "../.."`), so the user's tree is never written to (no `.terraform/`,
   no lock file changes). State files and `.terraform/` are not copied.
2. Override. abt adds `abt_scan_override.tf`: local backend, fake credentials, and for
   every `aws` provider block (default and aliases) the settings that keep it local.
3. init: providers and registry modules are downloaded from their public registries.
   No AWS credentials exist in this environment.
4. plan: against a throwaway Moto server on 127.0.0.1, so data sources such as
   `aws_caller_identity` or `aws_availability_zones` answer with emulator values. Every
   proxy variable points at abt's egress gate, which forwards only to that Moto server
   and refuses (and counts) everything else. Credentials are fake; the user's profiles,
   SSO caches and environment credentials are not visible to tofu.

The plan therefore describes what the code would create in an empty account. Values that
come from the real account (existing resource ids, remote state) are not known; such
attributes are `unknown` in the plan and the policies treat them as undetermined.
For a plan of the real account, run `terraform plan -out p && terraform show -json p >
plan.json` yourself and give abt the JSON file.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import guard

_LOCAL_SOURCE = re.compile(r'^\s*source\s*=\s*"(\.{1,2}/[^"]*)"', re.M)
_PROVIDER_BLOCK = re.compile(r'provider\s+"aws"\s*\{(.*?)^\}', re.S | re.M)
_ALIAS = re.compile(r'^\s*alias\s*=\s*"([^"]+)"', re.M)
_SKIP_DIRS = {".terraform", ".git", ".terragrunt-cache", "node_modules"}
COPY_LIMIT_BYTES = 200 * 1024 * 1024
OVERRIDE_NAME = "abt_scan_override.tf"


class PlanError(RuntimeError):
    """The directory could not be planned; the message says why and what to do."""


def tf_files(directory: Path) -> list[Path]:
    return sorted(p for p in directory.glob("*.tf") if p.is_file())


def local_module_dirs(directory: Path, _seen: set[Path] | None = None) -> set[Path]:
    """Every directory reachable through local `source = "./..."` or `"../..."` module calls."""
    seen = _seen if _seen is not None else set()
    directory = directory.resolve()
    if directory in seen:
        return seen
    seen.add(directory)
    for tf in tf_files(directory):
        for rel in _LOCAL_SOURCE.findall(tf.read_text(encoding="utf-8", errors="replace")):
            target = (directory / rel.split("//")[0]).resolve()
            if target.is_dir():
                local_module_dirs(target, seen)
    return seen


def copy_root(directory: Path) -> Path:
    """The smallest directory that contains `directory` and all its local modules."""
    dirs = [str(d) for d in local_module_dirs(directory)]
    return Path(os.path.commonpath(dirs))


def _ignorer(*exclude: Path):
    """copytree filter: skip tool directories, state, plan files, an earlier override, and
    abt's own work directory when it lies inside the copied tree (it would copy itself)."""
    excluded = {p.resolve() for p in exclude}

    def ignore(directory: str, names: list[str]) -> set[str]:
        base = Path(directory).resolve()
        return {n for n in names if n in _SKIP_DIRS or ".tfstate" in n or n.endswith(".tfplan")
                or n == OVERRIDE_NAME or (base / n) in excluded}

    return ignore


def _tree_size(root: Path) -> int:
    total = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for name in filenames:
            try:
                total += (Path(dirpath) / name).stat().st_size
            except OSError:
                pass
        if total > COPY_LIMIT_BYTES:
            break
    return total


def provider_aliases(directory: Path) -> list[str | None]:
    """`None` for the default aws provider, plus every alias declared in the directory."""
    aliases: list[str | None] = [None]
    for tf in tf_files(directory):
        for body in _PROVIDER_BLOCK.findall(tf.read_text(encoding="utf-8", errors="replace")):
            m = _ALIAS.search(body)
            if m and m.group(1) not in aliases:
                aliases.append(m.group(1))
    return aliases


def override_tf(aliases: list[str | None], state_path: Path) -> str:
    """Settings merged over the user's own provider and backend blocks (Terraform override
    file rules: arguments here replace the user's arguments of the same name)."""
    blocks = []
    for alias in aliases:
        alias_line = f'  alias                       = "{alias}"\n' if alias else ""
        blocks.append(f'''provider "aws" {{
{alias_line}  access_key                  = "{guard.EMULATOR_ACCESS_KEY}"
  secret_key                  = "{guard.EMULATOR_SECRET_KEY}"
  token                       = null
  profile                     = null
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_region_validation      = true
  s3_use_path_style           = true
  max_retries                 = 1
}}
''')
    return ("# Written by abt scan iac into a throwaway copy. Keeps every AWS call on a local\n"
            "# Moto server; see abt/iacplan.py.\n"
            f'terraform {{\n  backend "local" {{\n    path = "{state_path.as_posix()}"\n  }}\n}}\n\n'
            + "\n".join(blocks))


@dataclass
class PlanRun:
    plan: dict
    seconds: float
    tofu_version: str
    copied_from: Path
    egress_refused: list[dict] = field(default_factory=list)
    providers: dict[str, str] = field(default_factory=dict)


def _run(cmd: list[str], cwd: Path, env: dict[str, str], timeout: float, step: str) -> str:
    try:
        proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise PlanError(f"tofu {step} took longer than {timeout:.0f}s") from None
    if proc.returncode != 0:
        raise PlanError(f"tofu {step} failed:\n{_error_lines(proc.stdout + proc.stderr)}")
    return proc.stdout


def _error_lines(text: str, limit: int = 40) -> str:
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    start = next((i for i, ln in enumerate(lines) if "Error" in ln), max(0, len(lines) - limit))
    return "\n".join(lines[start:start + limit])


def plan_directory(directory: Path, tofu: Path, *, var_files: list[Path] = (), variables: list[str] = (),
                   work_root: Path, timeout: float = 1800.0, keep: bool = False, log=print,
                   plugin_cache: Path | None = None) -> PlanRun:
    directory = directory.resolve()
    if not tf_files(directory):
        raise PlanError(f"{directory}: no *.tf files here. Give the directory that holds your root module, "
                        "or a plan JSON file (terraform show -json).")
    root = copy_root(directory)
    size = _tree_size(root)
    if size > COPY_LIMIT_BYTES:
        raise PlanError(f"{root}: more than {COPY_LIMIT_BYTES // 2**20} MiB to copy (the directory and its "
                        "local modules). Give a plan JSON file instead.")
    work_root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="scan-", dir=work_root))
    started = time.monotonic()
    try:
        tree = work / "src"
        shutil.copytree(root, tree, ignore=_ignorer(work_root), symlinks=False)
        target = tree / directory.relative_to(root)
        (target / OVERRIDE_NAME).write_text(override_tf(provider_aliases(directory), work / "terraform.tfstate"))
        home = work / "home"
        home.mkdir()
        cache = plugin_cache or work_root / "plugin-cache"
        cache.mkdir(parents=True, exist_ok=True)
        base = {"TF_IN_AUTOMATION": "1", "TF_INPUT": "0", "TF_PLUGIN_CACHE_DIR": str(cache),
                "TF_DATA_DIR": str(work / "tfdata"), "CHECKPOINT_DISABLE": "1"}
        # init: registry downloads only. Fake credentials, AWS endpoint on a closed port.
        log(f"tofu init in a copy of {root} (providers and registry modules download from public registries)")
        _run([str(tofu), "init", "-input=false", "-no-color"], target, guard.isolated_env(base, home=str(home)),
             timeout, "init")
        extra = []
        for vf in var_files:
            vf = Path(vf).resolve()
            if not vf.is_file():
                raise PlanError(f"--var-file {vf}: no such file")
            extra.append(f"-var-file={vf}")
        extra += [f"-var={v}" for v in variables]
        from .backends import MotoPypi
        from .egress import EgressGate

        moto = MotoPypi()
        moto.start()
        try:
            with EgressGate(moto.endpoint) as gate:
                env = guard.runtime_env(moto.endpoint, gate.url, home=str(home), extra=base)
                log("tofu plan against a throwaway local Moto server (no request leaves 127.0.0.1)")
                _run([str(tofu), "plan", "-input=false", "-lock=false", "-no-color", "-refresh=false",
                      f"-out={work / 'plan.bin'}", *extra], target, env, timeout, "plan")
                shown = _run([str(tofu), "show", "-json", str(work / "plan.bin")], target, env, timeout, "show")
                refused = list(gate.refused)
        finally:
            moto.stop()
        version = _run([str(tofu), "version", "-json"], target, guard.isolated_env(base, home=str(home)),
                       60, "version")
        info = json.loads(version)
        plan = json.loads(shown)
        _drop_override(plan)
        return PlanRun(plan=plan, seconds=time.monotonic() - started,
                       tofu_version=info.get("terraform_version", "?"), copied_from=root,
                       egress_refused=refused, providers=info.get("provider_selections", {}))
    finally:
        if not keep:
            shutil.rmtree(work, ignore_errors=True)


def _drop_override(plan: dict) -> None:
    """The fake credentials from the override file are not the user's configuration."""
    cfg = plan.get("configuration", {})
    for pc in (cfg.get("provider_config") or {}).values():
        expr = pc.get("expressions") or {}
        for key in ("access_key", "secret_key", "token", "profile"):
            expr.pop(key, None)
