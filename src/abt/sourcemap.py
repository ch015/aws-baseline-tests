"""Map plan resource addresses back to `file:line` in the user's directory (best effort).

Plan JSON carries no source positions. abt searches the `.tf` files for the block that
declares the resource. Inside a local module (`source = "./..."`) the search follows the
module call; inside a registry or git module it stops at the `module "x"` block in the
user's own code, which is the line a user would change.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

_IDX = re.compile(r"\[[^\]]*\]")


def _split(address: str) -> tuple[list[str], str, str, str]:
    """module names, mode, type, name for an address (instance keys dropped)."""
    parts = _IDX.sub("", address).split(".")
    modules = []
    while len(parts) >= 2 and parts[0] == "module":
        modules.append(parts[1])
        parts = parts[2:]
    mode = "data" if parts and parts[0] == "data" else "resource"
    if mode == "data":
        parts = parts[1:]
    return modules, mode, parts[0] if parts else "", parts[1] if len(parts) > 1 else ""


def _find(directory: Path, pattern: re.Pattern) -> tuple[Path, int] | None:
    for tf in sorted(directory.glob("*.tf")):
        try:
            for i, line in enumerate(tf.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if pattern.search(line):
                    return tf, i
        except OSError:
            continue
    return None


def _rel(path: Path, base: Path) -> str:
    """Relative to the scanned directory, with ../ for local modules outside it, so
    reports and SARIF carry no absolute home-directory paths."""
    return os.path.relpath(path.resolve(), base.resolve())


def locate(plan: dict, addresses: list[str], source_dir: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    root_cfg = (plan.get("configuration") or {}).get("root_module") or {}
    for address in addresses:
        modules, mode, rtype, name = _split(address)
        directory, cfg = source_dir, root_cfg
        hit = None
        for mod in modules:
            call = (cfg.get("module_calls") or {}).get(mod) or {}
            source = str(call.get("source", ""))
            if source.startswith(("./", "../")) and (directory / source).is_dir():
                directory, cfg = (directory / source).resolve(), call.get("module") or {}
                continue
            hit = _find(directory, re.compile(rf'^\s*module\s+"{re.escape(mod)}"\s*\{{'))
            break
        else:
            hit = _find(directory, re.compile(rf'^\s*{mode}\s+"{re.escape(rtype)}"\s+"{re.escape(name)}"'))
        if hit:
            out[address] = f"{_rel(hit[0], source_dir)}:{hit[1]}"
    return out
