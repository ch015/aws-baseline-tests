"""m-06, m-07, m-08: the CIS phrase check must really run, see every file, and the
repository must not contain strings in real AWS access-key format."""

import hashlib
import re
import subprocess

import pytest

from abt import ngram
from abt.paths import ROOT


def test_repo_files_handles_paths_with_spaces(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "a b.md").write_text("text")
    (tmp_path / "plain.md").write_text("text")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    names = sorted(p.name for p in ngram.repo_files(tmp_path))
    assert names == ["a b.md", "plain.md"]


def test_no_real_format_access_keys_in_repository():
    pattern = re.compile("AK" + "IA" + "[0-9A-Z]{16}")   # split so this file does not match itself
    tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True,
                             check=True).stdout.decode().split("\0")
    hits = []
    for name in filter(None, tracked):
        path = ROOT / name
        if path.is_file() and path.suffix in {".py", ".md", ".yaml", ".yml", ".json", ".tf", ".rego", ".toml"}:
            if pattern.search(path.read_text(errors="ignore")):
                hits.append(name)
    assert hits == []


def test_prowler_reference_download_is_checksum_verified(tmp_path):
    src = tmp_path / "src.json"
    src.write_text('{"Requirements": []}')
    good = hashlib.sha256(src.read_bytes()).hexdigest()
    dest = tmp_path / "ref" / "cis.json"
    with pytest.raises(RuntimeError, match="sha256"):
        ngram.fetch_prowler_reference(dest, url=src.as_uri(), sha256="0" * 64)
    assert not dest.exists()
    assert ngram.fetch_prowler_reference(dest, url=src.as_uri(), sha256=good) == dest
    assert dest.read_text() == src.read_text()


def test_no_development_machine_paths_in_tracked_files():
    """Review v0.3 m-08: published files name no directory of the machine they were made on
    (home directories, per-user temporary directories)."""
    root = ROOT
    files = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True).stdout.split(b"\0")
    pattern = re.compile(rb"/Users/[A-Za-z0-9_.-]+|/home/[a-z][a-z0-9_-]*/|/private/tmp/|/private/var/folders/"
                         rb"|claude-\d{3}")
    hits = []
    for name in filter(None, files):
        path = root / name.decode()
        if path.name == "test_hygiene.py" or not path.is_file():
            continue
        for m in pattern.finditer(path.read_bytes()):
            hits.append(f"{name.decode()}: {m.group().decode(errors='replace')}")
    assert hits == []
