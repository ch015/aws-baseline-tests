"""`abt runtime run <experiment.yaml>`: apply fixtures to emulators, check them at runtime,
compare with the static verdicts and the reviewed expectations (DESIGN §6.3, §6.4, §7.4).

Per backend: start it on loopback, start the egress gate, then for each fixture reset
and seed the emulator, `tofu apply`, run the boto3 checks, record verdicts. Outputs go to
results/<run_id>/. The files compared for determinism (verdicts, scores, deviations,
report) hold no timings; timings are in timing.json and manifest.json.
"""

from __future__ import annotations

import hashlib
import json
import platform
import re
import time
from collections import Counter
from pathlib import Path

import yaml

from . import __version__, guard
from .backends import EMULATORS_LOCK, make_backend
from .catalog import load_catalog
from .deploy import apply_fixture
from .egress import EgressGate
from .fixtures import load_fixtures
from .iac import PLANS_LOCK, PROVIDER_DIR, verify_plans
from .impact import compute_impacts
from .paths import RESULTS_DIR, ROOT, WORK_DIR
from .run import _git_state, _write_outputs, collect_inputs
from .runners import OpaRunner, record
from .runtime_checks import CHECKS, Ctx, run_check
from .scoring import accuracy, item_sets, ratio, score_all
from .tools import find_tool, sha256_file

RUNTIME_OUTPUTS = ("verdicts.jsonl", "scores.json", "deviations.json", "report.md")

# Emulator-generated identifiers (request ids, instance/file-system ids, UUIDs) change from
# run to run even with a seed. DESIGN §9.2: outputs keep only stable, logical names.
_VOLATILE = (
    (re.compile(r"RequestID: [^,\s]+"), "RequestID: <id>"),
    # Only the id formats Moto and Floci emit (hex for EC2/EFS, 20+ upper-case alphanumerics
    # for RDS resource ids), not hyphenated logical names such as abt-db-primary01 (review m-05).
    (re.compile(r"(?<![-\w])(i|fs|fsap|sg|vpc|subnet|eni|vol|ami|r)-[0-9a-f]{8,17}(?![-\w])"), r"\1-<id>"),
    (re.compile(r"(?<![-\w])(db|cluster)-[A-Z0-9]{20,}(?![-\w])"), r"\1-<id>"),
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"), "<uuid>"),
)


def stable_text(text: str) -> str:
    for pattern, repl in _VOLATILE:
        text = pattern.sub(repl, text)
    return text
DECIDED = ("pass", "fail")


def runtime_tool(backend_id: str) -> str:
    return f"ours-runtime@{backend_id}"


# ------------------------------------------------------------------ metrics (pure)

def cohen_kappa(pairs: list[tuple[str, str]]) -> float | None:
    n = len(pairs)
    if n == 0:
        return None
    po = sum(1 for a, b in pairs if a == b) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    if pe == 1:
        return 1.0 if po == 1 else None
    return round((po - pe) / (1 - pe), 4)


def _index(verdicts: list[dict], tool: str) -> dict[tuple[str, str], str]:
    return {(r["fixture_id"], r["cis_id"]): r["verdict"] for r in verdicts if r["tool"] == tool}


def agreement(verdicts: list[dict], tool_a: str, tool_b: str, items: list[str]) -> dict:
    """Agreement over pairs where both tools decided (pass/fail), with ComparableRate and κ."""
    a, b = _index(verdicts, tool_a), _index(verdicts, tool_b)
    keys = sorted(set(a) & set(b))
    comparable = [(k, a[k], b[k]) for k in keys if a[k] in DECIDED and b[k] in DECIDED]
    per_item = {}
    for q in items:
        sub = [(x, va, vb) for (x, qq), va, vb in comparable if qq == q]
        per_item[q] = {**ratio(sum(1 for _, va, vb in sub if va == vb), len(sub)),
                       "disagreements": [x for x, va, vb in sub if va != vb]}
    return {
        "a": tool_a, "b": tool_b,
        "agreement": ratio(sum(1 for _, va, vb in comparable if va == vb), len(comparable)),
        "comparable_rate": ratio(len(comparable), len(keys)),
        "kappa": cohen_kappa([(va, vb) for _, va, vb in comparable]),
        "per_item": per_item,
    }


