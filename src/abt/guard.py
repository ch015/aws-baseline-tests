"""Credential isolation for every subprocess abt starts (DESIGN §11-3).

Subprocesses get a whitelisted environment: no inherited AWS credentials or
config files, fake credentials, and AWS endpoints pointed at a closed local
port. A real AWS endpoint in the environment aborts the run.
"""

from __future__ import annotations

import os
import re

# Port 9 (discard) on loopback: any accidental AWS call fails fast and stays local.
UNREACHABLE_ENDPOINT = "http://127.0.0.1:9"
FAKE_ACCESS_KEY = "ABTFAKEACCESSKEY0000"  # not a real key format accepted by AWS
FAKE_SECRET_KEY = "abt-fake-secret-not-a-credential"

_PUBLIC_AWS = re.compile(r"amazonaws\.com|\.aws\.amazon\.com|amazonaws\.com\.cn", re.I)
_PASSTHROUGH = ("PATH", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT")


class GuardError(RuntimeError):
    pass


def check_endpoint(url: str) -> None:
    if _PUBLIC_AWS.search(url):
        raise GuardError(f"refusing public AWS endpoint: {url}")


def isolated_env(extra: dict[str, str] | None = None, *, home: str | None = None) -> dict[str, str]:
    env = {k: os.environ[k] for k in _PASSTHROUGH if k in os.environ}
    env.update(
        {
            "HOME": home or os.environ.get("TMPDIR", "/tmp"),
            "AWS_CONFIG_FILE": os.devnull,
            "AWS_SHARED_CREDENTIALS_FILE": os.devnull,
            "AWS_ACCESS_KEY_ID": FAKE_ACCESS_KEY,
            "AWS_SECRET_ACCESS_KEY": FAKE_SECRET_KEY,
            "AWS_DEFAULT_REGION": "us-east-1",
            "AWS_REGION": "us-east-1",
            "AWS_EC2_METADATA_DISABLED": "true",
            "AWS_ENDPOINT_URL": UNREACHABLE_ENDPOINT,
            "CHECKPOINT_DISABLE": "1",
        }
    )
    if extra:
        env.update(extra)
    for key, value in env.items():
        if key.startswith("AWS_ENDPOINT_URL"):
            check_endpoint(value)
    return env
