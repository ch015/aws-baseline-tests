"""Metrics from DESIGN §6.1, §6.2 and §6.6, computed from verdict records.

Verdict rule (DESIGN §6.2, fixed): VDR and FPR count only `fail` in the numerator;
`na` and `error` stay in the denominator and are reported as Abstain. Sensitivity
variants count `error` as `fail`. Items with |N_q| < 3 or |P_q| < 2 leave Q_v.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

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


def weighted(weights: list[float], n: int) -> dict:
    total = sum(weights)
    return {"weighted_k": total, "n": n, "value": round(total / n, 4) if n else None}


# ---------------------------------------------------------------- coverage (§6.1)

def _coverage_block(catalog: Catalog, subset: list[str]) -> dict:
    def cls(q):
        return set(catalog[q]["class"])

    def w(q):  # partial items count 0.5 in the weighted variant (DESIGN §6.1)
        return 0.5 if catalog[q].get("partial") else 1.0

    n = len(subset)
    s_state = [q for q in subset if "S-state" in cls(q)]
    return {
        "items": n,
        "unclassified": sum(1 for q in subset if not cls(q)),
        "declarative_coverage": ratio(sum(1 for q in subset if cls(q) & STATIC_CLASSES), n),
        "rac_strict_v01_static_only": ratio(len(s_state), n),
        "rac_strict_v01_static_only_partial_weighted": weighted([w(q) for q in s_state], n),
        "automatable_coverage_draft": ratio(
            sum(1 for q in subset if cls(q) & (VERIFIABLE_CLASSES | {"R"})), n),
        "implemented_static": ratio(sum(1 for q in subset if catalog[q]["implemented"]["static"]), n),
    }


def coverage(catalog: Catalog) -> dict:
    """Catalog-level coverage from draft classes. E is not measured until v0.2, so the
    v0.1 RAC counts S-state only; the report says so."""
    ids = catalog.ids()
    out = {}
    for label, subset in (("all", ids), ("excluding_time_dependent",
                                         [q for q in ids if not catalog[q]["time_dependent"]])):
        block = _coverage_block(catalog, subset)
        sections = sorted({catalog[q]["section"] for q in subset})
        levels = sorted({catalog[q]["profile"] for q in subset})
        block["by_section"] = {str(s): _coverage_block(catalog, [q for q in subset if catalog[q]["section"] == s])
                               for s in sections}
        block["by_level"] = {lv: _coverage_block(catalog, [q for q in subset if catalog[q]["profile"] == lv])
                             for lv in levels}
        out[label] = block
    return out


# ---------------------------------------------------------------- accuracy (§6.2)

@dataclass
class ItemSets:
    negatives: dict[str, list[str]]  # q -> single-violation mutants (N_q)
    positives: dict[str, list[str]]  # q -> compliant fixtures expecting pass (P_q)
    multi: list[str]                 # mutants with |I(x)| > 1
    multi_affected: dict[str, list[str]] = field(default_factory=dict)


def item_sets(catalog: Catalog, fixtures: list[Fixture], impacts: dict[str, Impact]) -> ItemSets:
    neg: dict[str, list[str]] = {q: [] for q in catalog.implemented_static()}
    pos: dict[str, list[str]] = {q: [] for q in catalog.implemented_static()}
    multi, multi_affected = [], {}
    for f in fixtures:
        if f.kind == "mutant":
            imp = impacts[f.id]
            if imp.single:
                (q,) = imp.affected
                neg.setdefault(q, []).append(f.id)
            elif len(imp.affected) > 1:
                multi.append(f.id)
                multi_affected[f.id] = sorted(imp.affected)
        else:
            for q, v in f.expected.items():
                if v == "pass" and q in pos:
                    pos[q].append(f.id)
    return ItemSets(neg, pos, sorted(multi), multi_affected)


def meets_minimum(catalog: Catalog, q: str, sets: ItemSets) -> bool:
    return bool(set(catalog[q]["class"]) & VERIFIABLE_CLASSES) and \
        len(sets.negatives.get(q, [])) >= MIN_NEG and len(sets.positives.get(q, [])) >= MIN_POS


def accuracy(catalog: Catalog, sets: ItemSets, verdicts: list[dict], tool: str, *, seed: int,
             resamples: int, covered: set[str] | None = None) -> dict:
    """`covered`: items the tool has at least one check for (None = all). Items it does not
    cover are listed as not_covered and kept out of its Q_v (review M-01)."""
    v = {(r["fixture_id"], r["cis_id"]): r["verdict"] for r in verdicts if r["tool"] == tool}
    items = catalog.implemented_static()
    covered = set(items) if covered is None else set(covered)
    per_item = {}
    for q in items:
        neg, pos = sets.negatives.get(q, []), sets.positives.get(q, [])
        nv = [v[(x, q)] for x in neg]
        pv = [v[(x, q)] for x in pos]
        per_item[q] = {
            "covered": q in covered,
            "N": len(neg), "P": len(pos),
            "VDR": ratio(nv.count("fail"), len(nv)),
            "VDR_error_as_fail": ratio(sum(1 for x in nv if x in ("fail", "error")), len(nv)),
            "FPR": ratio(pv.count("fail"), len(pv)),
            "FPR_error_as_fail": ratio(sum(1 for x in pv if x in ("fail", "error")), len(pv)),
            "Abstain": ratio(sum(1 for x in nv + pv if x in ("na", "error")), len(nv) + len(pv)),
            "missed": sorted(x for x in neg if v[(x, q)] != "fail"),
            "false_positives": sorted(x for x in pos if v[(x, q)] == "fail"),
        }
    eligible = [q for q in items if meets_minimum(catalog, q, sets)]
    qv = [q for q in eligible if q in covered]
    vc = sum(1 for q in qv if per_item[q]["VDR"]["value"] == 1 and per_item[q]["FPR"]["value"] == 0)
    vc09 = sum(1 for q in qv if per_item[q]["VDR"]["value"] >= 0.9 and per_item[q]["FPR"]["value"] <= 0.1)
    vdr_multi = {}
    for x, affected in sorted(sets.multi_affected.items()):
        for q in affected:
            vdr_multi.setdefault(q, []).append(v.get((x, q)) == "fail")
    return {
        "tool": tool,
        "Q_v": qv,
        "not_covered": sorted(q for q in eligible if q not in covered),
        "excluded_min_counts": sorted(q for q in items if q not in eligible),
        "VC": ratio(vc, len(qv)),
        "VC_0.9": ratio(vc09, len(qv)),
        "macro_VDR": macro_with_bootstrap([per_item[q]["VDR"]["value"] for q in qv],
                                          seed=seed, resamples=resamples),
        "macro_FPR": macro_with_bootstrap([per_item[q]["FPR"]["value"] for q in qv],
                                          seed=seed + 1, resamples=resamples),
        "micro_VDR": ratio(sum(per_item[q]["VDR"]["k"] for q in qv), sum(per_item[q]["VDR"]["n"] for q in qv)),
        "micro_FPR": ratio(sum(per_item[q]["FPR"]["k"] for q in qv), sum(per_item[q]["FPR"]["n"] for q in qv)),
        "VDR_multi": {q: ratio(sum(hits), len(hits)) for q, hits in sorted(vdr_multi.items())},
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


# ---------------------------------------------------------------- comparisons (§6.6)

def sign_test(diffs: list[float]) -> dict:
    """Exact two-sided sign test on paired item differences; ties are dropped."""
    pos = sum(1 for d in diffs if d > 0)
    neg = sum(1 for d in diffs if d < 0)
    n = pos + neg
    if n == 0:
        p = 1.0
    else:
        tail = sum(math.comb(n, k) for k in range(0, min(pos, neg) + 1)) / 2 ** n
        p = min(1.0, 2 * tail)
    return {"positive": pos, "negative": neg, "ties": len(diffs) - n, "p_two_sided": round(p, 6)}


def holm(pvalues: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, in the input order."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adjusted[i] = round(running, 6)
    return adjusted


def compare_tools(a: dict, b: dict, *, seed: int, resamples: int) -> dict:
    """Paired item-level VDR difference a - b on the items both tools are scored on."""
    common = [q for q in a["Q_v"] if q in set(b["Q_v"])]
    diffs = [a["items"][q]["VDR"]["value"] - b["items"][q]["VDR"]["value"] for q in common]
    return {
        "tools": [a["tool"], b["tool"]],
        "items": common,
        "VDR_diff": macro_with_bootstrap(diffs, seed=seed, resamples=resamples),
        "sign_test": sign_test(diffs),
    }


def score_all(*, exp: dict, run_id: str, tools: list[str], catalog: Catalog, fixtures: list[Fixture],
              impacts: dict[str, Impact], verdicts: list[dict], covered: dict[str, set[str]],
              fixture_problems: list[str], errors: dict) -> dict:
    sets = item_sets(catalog, fixtures, impacts)
    seed, resamples = int(exp["seed"]), int(exp.get("bootstrap_resamples", 10000))
    acc = {t: accuracy(catalog, sets, verdicts, t, seed=seed, resamples=resamples, covered=covered[t])
           for t in tools}
    # Common set: items every tool is scored on (the main cross-tool comparison).
    common = [q for q in catalog.implemented_static() if all(q in acc[t]["Q_v"] for t in tools)]
    common_acc = {t: accuracy(catalog, sets, verdicts, t, seed=seed, resamples=resamples,
                              covered=set(common)) for t in tools}
    reference = "ours-static" if "ours-static" in tools else tools[0]
    comparisons = [compare_tools(acc[reference], acc[t], seed=seed + 2, resamples=resamples)
                   for t in tools if t != reference]
    for c, p in zip(comparisons, holm([c["sign_test"]["p_two_sided"] for c in comparisons])):
        c["sign_test"]["p_holm"] = p
    return {
        "experiment": exp["name"],
        "run_id": run_id,
        "cis_version": exp["cis_version"],
        "tools": tools,
        "bootstrap_resamples": resamples,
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
        "accuracy": acc,
        "common_Q_v": common,
        "accuracy_common": common_acc,
        "comparisons": comparisons,
    }