def attribute_support(catalog, observations: dict[tuple[str, str], list[dict]], items: list[str]) -> dict:
    """AttributeSupport_b(q) over the item's catalog (service, API) pairs (DESIGN §6.3).

    A pair is `supported` if it answered with a value on at least one fixture,
    `unsupported` if it was called on a fixture that has the resource kind but never
    returned a value, and `not_exercised` if no selected fixture got that far (for
    example a sample without RDS fixtures). The ratio counts exercised pairs only.
    """
    out = {}
    for q in items:
        apis = [(a["service"], a["api"]) for a in catalog[q].get("apis", [])]
        present, called = {}, set()
        for obs_list in (v for (x, qq), v in observations.items() if qq == q):
            for o in obs_list:
                key = (o["service"], o["api"])
                if o["responded"] and o.get("exercised", True):
                    called.add(key)
                present[key] = present.get(key, False) or (o["responded"] and o["value_present"])
        supported = [f"{s}:{a}" for s, a in apis if present.get((s, a))]
        unsupported = [f"{s}:{a}" for s, a in apis if not present.get((s, a)) and (s, a) in called]
        exercised = len(supported) + len(unsupported)
        out[q] = {**ratio(len(supported), exercised), "supported": supported, "unsupported": unsupported,
                  "not_exercised": [f"{s}:{a}" for s, a in apis
                                    if f"{s}:{a}" not in supported and f"{s}:{a}" not in unsupported]}
    return out


def verifiable_on_backend(support: dict[str, dict], items: list[str]) -> set[str]:
    """Q_{v,b} (DESIGN §6.2): items whose AttributeSupport on this backend is exactly 1.
    An item no selected fixture exercised has no support value and is left out."""
    return {q for q in items if support[q]["n"] and support[q]["value"] == 1}


def deployed_accuracy(catalog, fixtures, impacts, verdicts: list[dict], tool: str, deploy: dict, *,
                      covered: set[str], seed: int, resamples: int) -> dict:
    """Accuracy over the fixtures that deployed on this backend. A failed apply is an
    emulator or fixture problem, not a check result, so this view separates the two; the
    main accuracy keeps every fixture (`error` in the denominator, DESIGN §6.2)."""
    ok = [f for f in fixtures if deploy.get(f.id, {}).get("ok")]
    acc = accuracy(catalog, item_sets(catalog, ok, impacts), verdicts, tool, seed=seed,
                   resamples=resamples, covered=covered)
    acc["excluded_deploy_failed"] = sorted(f.id for f in fixtures if not deploy.get(f.id, {}).get("ok"))
    return acc


def e_judgments(fixtures, verdicts: list[dict], tools: list[str], backends: dict, deploy: dict[str, dict],
                covered: dict[str, set[str]], items: list[str]) -> dict:
    """E_strict / E_lenient per item (DESIGN §7.3).

    A backend *confirms* item q when q is in its Q_{v,b} (every API attribute answered)
    and, on every fixture with a reviewed expectation for q that deployed on it, its
    verdict equals the expectation (at least one such fixture). A lineage confirms q when
    it has a backend that confirms q and none of its backends contradicts it (Moto PyPI
    and Moto Docker are one lineage). E_lenient: at least one lineage confirms q.
    E_strict: at least two different lineages confirm q.
    """
    expected = {(f.id, q): v for f in fixtures for q, v in f.expected.items()}
    got = {(r["tool"], r["fixture_id"], r["cis_id"]): r["verdict"] for r in verdicts}
    out = {}
    for q in items:
        per_backend, lineage_state = {}, {}
        for t in tools:
            bid = t.split("@")[1]
            lin = backends[bid]["lineage"]
            ok_fixtures = [f.id for f in fixtures if deploy.get(bid, {}).get(f.id, {}).get("ok")
                           and (f.id, q) in expected]
            mism = sorted(x for x in ok_fixtures if got.get((t, x, q)) != expected[(x, q)])
            supported = q in covered.get(t, set())
            confirms = supported and bool(ok_fixtures) and not mism
            per_backend[bid] = {"lineage": lin, "in_Q_v_b": supported, "compared": len(ok_fixtures),
                                "mismatches": mism, "confirms": confirms}
            if supported and ok_fixtures:
                lineage_state.setdefault(lin, []).append(confirms)
        confirming = sorted(lin for lin, states in lineage_state.items() if states and all(states))
        out[q] = {"E_strict": len(confirming) >= 2, "E_lenient": len(confirming) >= 1,
                  "confirming_lineages": confirming, "backends": per_backend}
    return out


