"""Download pinned external binaries and verify their SHA-256 before use.

This is the only module in the default path that touches the network, and it is
only used by `abt tools fetch`. Tests never call it.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import stat
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from .paths import ROOT, TOOLS_DIR


class ChecksumError(RuntimeError):
    pass


def load_lock() -> dict:
    with open(ROOT / "tools.lock.json", encoding="utf-8") as fh:
        return json.load(fh)


def platform_key() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = {"x86_64": "amd64", "amd64": "amd64", "arm64": "arm64", "aarch64": "arm64"}.get(machine)
    if system not in ("darwin", "linux") or arch is None:
        raise RuntimeError(f"unsupported platform: {system}/{machine}")
    return f"{system}_{arch}"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tool_path(name: str) -> Path:
    return TOOLS_DIR / name


_VERIFIED: dict[Path, tuple[float, int]] = {}


def find_tool(name: str) -> Path | None:
    """Return the fetched binary, or None if it was never fetched.

    The binary's SHA-256 is checked against tools.lock.json before it is returned
    (once per process per file state). A mismatch raises ChecksumError.
    """
    path = tool_path(name)
    if not path.is_file():
        return None
    entry = load_lock()[name]["platforms"][platform_key()]
    expected = entry.get("binary_sha256", entry["sha256"])
    st = path.stat()
    if _VERIFIED.get(path) != (st.st_mtime, st.st_size):
        actual = sha256_file(path)
        if actual != expected:
            raise ChecksumError(
                f"{path}: sha256 {actual} does not match tools.lock.json ({expected}); "
                "run `abt tools fetch` again"
            )
        _VERIFIED[path] = (st.st_mtime, st.st_size)
    return path


def fetch(name: str, *, timeout: float = 300.0) -> Path:
    lock = load_lock()[name]
    entry = lock["platforms"][platform_key()]
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    target = tool_path(name)
    marker = TOOLS_DIR / f"{name}.sha256"
    if target.is_file() and marker.is_file() and marker.read_text().strip() == entry["sha256"]:
        return target
    with tempfile.TemporaryDirectory(dir=TOOLS_DIR) as tmp:
        download = Path(tmp) / "download"
        with urllib.request.urlopen(entry["url"], timeout=timeout) as resp, open(download, "wb") as out:
            shutil.copyfileobj(resp, out)
        actual = sha256_file(download)
        if actual != entry["sha256"]:
            raise ChecksumError(f"{name}: sha256 mismatch: expected {entry['sha256']}, got {actual}")
        if lock["kind"] == "zip":
            with zipfile.ZipFile(download) as zf:
                with zf.open(lock["member"]) as src, open(Path(tmp) / "bin", "wb") as dst:
                    shutil.copyfileobj(src, dst)
            binary = Path(tmp) / "bin"
        else:
            binary = download
        if "binary_sha256" in entry and sha256_file(binary) != entry["binary_sha256"]:
            raise ChecksumError(f"{name}: extracted binary does not match binary_sha256")
        binary.chmod(binary.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        os.replace(binary, target)
    marker.write_text(entry["sha256"] + "\n")
    return target
