import shutil

import pytest

from abt.tools import find_tool


@pytest.fixture(scope="session")
def opa_path():
    path = find_tool("opa")
    if path is None:
        pytest.skip("OPA not fetched; run `uv run abt tools fetch`")
    return path


@pytest.fixture(scope="session")
def checkov_available():
    if shutil.which("checkov") is None:
        pytest.skip("optional checkov extra not installed (`uv sync --extra checkov`)")
    return True


@pytest.fixture(scope="session")
def tofu_ready():
    """Pinned OpenTofu and an already cached AWS provider. Tests never download."""
    from abt.paths import WORK_DIR

    path = find_tool("tofu")
    if path is None:
        pytest.skip("OpenTofu not fetched; run `uv run abt tools fetch --with-tofu`")
    cached = WORK_DIR / "plugin-cache" / "registry.opentofu.org" / "hashicorp" / "aws" / "6.74.0"
    if not cached.is_dir():
        pytest.skip("AWS provider not cached; run `uv run abt runtime prepare` once (network)")
    return path
