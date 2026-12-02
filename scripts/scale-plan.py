"""Make a large plan JSON from a real one, for throughput measurements (v0.3).

    uv run python scripts/scale-plan.py <plan.json> <copies> <out.json>

The root module of the input becomes one child module, copied `copies` times as
module.copy<N> (planned values, resource changes and configuration). Every copy keeps
the original values, so verdicts per copy equal those of the original. The output is a
scaled copy of a real plan, not a real plan of that size.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path


def _prefix(module: dict, pre: str) -> dict:
    m = copy.deepcopy(module)
    m["address"] = pre + (("." + m["address"]) if m.get("address") else "")
    for r in m.get("resources", []) or []:
        r["address"] = f"{pre}.{r['address']}"
    m["child_modules"] = [_prefix_child(c, pre) for c in m.get("child_modules", []) or []]
    return m


def _prefix_child(child: dict, pre: str) -> dict:
    c = copy.deepcopy(child)
    c["address"] = f"{pre}.{c['address']}"
    for r in c.get("resources", []) or []:
        r["address"] = f"{pre}.{r['address']}"
    c["child_modules"] = [_prefix_child(g, pre) for g in c.get("child_modules", []) or []]
    return c


def main() -> int:
    src, copies, out = Path(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3])
    plan = json.loads(src.read_text())
    root = plan["planned_values"]["root_module"]
    cfg_root = plan["configuration"]["root_module"]
    children, calls, changes = [], {}, []
    for i in range(copies):
        pre = f"module.copy{i}"
        children.append(_prefix({"resources": root.get("resources", []),
                                 "child_modules": root.get("child_modules", [])}, pre))
        calls[f"copy{i}"] = {"source": "./copy", "module": cfg_root}
        for rc in plan.get("resource_changes", []):
            rc2 = copy.deepcopy(rc)
            rc2["address"] = f"{pre}.{rc['address']}"
            changes.append(rc2)
    scaled = {k: v for k, v in plan.items() if k not in ("planned_values", "resource_changes", "configuration",
                                                         "prior_state", "relevant_attributes")}
    scaled["planned_values"] = {"root_module": {"child_modules": children}}
    scaled["resource_changes"] = changes
    scaled["configuration"] = {"provider_config": plan["configuration"].get("provider_config", {}),
                               "root_module": {"module_calls": calls}}
    out.write_text(json.dumps(scaled))
    n = sum(1 for _ in changes)
    print(f"{out}: {copies} copies, {n} resource changes, {out.stat().st_size / 2**20:.1f} MiB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