def deviations(verdicts: list[dict], fixtures, catalog, tools: list[str], backends: dict) -> list[dict]:
    """Every (backend, fixture, item) where the runtime verdict differs from the reviewed
    expectation, or the check errored. DESIGN §6.3 deviation catalogue fields."""
    expected = {(f.id, q): v for f in fixtures for q, v in f.expected.items()}
    out = []
    for r in verdicts:
        if r["tool"] not in tools:
            continue
        exp = expected.get((r["fixture_id"], r["cis_id"]))
        if exp is None or exp == r["verdict"]:
            continue
        b = backends[r["backend"]]
        out.append({
            "backend": r["backend"], "lineage": b["lineage"], "backend_version": b.get("version"),
            "fixture_id": r["fixture_id"], "cis_id": r["cis_id"],
            "apis": [f"{a['service']}:{a['api']}" for a in catalog[r["cis_id"]].get("apis", [])],
            "expected": exp, "observed": r["verdict"], "detail": r.get("_reason", ""),
        })
    return sorted(out, key=lambda d: (d["backend"], d["cis_id"], d["fixture_id"]))


def unverifiable(catalog, items: list[str], verdicts: list[dict], tools: list[str],
                 support: dict[str, dict]) -> dict:
    """Items the emulator run could not verify, with the reason."""
    implemented, not_exercised = {}, {}
    for t in tools:
        for q in items:
            rows = [r for r in verdicts if r["tool"] == t and r["cis_id"] == q]
            if not support[t][q]["supported"] and not support[t][q]["unsupported"] \
                    and not any(r["verdict"] == "error" for r in rows):
                not_exercised.setdefault(q, []).append(t)
                continue
            decided = [r for r in rows if r["verdict"] in DECIDED]
            reasons = []
            if not decided:
                reasons.append("no fixture reached a pass/fail runtime verdict")
            missing = support[t][q]["unsupported"]
            if missing:
                reasons.append("API without a value on this backend: " + ", ".join(missing))
            if reasons:
                implemented.setdefault(q, {})[t] = reasons
    others = {}
    for q in catalog.ids():
        if q in items:
            continue
        e = catalog[q]
        cls = set(e["class"])
        if not cls:
            why = "unclassified in the draft catalog"
        elif e["time_dependent"]:
            why = "time dependent: no backend can set creation or last-used dates (DESIGN §9.2)"
        elif "R" in cls and "E" not in cls:
            why = "class R: needs a real account or an API no accountless emulator offers"
        elif "E" not in cls:
            why = "not a runtime (E) item in the draft catalog"
        else:
            why = "runtime check not written yet (outside the v0.2 item set)"
        others[q] = why
    return {"implemented_items": implemented, "not_exercised": not_exercised, "catalog_items": others,
            "catalog_reason_counts": dict(sorted(Counter(others.values()).items()))}


# ------------------------------------------------------------------ orchestration

def _select(fixtures, spec) -> list:
    if spec in (None, "all"):
        return fixtures
    prefixes = list(spec)
    return [f for f in fixtures if any(f.id.startswith(p) for p in prefixes)]


def _runtime_inputs(exp_bytes: bytes, tools: list[str], backends: list, tofu: Path, fixture_ids: list[str]) -> dict:
    inputs = collect_inputs(exp_bytes, tools)
    inputs.update({
        "backends": [b.info() for b in backends],
        "emulators_lock": sha256_file(EMULATORS_LOCK),
        "uv_lock": sha256_file(ROOT / "uv.lock"),
        "tofu_sha256": sha256_file(tofu),
        "provider_lock": sha256_file(PROVIDER_DIR / ".terraform.lock.hcl"),
        "plans_lock": sha256_file(PLANS_LOCK),
        "fixture_ids": hashlib.sha256("\n".join(fixture_ids).encode()).hexdigest(),
    })
    return inputs


def _checkpoint_path(resume_dir: Path | None, backend_id: str, fixture_id: str) -> Path | None:
    if resume_dir is None:
        return None
    return resume_dir / backend_id / (fixture_id.replace("/", "__") + ".json")


