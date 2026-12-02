"""Where abt finds its data and keeps its work files.

Two layouts:
- Repository checkout (research use, `uv run abt ...` from the clone): data, fetched tools,
  work files and results all live in the repository (`.tools/`, `.work/`, `results/`).
- Installed tool (`uv tool install ...`): policies, specs and lock files ship inside the
  package (`abt/_data/`); fetched tools and work files go to a per-user cache
  (`$ABT_HOME`, else `$XDG_CACHE_HOME/abt`, else `~/.cache/abt`). The research commands
  that need fixtures (`abt run`, `abt runtime run`, `abt fixtures ...`) need a checkout.
"""

from __future__ import annotations

import os
from pathlib import Path

PACKAGE_DATA = Path(__file__).resolve().parent / "_data"


def _is_repo(path: Path) -> bool:
    return (path / "tools.lock.json").is_file() and (path / "specs").is_dir() and (path / "fixtures").is_dir()


def find_repo() -> Path | None:
    env = os.environ.get("ABT_ROOT")
    if env:
        return Path(env).resolve()
    here = Path(__file__).resolve()
    for parent in [Path.cwd(), *here.parents]:
        if _is_repo(parent):
            return parent
    return None


def user_cache() -> Path:
    if os.environ.get("ABT_HOME"):
        return Path(os.environ["ABT_HOME"]).expanduser().resolve()
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base).expanduser().resolve() / "abt"


REPO = find_repo()
INSTALLED = REPO is None
if REPO is not None:
    ROOT = REPO
    TOOLS_DIR = ROOT / ".tools"
    WORK_DIR = ROOT / ".work"
    RESULTS_DIR = ROOT / "results"
else:
    if not (PACKAGE_DATA / "tools.lock.json").is_file():
        raise RuntimeError(f"abt data files missing from the installed package ({PACKAGE_DATA}); reinstall abt")
    ROOT = PACKAGE_DATA
    TOOLS_DIR = user_cache() / "tools"
    WORK_DIR = user_cache() / "work"
    RESULTS_DIR = Path.cwd() / "results"
SPECS_DIR = ROOT / "specs"
POLICIES_DIR = ROOT / "policies"
FIXTURES_DIR = ROOT / "fixtures"


def need_repo(what: str) -> None:
    """Research commands need the repository's fixtures and experiments."""
    if INSTALLED:
        raise RuntimeError(f"{what} needs a clone of the repository (fixtures and experiments are not "
                           "installed with the tool); run it from the clone with `uv run abt ...`")
