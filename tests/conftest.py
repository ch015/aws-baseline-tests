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
