"""`abt run <experiment.yaml>`: evaluate fixtures, score, write results/<run_id>/."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import time
from pathlib import Path

import yaml

from . import __version__
from .catalog import CATALOG_DIR, load_catalog
from .fixtures import load_fixtures
from .iac import PLANS_LOCK, verify_plans
from .impact import compute_impacts
from .paths import POLICIES_DIR, RESULTS_DIR, ROOT
from .report import render
from .runners import CheckovRunner, ConstantRunner, OpaRunner
from .scoring import accuracy, coverage, item_sets
from .tools import load_lock, sha256_file


def _tree_digest(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(str(p.relative_to(ROOT)).encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def make_runner(name: str):
    if name == "ours-static":
        return OpaRunner()
    if name.startswith("b0-always-"):
        return ConstantRunner(name.removeprefix("b0-always-"))
    if name.startswith("b1-checkov-"):
        return CheckovRunner(name.removeprefix("b1-checkov-"))
    raise ValueError(f"unknown tool {name}")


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

    inputs = {
        "experiment": hashlib.sha256(exp_bytes).hexdigest(),
        "catalog": _tree_digest(list(CATALOG_DIR.glob("*.yaml"))),
        "policies": _tree_digest(list(POLICIES_DIR.rglob("*.rego"))),
        "plans_lock": sha256_file(PLANS_LOCK),
        "tools": ",".join(tools),
        "abt": __version__,
        "opa": load_lock()["opa"]["version"],
    }
    run_id = f"{exp['name']}-" + hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()[:12]
    outdir = out_root / run_id
    outdir.mkdir(parents=True, exist_ok=True)
    started = time.time()

    items = catalog.implemented_static()
    verdicts = []
    for tool in tools:
        runner = make_runner(tool)
        for f in fixtures:
            verdicts.extend(runner.evaluate(f, items))
    verdicts.sort(key=lambda r: (r["tool"], r["fixture_id"], r["cis_id"]))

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
        "coverage": coverage(catalog),
        "accuracy": {t: accuracy(catalog, sets, verdicts, t, seed=seed, resamples=resamples) for t in tools},
    }
    with open(outdir / "verdicts.jsonl", "w", encoding="utf-8") as fh:
        for rec in verdicts:
            fh.write(json.dumps({"run_id": run_id, **rec}, sort_keys=True) + "\n")
    (outdir / "scores.json").write_text(json.dumps(scores, indent=1, sort_keys=True) + "\n")
    (outdir / "report.md").write_text(render(scores))

    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                text=True, timeout=10).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        commit = None
    manifest = {
        "run_id": run_id, "inputs": inputs, "git_commit": commit,
        "experiment_path": str(path), "started_unix": round(started, 3),
        "finished_unix": round(time.time(), 3),
        "host": {"system": platform.system(), "machine": platform.machine(),
                 "python": platform.python_version()},
        "prereg_tag": None,  # DESIGN §2.1: `prereg-v0.1` is created by the owner (signed); not yet
    }
    (outdir / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return outdir
