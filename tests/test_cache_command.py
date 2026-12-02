"""`abt cache info` / `abt cache clean` (review v0.3 m-05): a directory scan caches the AWS
provider (about 0.7 GB per version and platform) under the work directory. Users can see
the size and remove it without knowing the layout."""

import abt.paths as paths
from abt import cli


def _fill(tmp_path, monkeypatch):
    work, tools = tmp_path / "work", tmp_path / "tools"
    (work / "scan" / "plugin-cache" / "registry.opentofu.org").mkdir(parents=True)
    (work / "scan" / "plugin-cache" / "registry.opentofu.org" / "provider").write_bytes(b"x" * 3_000_000)
    (work / "runtime-checkpoints").mkdir()
    (work / "runtime-checkpoints" / "keep.json").write_text("{}")
    tools.mkdir()
    (tools / "opa").write_bytes(b"y" * 1_000_000)
    monkeypatch.setattr(paths, "WORK_DIR", work)
    monkeypatch.setattr(paths, "TOOLS_DIR", tools)
    return work, tools


def test_cache_info_reports_sizes(tmp_path, monkeypatch, capsys):
    _fill(tmp_path, monkeypatch)
    assert cli.main(["cache", "info"]) == 0
    out = capsys.readouterr().out
    assert "3.0 MB" in out and "1.0 MB" in out and "scan" in out


def test_cache_clean_removes_scan_work_only(tmp_path, monkeypatch):
    work, tools = _fill(tmp_path, monkeypatch)
    assert cli.main(["cache", "clean"]) == 0
    assert not (work / "scan").exists()
    assert (work / "runtime-checkpoints" / "keep.json").exists()  # research state is not scan cache
    assert (tools / "opa").exists()
    assert cli.main(["cache", "clean", "--tools"]) == 0
    assert not tools.exists()
