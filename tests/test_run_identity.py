"""B-01 / m-10: run_id must identify every input that can change a result."""

import hashlib
import json

import pytest

from abt import tools
from abt.run import run_experiment
from abt.paths import ROOT
from helpers import repo_copy, run_and_manifest


@pytest.fixture
def repo(tmp_path, opa_path):
    return repo_copy(tmp_path)


def _edit(path, old, new):
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))


def test_run_id_changes_when_an_expectation_changes(repo):
    before = run_and_manifest(repo)["run_id"]
    _edit(repo / "fixtures/efs/equiv-cmk/expected.yaml", "description: ", "description: edited. ")
    assert run_and_manifest(repo)["run_id"] != before


def test_run_id_changes_when_a_tool_map_changes(repo):
    before = run_and_manifest(repo)["run_id"]
    _edit(repo / "specs/tool-maps/checkov.yaml", "written_on:", "# edited\nwritten_on:")
    assert run_and_manifest(repo)["run_id"] != before


def test_manifest_records_code_and_executed_binary(repo, opa_path):
    inputs = run_and_manifest(repo)["inputs"]
    for key in ("expected", "tool_maps", "code", "opa_sha256", "python"):
        assert key in inputs, key
    assert inputs["opa_sha256"] == hashlib.sha256(opa_path.read_bytes()).hexdigest()


def test_find_tool_rejects_a_binary_that_does_not_match_the_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "TOOLS_DIR", tmp_path)
    pinned = tools.load_lock()["opa"]["platforms"][tools.platform_key()]["sha256"]
    (tmp_path / "opa").write_bytes(b"tampered")
    (tmp_path / "opa.sha256").write_text(pinned + "\n")
    with pytest.raises(tools.ChecksumError):
        tools.find_tool("opa")


def test_existing_run_directory_with_other_content_is_not_overwritten(opa_path, tmp_path):
    exp = ROOT / "experiments" / "v0.1-static.yaml"
    out = run_experiment(exp, out_root=tmp_path)
    scores = out / "scores.json"
    data = json.loads(scores.read_text())
    data["tampered"] = True
    scores.write_text(json.dumps(data))
    with pytest.raises(RuntimeError, match="already exists"):
        run_experiment(exp, out_root=tmp_path)


def test_find_tool_checks_extracted_binary_of_zipped_tools(tmp_path, monkeypatch):
    """Zipped tools pin the archive hash for download and the extracted binary hash for use."""
    binary = b"#!/bin/sh\necho tofu\n"
    lock = {"tofu": {"kind": "zip", "member": "tofu", "platforms": {tools.platform_key(): {
        "url": "unused", "sha256": "a" * 64, "binary_sha256": hashlib.sha256(binary).hexdigest()}}}}
    monkeypatch.setattr(tools, "load_lock", lambda: lock)
    monkeypatch.setattr(tools, "TOOLS_DIR", tmp_path)
    (tmp_path / "tofu").write_bytes(binary)
    assert tools.find_tool("tofu") == tmp_path / "tofu"
    (tmp_path / "tofu").write_bytes(b"other")
    with pytest.raises(tools.ChecksumError):
        tools.find_tool("tofu")