def load_checkpoint(path: Path | None) -> dict | None:
    """A finished fixture of an interrupted run (`abt runtime run --resume`). Only fixtures
    that ran to the end are saved, so a resumed run redoes the one that was cut off."""
    if path is None or not path.is_file():
        return None
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def _save_checkpoint(path: Path | None, data: dict) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, sort_keys=True))
    tmp.replace(path)


def _run_worker(backend, fixtures, items: list[str], tofu: Path, *, seed: int, apply_timeout: float,
                deadline: float, log, resume_dir: Path | None = None) -> dict:
    """One emulator instance and its own egress gate; fixtures run one after another.
    With `resume_dir`, every finished fixture is saved there, and fixtures already saved
    by an earlier, interrupted run of the same run_id are taken from there."""
    tool = runtime_tool(backend.id)
    verdicts, observations, timing, deploy = [], {}, [], {}
    resumed = []
    todo = []
    for f in fixtures:
        cp = load_checkpoint(_checkpoint_path(resume_dir, backend.id, f.id))
        if cp is None:
            todo.append(f)
            continue
        resumed.append(cp)
    if resumed:
        log(f"  {backend.id}: {len(resumed)} fixture(s) taken from the checkpoint of an interrupted run")
    fixtures = todo
    t0 = time.monotonic()
    try:
        backend.start()
    except Exception as exc:  # noqa: BLE001 - recorded, the other backends still run
        reason = f"backend did not start: {exc.__class__.__name__}: {' '.join(str(exc).split())[:300]}"
        log(f"  {backend.id}: {reason}")
        for f in fixtures:
            deploy[f.id] = {"ok": False, "error": reason}
            for q in items:
                rec = record(f.id, q, tool, "error", backend=backend.id)
                rec["_reason"] = reason
                verdicts.append(rec)
        return {"verdicts": verdicts, "observations": {}, "timing": [], "deploy": deploy,
                "startup_s": time.monotonic() - t0, "egress_refused": [], "egress_forwarded_by_gate": 0,
                "info": backend.info(), "start_error": reason, "cleanup_failed": list(getattr(backend, "cleanup_failed", [])),
                "incomplete": [{"fixture_id": f.id, "reason": reason} for f in fixtures]}
    startup = time.monotonic() - t0
    for cp in resumed:
        verdicts.extend(cp["verdicts"])
        observations.update({(cp["fixture_id"], q): obs for q, obs in cp["observations"].items()})
        timing.append(cp["timing"])
        deploy[cp["fixture_id"]] = cp["deploy"]
    incomplete: list[dict] = []
    # Review IMPL-v0.2 m-09: sockets of the emulator container itself (Docker backends).
    egress = {"samples": 0, "external_peers": set(), "private_peers": set(), "sample_errors": set()}

    def sample_peers() -> None:
        sampler = getattr(backend, "peer_sample", None)
        got = sampler() if sampler else None
        if got is None:
            return
        egress["samples"] += 1
        egress["external_peers"].update(got.get("external", []))
        egress["private_peers"].update(got.get("private", []))
        egress["sample_errors"].update(got.get("errors", []))

    def not_run(rest, reason: str) -> None:
        for f in rest:
            deploy[f.id] = {"ok": False, "error": reason}
            incomplete.append({"fixture_id": f.id, "reason": reason})
            for q in items:
                rec = record(f.id, q, tool, "error", backend=backend.id)
                rec["_reason"] = reason
                verdicts.append(rec)

    try:
        with EgressGate(backend.endpoint) as gate:
            def factory(svc):
                return guard.client(svc, backend.endpoint, proxy=gate.url)

            for i, f in enumerate(fixtures):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    # Review IMPL-v0.2 m-06: keep what finished, mark the rest.
                    not_run(fixtures[i:], "not run: time cap reached")
                    log(f"  {backend.id}: time cap reached before {f.id}; {len(fixtures) - i} fixture(s) not run")
                    break
                t_reset = time.monotonic()
                try:
                    backend.reset()
                    backend.seed(seed)
                    t_apply = time.monotonic()
                    res = apply_fixture(f, tofu, backend.endpoint, gate.url,
                                        timeout=max(1.0, min(apply_timeout, deadline - t_apply)),
                                        workroot=WORK_DIR / "apply" / backend.id)
                except guard.GuardError:
                    raise
                except Exception as exc:  # noqa: BLE001 - review IMPL-v0.2 M-03: recorded, not fatal
                    reason = (f"fixture aborted: {exc.__class__.__name__}: "
                              f"{stable_text(' '.join(str(exc).split()))[:300]}")
                    log(f"  {backend.id} {f.id}: {reason}; this worker stops")
                    not_run([f], reason)
                    not_run(fixtures[i + 1:], f"not run: backend failed earlier on {f.id}")
                    break
                t_check = time.monotonic()
                error = stable_text(res.error) if res.error else None
                deploy[f.id] = {"ok": res.ok, "error": error}
                ctx = Ctx(factory)
                n_before, refused_before = len(verdicts), len(gate.refused)
                for q in items:
                    cr = run_check(q, ctx) if res.ok else None
                    rec = record(f.id, q, tool, cr.verdict if cr else "error",
                                 sorted({stable_text(x) for x in cr.resources}) if cr else (),
                                 backend=backend.id)
                    rec["_reason"] = stable_text(cr.reason) if cr else f"deploy failed: {error}"
                    verdicts.append(rec)
                    if cr:
                        observations[(f.id, q)] = [o.__dict__ for o in cr.observations]
                sample_peers()
                t_end = time.monotonic()
                timing.append({"fixture_id": f.id, "reset_s": round(t_apply - t_reset, 3),
                               "apply_s": round(t_check - t_apply, 3), "check_s": round(t_end - t_check, 3),
                               "deploy_ok": res.ok})
                if len(gate.refused) == refused_before:  # a fixture with refusals is redone on resume
                    _save_checkpoint(_checkpoint_path(resume_dir, backend.id, f.id), {
                        "fixture_id": f.id, "verdicts": verdicts[n_before:], "timing": timing[-1],
                        "deploy": deploy[f.id],
                        "observations": {q: obs for (x, q), obs in observations.items() if x == f.id}})
                log(f"  {backend.id} {f.id}: {'ok' if res.ok else 'DEPLOY FAILED'} "
                    f"apply {t_check - t_apply:.1f}s check {t_end - t_check:.1f}s")
            refused, forwarded = list(gate.refused), gate.forwarded
    finally:
        backend.stop()
    return {"verdicts": verdicts, "observations": observations, "timing": timing, "deploy": deploy,
            "startup_s": startup, "egress_refused": refused, "egress_forwarded_by_gate": forwarded,
            "info": backend.info(), "incomplete": incomplete, "cleanup_failed": list(getattr(backend, "cleanup_failed", [])),
            "container_egress": {k: (sorted(v) if isinstance(v, set) else v) for k, v in egress.items()}}


