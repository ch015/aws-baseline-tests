"""`abt run <experiment.yaml>`: evaluate fixtures, score, write results/<run_id>/."""

from __future__ import annotations

import hashlib
import json
import platform
import shutil
import subprocess
import time
from pathlib import Path

import yaml

from . import __version__
from .catalog import CATALOG_DIR, load_catalog
from .fixtures import load_fixtures
from .iac import PLANS_LOCK, verify_plans
from .impact import compute_impacts
from .paths import FIXTURES_DIR, POLICIES_DIR, RESULTS_DIR, ROOT, SPECS_DIR
from .report import render
from .runners import CheckovRunner, ConstantRunner, OpaRunner
from .scoring import accuracy, coverage, item_sets
from .tools import find_tool, sha256_file

PACKAGE_DIR = Path(__file__).resolve().parent
OUTPUT_FILES = ("scores.json", "report.md", "verdicts.jsonl")


def _tree_digest(paths: list[Path], base: Path = ROOT) -> str:
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(str(p.relative_to(base)).encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def _tool_version(cmd: list[str]) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"unavailable: {exc.__class__.__name__}"
    out = (proc.stdout or proc.stderr).strip()
    return out.splitlines()[0] if out else ""


def collect_inputs(exp_bytes: bytes, tools: list[str]) -> dict:
    """Everything that can change a result. The run_id is a hash of this dict."""
    opa = find_tool("opa")  # verifies the binary against tools.lock.json
    if opa is None:
        raise RuntimeError("OPA not fetched: run `abt tools fetch`")
    inputs = {
        "experiment": hashlib.sha256(exp_bytes).hexdigest(),
        "catalog": _tree_digest(list(CATALOG_DIR.glob("*.yaml"))),
        "schemas": _tree_digest(list((SPECS_DIR / "schema").glob("*.json"))),
        "expected": _tree_digest(list(FIXTURES_DIR.glob("*/*/expected.yaml"))),
        "plans_lock": sha256_file(PLANS_LOCK),
        "policies": _tree_digest(list(POLICIES_DIR.rglob("*.rego"))),
        "tool_maps": _tree_digest(list((SPECS_DIR / "tool-maps").glob("*.yaml"))),
        "code": _tree_digest(list(PACKAGE_DIR.rglob("*.py")), base=PACKAGE_DIR),
        "tools": ",".join(tools),
        "abt": __version__,
        "python": platform.python_version(),
        "opa_sha256": sha256_file(opa),
        "opa_version": _tool_version([str(opa), "version"]),
    }
    if any(t.startswith("b1-checkov-") for t in tools):
        checkov = shutil.which("checkov")
        inputs["checkov_version"] = _tool_version([checkov, "--version"]) if checkov else "missing"
    return inputs


def _write_outputs(outdir: Path, files: dict[str, str]) -> None:
    """Refuse to replace an existing run directory whose outputs differ."""
    existing = {n: (outdir / n).read_text() for n in OUTPUT_FILES if (outdir / n).exists()}
    changed = sorted(n for n, text in existing.items() if files.get(n) != text)
    if changed:
        raise RuntimeError(
            f"{outdir} already exists with different {', '.join(changed)}: the same inputs gave "
            "different outputs, or the directory was edited. Move it away and rerun."
        )
    outdir.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (outdir / name).write_text(text)


def make_runner(name: str):
    if name == "ours-static":
        return OpaRunner()
    if name.startswith("b0-always-"):
        return ConstantRunner(name.removeprefix("b0-always-"))
    if name.startswith("b1-checkov-"):
        return CheckovRunner(name.removeprefix("b1-checkov-"))
    raise ValueError(f"unknown tool {name}")


def _git_state() -> tuple[str | None, bool | None]:
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                text=True, timeout=10).stdout.strip() or None
        if commit is None:
            return None, None
        dirty = bool(subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True,
                                    text=True, timeout=10).stdout.strip())
        return commit, dirty
    except (OSError, subprocess.SubprocessError):
        return None, None


def run_experiment(path: Path, *, extra_tools: list[str] = (), out_root: Path = RESULTS_DIR) -> Path:
    exp_bytes = path.read_bytes()
    exp = yaml.safe_load(exp_bytes)
    problems = verify_plans()
    if problems:
        raise RuntimeError("fixtures out of date:\n" + "\n".join(problems))
    catalog = load_catalog()
    fixtures = load_fixtures()
    impacts = compute_impacts(catalog, fixtures)
    fixture_problems = [f"{fid}: {p}" for fid, imp in sorted(impacts.items()) for p in imp.problems]
    tools = list(exp["tools"]) + [t for t in extra_tools if t not in exp["tools"]]

    inputs = collect_inputs(exp_bytes, tools)
    run_id = f"{exp['name']}-" + hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()[:12]
    outdir = out_root / run_id
    started = time.time()

    items = catalog.implemented_static()
    runners = {tool: make_runner(tool) for tool in tools}
    verdicts = []
    for tool, runner in runners.items():
        for f in fixtures:
            verdicts.extend(runner.evaluate(f, items))
    verdicts.sort(key=lambda r: (r["tool"], r["fixture_id"], r["cis_id"]))
    errors = {tool: runner.error_log for tool, runner in runners.items() if runner.error_log}

    sets = item_sets(catalog, fixtures, impacts)
    seed, resamples = int(exp["seed"]), int(exp.get("bootstrap_resamples", 2000))
    scores = {
        "experiment": exp["name"],
        "run_id": run_id,
        "cis_version": exp["cis_version"],
        "tools": tools,
        "fixtures": {
            "total": len(fixtures),
            "compliant": sum(1 for f in fixtures if f.kind == "compliant"),
            "mutant": sum(1 for f in fixtures if f.kind == "mutant"),
            "multi_violation": len(sets.multi),
        },
        "affected_items": {fid: sorted(imp.affected) for fid, imp in sorted(impacts.items())},
        "fixture_problems": fixture_problems,
        "errors": errors,
        "coverage": coverage(catalog),
        "accuracy": {t: accuracy(catalog, sets, verdicts, t, seed=seed, resamples=resamples) for t in tools},
    }
    verdict_lines = "".join(json.dumps({"run_id": run_id, **rec}, sort_keys=True) + "\n" for rec in verdicts)
    _write_outputs(outdir, {
        "verdicts.jsonl": verdict_lines,
        "scores.json": json.dumps(scores, indent=1, sort_keys=True) + "\n",
        "report.md": render(scores),
    })
    commit, dirty = _git_state()
    manifest = {
        "run_id": run_id, "inputs": inputs, "git_commit": commit, "git_dirty": dirty,
        "experiment_path": str(path), "started_unix": round(started, 3),
        "finished_unix": round(time.time(), 3),
        "host": {"system": platform.system(), "machine": platform.machine(),
                 "python": platform.python_version()},
        "prereg_tag": None,  # DESIGN §2.1: `prereg-v0.1` is created by the owner (signed); not yet
    }
    (outdir / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return outdir
