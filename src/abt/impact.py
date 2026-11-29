"""Affected-item sets for mutants (DESIGN §5.3).

C(x): candidate items, computed automatically by diffing the mutant's planned resources
against its parent and matching the changes with each item's `iac_watch` list. A watch
with attr "*" matches only when a resource of that type is added or removed.
I(x): candidates the human-reviewed expected.yaml marks as `fail`.
"""

from __future__ import annotations

from dataclasses import dataclass

from .catalog import Catalog
from .fixtures import Fixture


def planned_resources(plan: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}

    def walk(module: dict) -> None:
        for res in module.get("resources", []):
            if res.get("mode") == "managed":
                out[res["address"]] = res
        for child in module.get("child_modules", []):
            walk(child)

    walk(plan.get("planned_values", {}).get("root_module", {}))
    return out


def changed_attributes(parent: dict, mutant: dict) -> dict[str, set[str]]:
    """type -> changed attribute names; '*' marks an added or removed resource."""
    a, b = planned_resources(parent), planned_resources(mutant)
    changes: dict[str, set[str]] = {}
    for addr in set(a) | set(b):
        ra, rb = a.get(addr), b.get(addr)
        rtype = (ra or rb)["type"]
        if ra is None or rb is None:
            changes.setdefault(rtype, set()).add("*")
            continue
        va, vb = ra.get("values", {}), rb.get("values", {})
        diff = {k for k in set(va) | set(vb) if va.get(k) != vb.get(k)}
        if diff:
            changes.setdefault(rtype, set()).update(diff)
    return changes


def candidates(catalog: Catalog, changes: dict[str, set[str]]) -> set[str]:
    out = set()
    for q in catalog.implemented_static():
        for watch in catalog[q]["iac_watch"]:
            changed = changes.get(watch["type"])
            if not changed:
                continue
            # attr "*" = the resource was added or removed; otherwise a named attribute changed.
            if "*" in changed or watch["attr"] in changed:
                out.add(q)
                break
    return out


@dataclass(frozen=True)
class Impact:
    fixture_id: str
    candidates: frozenset[str]
    affected: frozenset[str]
    problems: tuple[str, ...]

    @property
    def single(self) -> bool:
        return len(self.affected) == 1


def compute_impacts(catalog: Catalog, fixtures: list[Fixture]) -> dict[str, Impact]:
    by_id = {f.id: f for f in fixtures}
    out: dict[str, Impact] = {}
    for f in fixtures:
        if f.kind != "mutant":
            continue
        parent = by_id[f.parent_id]
        cand = candidates(catalog, changed_attributes(parent.plan, f.plan))
        affected = {q for q in cand if f.expected.get(q) == "fail"}
        problems = []
        unreviewed = sorted(cand - set(f.expected))
        if unreviewed:
            problems.append(f"candidate items without a reviewed expectation: {unreviewed}")
        unexplained = sorted(q for q, v in f.expected.items() if v == "fail" and q not in cand)
        if unexplained:
            problems.append(f"expected failures not explained by any change: {unexplained}")
        if not affected:
            problems.append("mutant affects no item")
        out[f.id] = Impact(f.id, frozenset(cand), frozenset(affected), tuple(problems))
    return out