def run_backend(backend_id: str, fixtures, items: list[str], tofu: Path, *, seed: int, apply_timeout: float,
                deadline: float, workers: int = 1, log=print, resume_dir: Path | None = None) -> dict:
    """Run every fixture on `workers` independent instances of one backend.

    Each instance has its own state, reset before every fixture, so splitting the fixture
    list changes wall-clock time only. Results are merged and sorted, so they do not
    depend on the split.
    """
    from concurrent.futures import ThreadPoolExecutor

    workers = max(1, min(workers, len(fixtures)))
    chunks = [fixtures[i::workers] for i in range(workers)]
    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_run_worker, make_backend(backend_id), chunk, items, tofu, seed=seed,
                               apply_timeout=apply_timeout, deadline=deadline, log=log,
                               resume_dir=resume_dir) for chunk in chunks]
        parts = [fut.result() for fut in futures]
    wall = time.monotonic() - t0
    merged = {"tool": runtime_tool(backend_id), "verdicts": [], "observations": {}, "timing": [], "deploy": {},
              "egress_refused": [], "egress_forwarded_by_gate": 0, "info": parts[0]["info"],
              "incomplete": [], "cleanup_failed": []}
    for part in parts:
        merged["verdicts"] += part["verdicts"]
        merged["observations"].update(part["observations"])
        merged["timing"] += part["timing"]
        merged["deploy"].update(part["deploy"])
        merged["egress_refused"] += part["egress_refused"]
        merged["egress_forwarded_by_gate"] += part["egress_forwarded_by_gate"]
        merged["incomplete"] += part.get("incomplete", [])
        merged["cleanup_failed"] += part.get("cleanup_failed", [])
        ce = part.get("container_egress")
        if ce:
            m = merged.setdefault("container_egress", {"samples": 0, "external_peers": [], "private_peers": [],
                                                       "sample_errors": []})
            m["samples"] += ce["samples"]
            for k in ("external_peers", "private_peers", "sample_errors"):
                m[k] = sorted(set(m[k]) | set(ce[k]))
    merged["incomplete"].sort(key=lambda r: r["fixture_id"])
    merged["timing"].sort(key=lambda r: r["fixture_id"])
    merged["start_errors"] = sorted({p["start_error"] for p in parts if p.get("start_error")})
    merged["startup_s"] = round(max(p["startup_s"] for p in parts), 3)
    merged["workers"] = workers
    merged["wall_s"] = round(wall, 1)
    return merged


