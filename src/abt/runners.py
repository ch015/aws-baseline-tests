"""Tools that produce verdicts on fixtures, normalized to whitelisted records (DESIGN §8.1).

ours-static: this project's Rego policies, evaluated with the pinned OPA binary.
b0-always-*: sanity baselines.
b1-checkov-*: Checkov on the same plan JSON (optional extra), mapped with specs/tool-maps.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import yaml

from . import guard
from .fixtures import Fixture
from .paths import POLICIES_DIR, SPECS_DIR, WORK_DIR
from .tools import find_tool

VERDICTS = ("pass", "fail", "na", "error")
# Only these fields ever leave a runner. Free-text tool fields are dropped here.
RECORD_FIELDS = ("fixture_id", "cis_id", "tool", "backend", "verdict", "resource_logical_ids", "check_ids")


def record(fixture_id: str, cis_id: str, tool: str, verdict: str, resources=(), checks=(),
           backend: str = "static") -> dict:
    if verdict not in VERDICTS:
        raise ValueError(verdict)
    rec = {
        "fixture_id": fixture_id,
        "cis_id": cis_id,
        "tool": tool,
        "backend": backend,
        "verdict": verdict,
        "resource_logical_ids": sorted(resources),
        "check_ids": sorted(checks),
    }
    assert tuple(rec) == RECORD_FIELDS
    return rec


def _keep_error(log: list, outdir_name: str, fixture_id: str, cmd: str, returncode, stderr: str) -> None:
    """Record a tool failure: full text under .work/, short summary in the run's error log."""
    path = WORK_DIR / outdir_name / f"{fixture_id.replace('/', '__')}.stderr.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(stderr)
    summary = " ".join(stderr.strip().split())[:300]
    log.append({"fixture_id": fixture_id, "command": cmd, "returncode": returncode, "stderr": summary})


class OpaRunner:
    name = "ours-static"

    def __init__(self, opa: Path | None = None, timeout: float = 120.0, policies_dir: Path = POLICIES_DIR):
        self.opa = opa or find_tool("opa")
        if self.opa is None:
            raise RuntimeError("OPA not fetched: run `abt tools fetch`")
        self.timeout = timeout
        self.policies_dir = policies_dir
        self.error_log: list[dict] = []

    def covered_items(self, items: list[str]) -> set[str]:
        return set(items)

    def evaluate(self, fixture: Fixture, items: list[str]) -> list[dict]:
        cmd = [
            str(self.opa), "eval", "--format", "json",
            "--data", str(self.policies_dir / "lib"), "--data", str(self.policies_dir / "cis_7_0"),
            "--input", str(fixture.plan_json), "data.abt.cis_7_0",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout,
                              env=guard.isolated_env())
        by_id: dict[str, dict] = {}
        if proc.returncode == 0:
            value = json.loads(proc.stdout)["result"][0]["expressions"][0]["value"]
            for pkg_name, pkg in sorted(value.items()):
                if "result" not in pkg:
                    continue
                if pkg["cis_id"] in by_id:
                    raise ValueError(f"two policy packages declare cis_id {pkg['cis_id']} (one is {pkg_name})")
                by_id[pkg["cis_id"]] = pkg["result"]
        else:
            _keep_error(self.error_log, "opa-errors", fixture.id, "opa eval", proc.returncode,
                        proc.stderr or proc.stdout)
        out = []
        for q in items:
            res = by_id.get(q)
            if res is None:
                out.append(record(fixture.id, q, self.name, "error"))
            else:
                out.append(record(fixture.id, q, self.name, res["verdict"], res["failing"]))
        return out


class ConstantRunner:
    def __init__(self, verdict: str):
        self.verdict = verdict
        self.name = f"b0-always-{verdict}"
        self.error_log: list[dict] = []

    def covered_items(self, items: list[str]) -> set[str]:
        return set(items)

    def evaluate(self, fixture: Fixture, items: list[str]) -> list[dict]:
        return [record(fixture.id, q, self.name, self.verdict) for q in items]


