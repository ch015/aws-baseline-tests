import hashlib

import pytest

from abt import guard, tools


def test_isolated_env_drops_real_credentials(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "NOT-A-KEY-inherited-value")
    monkeypatch.setenv("AWS_PROFILE", "prod")
    env = guard.isolated_env()
    assert env["AWS_ACCESS_KEY_ID"] == guard.FAKE_ACCESS_KEY
    assert "AWS_PROFILE" not in env
    assert env["AWS_SHARED_CREDENTIALS_FILE"] == env["AWS_CONFIG_FILE"]
    assert env["AWS_ENDPOINT_URL"].startswith("http://127.0.0.1:")


@pytest.mark.parametrize("url", ["https://iam.amazonaws.com", "https://s3.us-east-1.amazonaws.com"])
def test_public_endpoint_is_refused(url):
    with pytest.raises(guard.GuardError):
        guard.isolated_env({"AWS_ENDPOINT_URL_S3": url})


def test_fetch_refuses_checksum_mismatch(tmp_path, monkeypatch):
    payload = tmp_path / "payload"
    payload.write_bytes(b"not the pinned binary")
    lock = {"fake": {"kind": "binary", "platforms": {tools.platform_key(): {
        "url": payload.as_uri(), "sha256": "0" * 64}}}}
    monkeypatch.setattr(tools, "load_lock", lambda: lock)
    monkeypatch.setattr(tools, "TOOLS_DIR", tmp_path / "tools")
    with pytest.raises(tools.ChecksumError):
        tools.fetch("fake")
    assert not (tmp_path / "tools" / "fake").exists()


def test_fetch_accepts_matching_checksum(tmp_path, monkeypatch):
    payload = tmp_path / "payload"
    payload.write_bytes(b"#!/bin/sh\necho ok\n")
    digest = hashlib.sha256(payload.read_bytes()).hexdigest()
    lock = {"fake": {"kind": "binary", "platforms": {tools.platform_key(): {
        "url": payload.as_uri(), "sha256": digest}}}}
    monkeypatch.setattr(tools, "load_lock", lambda: lock)
    monkeypatch.setattr(tools, "TOOLS_DIR", tmp_path / "tools")
    path = tools.fetch("fake")
    assert path.read_bytes() == payload.read_bytes()
