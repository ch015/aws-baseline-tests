"""Metrics from DESIGN §6.1, §6.2 and §6.6, computed from verdict records."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .catalog import Catalog
from .fixtures import Fixture
from .impact import Impact

STATIC_CLASSES = {"S-state", "S-decl"}
VERIFIABLE_CLASSES = {"S-state", "S-decl", "E", "E-inproc"}
MIN_NEG, MIN_POS = 3, 2


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4))


def ratio(k: int, n: int) -> dict:
    return {"k": k, "n": n, "value": round(k / n, 4) if n else None, "wilson95": wilson(k, n)}


def coverage(catalog: Catalog) -> dict:
    """Catalog-level coverage from draft classes. E is not yet measured (v0.2), so the
    v0.1 RAC counts S-state only; this is stated in the report."""
    ids = catalog.ids()
    def cls(q):
        return set(catalog[q]["class"])
    out = {}
    for label, subset in (("all", ids), ("excluding_time_dependent",
                                         [q for q in ids if not catalog[q]["time_dependent"]])):
        n = len(subset)
        out[label] = {
            "items": n,
            "unclassified": sum(1 for q in subset if not cls(q)),
            "declarative_coverage": ratio(sum(1 for q in subset if cls(q) & STATIC_CLASSES), n),
            "rac_strict_v01_static_only": ratio(sum(1 for q in subset if "S-state" in cls(q)), n),
            "automatable_coverage_draft": ratio(
                sum(1 for q in subset if cls(q) & (VERIFIABLE_CLASSES | {"R"})), n),
            "implemented_static": ratio(
                sum(1 for q in subset if catalog[q]["implemented"]["static"]), n),
        }
    return out


@dataclass
class ItemSets:
    negatives: dict[str, list[str]]  # q -> single-violation mutants (N_q)
    positives: dict[str, list[str]]  # q -> compliant fixtures expecting pass (P_q)
    multi: list[str]                 # mutants with |I(x)| > 1


def item_sets(catalog: Catalog, fixtures: list[Fixture], impacts: dict[str, Impact]) -> ItemSets:
    neg: dict[str, list[str]] = {q: [] for q in catalog.implemented_static()}
    pos: dict[str, list[str]] = {q: [] for q in catalog.implemented_static()}
    multi = []
    for f in fixtures:
        if f.kind == "mutant":
            imp = impacts[f.id]
            if imp.single:
                (q,) = imp.affected
                neg.setdefault(q, []).append(f.id)
            elif len(imp.affected) > 1:
                multi.append(f.id)
        else:
            for q, v in f.expected.items():
                if v == "pass" and q in pos:
                    pos[q].append(f.id)
    return ItemSets(neg, pos, sorted(multi))


def in_qv(catalog: Catalog, q: str, sets: ItemSets) -> bool:
    return bool(set(catalog[q]["class"]) & VERIFIABLE_CLASSES) and \
        len(sets.negatives.get(q, [])) >= MIN_NEG and len(sets.positives.get(q, [])) >= MIN_POS


def accuracy(catalog: Catalog, sets: ItemSets, verdicts: list[dict], tool: str,
             *, seed: int, resamples: int) -> dict:
    v = {(r["fixture_id"], r["cis_id"]): r["verdict"] for r in verdicts if r["tool"] == tool}
    per_item = {}
    qv = [q for q in catalog.implemented_static() if in_qv(catalog, q, sets)]
    for q in catalog.implemented_static():
        neg, pos = sets.negatives.get(q, []), sets.positives.get(q, [])
        nv = [v[(x, q)] for x in neg]
        pv = [v[(x, q)] for x in pos]
        abstain = sum(1 for x in nv + pv if x in ("na", "error"))
        per_item[q] = {
            "in_Q_v": q in qv,
            "N": len(neg), "P": len(pos),
            "VDR": ratio(nv.count("fail"), len(nv)),
            "VDR_error_as_fail": ratio(sum(1 for x in nv if x in ("fail", "error")), len(nv)),
            "FPR": ratio(pv.count("fail"), len(pv)),
            "Abstain": ratio(abstain, len(nv) + len(pv)),
            "missed": sorted(x for x in neg if v[(x, q)] != "fail"),
            "false_positives": sorted(x for x in pos if v[(x, q)] == "fail"),
        }
    vc_k = sum(1 for q in qv if per_item[q]["VDR"]["value"] == 1 and per_item[q]["FPR"]["value"] == 0)
    vdrs = [per_item[q]["VDR"]["value"] for q in qv]
    return {
        "tool": tool,
        "Q_v": qv,
        "VC": ratio(vc_k, len(qv)),
        "macro_VDR": macro_with_bootstrap(vdrs, seed=seed, resamples=resamples),
        "macro_FPR": macro_with_bootstrap([per_item[q]["FPR"]["value"] for q in qv],
                                          seed=seed + 1, resamples=resamples),
        "items": per_item,
    }


def macro_with_bootstrap(values: list[float], *, seed: int, resamples: int) -> dict:
    """Mean over items with an item-cluster bootstrap percentile interval (DESIGN §6.6)."""
    if not values:
        return {"value": None, "bootstrap95": None, "items": 0}
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(rng.choice(values) for _ in range(n)) / n for _ in range(resamples))
    lo, hi = means[int(0.025 * (resamples - 1))], means[int(0.975 * (resamples - 1))]
    return {"value": round(sum(values) / n, 4), "bootstrap95": (round(lo, 4), round(hi, 4)), "items": n}