def load_tool_map(tool: str) -> dict:
    return yaml.safe_load((SPECS_DIR / "tool-maps" / f"{tool}.yaml").read_text(encoding="utf-8"))


def aggregate_mapped(results: list[tuple[str, str, str]], mapped: list[str]) -> tuple[str, set, set]:
    """results: (check_id, resource, PASSED|FAILED). Returns verdict, failing resources, checks seen."""
    relevant = [r for r in results if r[0] in mapped]
    failing = {res for cid, res, status in relevant if status == "FAILED"}
    checks = {cid for cid, _, _ in relevant}
    if failing:
        return "fail", failing, checks
    if any(status == "PASSED" for _, _, status in relevant):
        return "pass", set(), checks
    return "na", set(), checks


def parse_checkov(report: dict | list) -> list[tuple[str, str, str]]:
    reports = report if isinstance(report, list) else [report]
    out = []
    for rep in reports:
        results = rep.get("results", {})
        for key, status in (("passed_checks", "PASSED"), ("failed_checks", "FAILED")):
            for chk in results.get(key, []):
                out.append((chk["check_id"], chk.get("resource", ""), status))
    return out


class CheckovRunner:
    """Runs Checkov offline: no API key, --skip-download, isolated environment."""

    def __init__(self, scope: str, timeout: float = 300.0):
        self.scope = scope
        self.name = f"b1-checkov-{scope}"
        self.timeout = timeout
        self.binary = shutil.which("checkov")
        if self.binary is None:
            raise RuntimeError("checkov not installed: `uv sync --extra checkov`")
        self.map = load_tool_map("checkov")["items"]
        self._cache: dict[str, list | None] = {}
        self.error_log: list[dict] = []

    def covered_items(self, items: list[str]) -> set[str]:
        """Items with at least one mapped check; the rest are `not covered` (review M-01)."""
        return {q for q in items if self.map.get(q, {}).get(self.scope)}

    def raw(self, fixture: Fixture) -> list[tuple[str, str, str]] | None:
        """Parsed results, or None when Checkov failed (exit code > 1 or unreadable output)."""
        if fixture.id in self._cache:
            return self._cache[fixture.id]
        outdir = WORK_DIR / "checkov" / fixture.id
        outdir.mkdir(parents=True, exist_ok=True)
        env = guard.isolated_env({"BC_SKIP_MAPPING": "TRUE", "CHECKOV_EXPERIMENTAL_TERRAFORM_MANAGED_MODULES": "False"},
                                 home=str(outdir))
        cmd = [self.binary, "-f", str(fixture.plan_json), "--framework", "terraform_plan",
               "-o", "json", "--skip-download", "--compact"]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout, env=env)
        (outdir / "checkov.json").write_text(proc.stdout)  # raw output stays in .work/
        parsed: list | None = None
        # Checkov exits 0 when all checks pass and 1 when some fail; anything else is an error.
        if proc.returncode in (0, 1):
            try:
                parsed = parse_checkov(json.loads(proc.stdout)) if proc.stdout.strip() else None
            except (json.JSONDecodeError, AttributeError, KeyError, TypeError):
                parsed = None
        if parsed is None:
            _keep_error(self.error_log, "checkov-errors", fixture.id, "checkov", proc.returncode,
                        (proc.stderr or "") + "\n" + proc.stdout[:2000])
        self._cache[fixture.id] = parsed
        return parsed

    def evaluate(self, fixture: Fixture, items: list[str]) -> list[dict]:
        results = self.raw(fixture)
        out = []
        for q in items:
            mapped = self.map.get(q, {}).get(self.scope, [])
            if not mapped:
                out.append(record(fixture.id, q, self.name, "na"))
                continue
            if results is None:
                out.append(record(fixture.id, q, self.name, "error"))
                continue
            verdict, failing, checks = aggregate_mapped(results, mapped)
            out.append(record(fixture.id, q, self.name, verdict, failing, checks))
        return out