def timing_summary(per_backend: dict, planned_fixture_count: int) -> dict:
    out = {}
    for bid, r in per_backend.items():
        rows = r["timing"]
        n = len(rows)
        per = sum(x["reset_s"] + x["apply_s"] + x["check_s"] for x in rows) / n if n else 0.0
        out[bid] = {
            "fixtures": n, "startup_s": r["startup_s"], "workers": r.get("workers", 1),
            "wall_s": r.get("wall_s"),
            "mean_reset_s": round(sum(x["reset_s"] for x in rows) / n, 2) if n else None,
            "mean_apply_s": round(sum(x["apply_s"] for x in rows) / n, 2) if n else None,
            "mean_check_s": round(sum(x["check_s"] for x in rows) / n, 2) if n else None,
            "mean_per_fixture_s": round(per, 2),
            "max_apply_s": round(max((x["apply_s"] for x in rows), default=0.0), 2),
            "slowest": sorted(rows, key=lambda x: -x["apply_s"])[:3],
            "measured_total_s": round(r["startup_s"] + per * n, 1),
            "estimate_planned_total_s": round(r["startup_s"] + per * planned_fixture_count, 1),
            "estimate_planned_wall_s": round(r["startup_s"] + per * planned_fixture_count / r.get("workers", 1), 1),
            "planned_fixture_count": planned_fixture_count,
            "containers_not_removed": r.get("cleanup_failed", []),
        }
    return out


def run_runtime(path: Path, *, out_root: Path = RESULTS_DIR, backends: list[str] | None = None,
                only: list[str] | None = None, log=print, resume: bool = False,
                time_cap: float | None = None) -> Path:
    exp_bytes = path.read_bytes()
    exp = yaml.safe_load(exp_bytes)
    problems = verify_plans()
    if problems:
        raise RuntimeError("fixtures out of date:\n" + "\n".join(problems))
    tofu = find_tool("tofu")
    if tofu is None:
        raise RuntimeError("OpenTofu not fetched: run `abt tools fetch --with-tofu`")
    catalog = load_catalog()
    all_fixtures = load_fixtures()
    impacts = compute_impacts(catalog, all_fixtures)
    fixture_problems = [f"{fid}: {p}" for fid, imp in sorted(impacts.items()) for p in imp.problems]
    if fixture_problems:
        raise RuntimeError("fixture problems:\n" + "\n".join(fixture_problems))
    fixtures = _select(all_fixtures, only or exp.get("fixtures"))
    if not fixtures:
        raise RuntimeError("no fixtures selected")
    items = [q for q in catalog.ids() if catalog[q]["implemented"].get("runtime")]
    if set(items) != set(CHECKS):
        raise RuntimeError(f"catalog runtime items {sorted(items)} differ from checks {sorted(CHECKS)}")
    backend_ids = backends or list(exp["backends"])
    backend_objs = [make_backend(b) for b in backend_ids]  # for run identity only; workers start their own
    tools = ["ours-static"] + [runtime_tool(b) for b in backend_ids]

    inputs = _runtime_inputs(exp_bytes, tools, backend_objs, tofu, [f.id for f in fixtures])
    run_id = f"{exp['name']}-" + hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()[:12]
    outdir = out_root / run_id
    started = time.time()
    cap = time_cap if time_cap is not None else float(exp.get("time_cap_seconds", 1800))
    deadline = time.monotonic() + (cap if cap > 0 else 10 * 365 * 86400)
    # Checkpoints live outside results/ and are keyed by run_id: the same inputs resume,
    # any change of code, fixtures or emulator image starts a new run.
    resume_dir = WORK_DIR / "runtime-checkpoints" / run_id
    if not resume and resume_dir.exists():
        import shutil

        shutil.rmtree(resume_dir)
    log(f"run_id {run_id}; checkpoints in {resume_dir}" + (" (resuming)" if resume else ""))

    static = OpaRunner()
    verdicts = [r for f in fixtures for r in static.evaluate(f, items)]
    per_backend = {}
    wspec = exp.get("workers_per_backend", 1)
    from concurrent.futures import ThreadPoolExecutor

    # Backends run at the same time (each has its own instances, gates and work dirs);
    # their results are merged in the experiment's backend order.
    with ThreadPoolExecutor(max_workers=len(backend_objs)) as pool:
        futures = {}
        for b in backend_objs:
            workers = int(wspec.get(b.id, 1) if isinstance(wspec, dict) else wspec)
            log(f"backend {b.id}: {len(fixtures)} fixture(s), {workers} worker(s)")
            futures[b.id] = pool.submit(run_backend, b.id, fixtures, items, tofu, seed=int(exp["seed"]),
                                        apply_timeout=float(exp.get("apply_timeout_seconds", 600)),
                                        deadline=deadline, workers=workers, log=log, resume_dir=resume_dir)
        for b in backend_objs:
            per_backend[b.id] = futures[b.id].result()
            verdicts.extend(per_backend[b.id]["verdicts"])
    verdicts.sort(key=lambda r: (r["tool"], r["fixture_id"], r["cis_id"]))

    # Score only the selected fixtures (a sample run scores the sample).
    sel = {f.id for f in fixtures}
    sel_impacts = {k: v for k, v in impacts.items() if k in sel}
    support = {runtime_tool(bid): attribute_support(catalog, r["observations"], items)
               for bid, r in per_backend.items()}
    covered = {"ours-static": set(items),
               **{t: verifiable_on_backend(support[t], items) for t in support}}
    scores = score_all(exp=exp, run_id=run_id, tools=tools, catalog=catalog, fixtures=fixtures,
                       impacts=sel_impacts, verdicts=verdicts, covered=covered,
                       fixture_problems=[], errors={"ours-static": static.error_log} if static.error_log else {})
    binfo = {bid: r["info"] for bid, r in per_backend.items()}
    rt_tools = [runtime_tool(b) for b in backend_ids]
    seed, resamples = int(exp["seed"]), int(exp.get("bootstrap_resamples", 10000))
    scores["runtime"] = {
        "items": items,
        "Q_v_b": {t: sorted(covered[t]) for t in rt_tools},
        "accuracy_deployed": {
            runtime_tool(bid): deployed_accuracy(catalog, fixtures, sel_impacts, verdicts, runtime_tool(bid),
                                                 r["deploy"], covered=covered[runtime_tool(bid)],
                                                 seed=seed, resamples=resamples)
            for bid, r in per_backend.items()},
        "backends": binfo,
        "backend_start_errors": {bid: r["start_errors"] for bid, r in per_backend.items() if r.get("start_errors")},
        # Fixtures that did not run to the end (time cap, reset or apply crash). Non-empty means
        # the run is incomplete: results are kept, the CLI exits 2 and the report says so.
        "incomplete": {bid: r["incomplete"] for bid, r in per_backend.items() if r["incomplete"]},
        "deploy_success": {bid: {**ratio(sum(1 for d in r["deploy"].values() if d["ok"]), len(r["deploy"])),
                                 "failed": {fid: d["error"] for fid, d in sorted(r["deploy"].items()) if not d["ok"]}}
                           for bid, r in per_backend.items()},
        "attribute_support": support,
        "static_runtime_agreement": {t: agreement(verdicts, "ours-static", t, items) for t in rt_tools},
        "backend_agreement": [
            {**agreement(verdicts, a, b, items),
             "pair_kind": "shared-implementation" if binfo[a.split("@")[1]]["lineage"] == binfo[b.split("@")[1]]["lineage"]
             else "independent",
             "note": "shared-implementation agreement is not fidelity evidence (DESIGN §6.3)"}
            for i, a in enumerate(rt_tools) for b in rt_tools[i + 1:]
        ],
        "egress": {bid: {"refused": len(r["egress_refused"]), "refused_requests": r["egress_refused"]}
                   for bid, r in per_backend.items()},
        # Container-side sockets (Docker backends only). Private peers carry ephemeral
        # ports, so they go to manifest.json; external peers here should stay empty.
        "container_egress": {bid: {"samples": r["container_egress"]["samples"],
                                   "external_peers": r["container_egress"]["external_peers"]}
                             for bid, r in per_backend.items() if r.get("container_egress")},
        "unverifiable": unverifiable(catalog, items, verdicts, rt_tools, support),
        "e_judgments": e_judgments(fixtures, verdicts, rt_tools, binfo,
                                   {bid: r["deploy"] for bid, r in per_backend.items()}, covered, items),
        "fixtures_selected": len(fixtures),
        "fixtures_total": len(all_fixtures),
    }
    devs = deviations(verdicts, fixtures, catalog, rt_tools, binfo)
    from .runtime_report import render_runtime

    timing = timing_summary(per_backend, int(exp.get("planned_fixture_count", 350)))
    verdict_lines = "".join(
        json.dumps({"run_id": run_id, **{k: v for k, v in r.items() if k != "_reason"},
                    **({"reason": r["_reason"]} if "_reason" in r else {})}, sort_keys=True) + "\n"
        for r in verdicts)
    _write_outputs(outdir, {
        "verdicts.jsonl": verdict_lines,
        "scores.json": json.dumps(scores, indent=1, sort_keys=True) + "\n",
        "deviations.json": json.dumps(devs, indent=1, sort_keys=True) + "\n",
        "report.md": render_runtime(scores, devs),
    }, names=RUNTIME_OUTPUTS)
    (outdir / "timing.json").write_text(json.dumps(timing, indent=1, sort_keys=True) + "\n")
    (outdir / "timing.md").write_text(render_timing(timing))
    commit, dirty = _git_state()
    manifest = {
        "run_id": run_id, "inputs": inputs, "git_commit": commit, "git_dirty": dirty,
        "experiment_path": str(path), "started_unix": round(started, 3), "finished_unix": round(time.time(), 3),
        "host": {"system": platform.system(), "machine": platform.machine(), "python": platform.python_version()},
        "abt": __version__,
        "egress_forwarded_by_gate": {bid: r["egress_forwarded_by_gate"] for bid, r in per_backend.items()},
        # Container names are random, so they stay out of the compared files (review m-04).
        "containers_not_removed": {bid: r["cleanup_failed"] for bid, r in per_backend.items() if r["cleanup_failed"]},
        "container_peer_samples": {bid: r["container_egress"] for bid, r in per_backend.items()
                                   if r.get("container_egress")},
    }
    (outdir / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return outdir


def render_timing(timing: dict) -> str:
    lines = ["# Runtime timing (wall clock, this machine)", "",
             "Not part of the determinism check. DESIGN §7.4 estimate: mean per fixture × planned fixtures.", "",
             "| backend | fixtures | workers | wall s | startup s | mean reset s | mean apply s | mean check s "
             "| mean per fixture s | sum of fixture time s | planned fixtures | est. serial | est. wall with workers |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for bid, t in timing.items():
        est = t["estimate_planned_total_s"]
        wall = t["estimate_planned_wall_s"]
        lines.append(f"| {bid} | {t['fixtures']} | {t['workers']} | {t['wall_s']} | {t['startup_s']} | "
                     f"{t['mean_reset_s']} | {t['mean_apply_s']} | {t['mean_check_s']} | {t['mean_per_fixture_s']} | "
                     f"{t['measured_total_s']} | {t['planned_fixture_count']} | {est} s ({est / 3600:.1f} h) | "
                     f"{wall} s ({wall / 3600:.1f} h) |")
    for bid, t in timing.items():
        for c in t.get("containers_not_removed", []):
            lines.append(f"\n**container not removed** ({bid}): {c['name']}: {c['error']}. "
                         "Remove by hand: `docker rm -f $(docker ps -aq --filter label=abt.emulator=1)`")
    lines += ["", "Slowest applies:", ""]
    for bid, t in timing.items():
        for row in t["slowest"]:
            lines.append(f"- {bid} {row['fixture_id']}: apply {row['apply_s']} s")
    return "\n".join(lines) + "\n"
