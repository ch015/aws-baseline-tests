"""Credential isolation for every subprocess abt starts (DESIGN §11-3).

Subprocesses get a whitelisted environment: no inherited AWS credentials or
config files, fake credentials, and AWS endpoints pointed at a closed local
port. A real AWS endpoint in the environment aborts the run.

v0.2 runtime (emulator) adds three layers, all checked by tests:
1. `check_loopback`: an emulator endpoint must be plain http on 127.0.0.1, ::1 or
   localhost with an explicit port. Everything else is refused (allow list, not a
   deny list of AWS host names).
2. `runtime_env`: fake credentials only, and HTTP(S)_PROXY set to the local egress
   gate (src/abt/egress.py). Clients send any non-loopback request to the gate, which
   forwards only to the emulator and refuses and records everything else.
3. `client`: boto3 clients built here carry fake credentials, a loopback endpoint,
   the gate as proxy, and a before-send hook that raises on any non-loopback URL.
"""

from __future__ import annotations

import ipaddress
import os
import re
from urllib.parse import urlsplit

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


# ------------------------------------------------------------------ v0.2 runtime

LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}
# The only environment the emulator path ever sees. Any value from the caller's shell
# (profiles, SSO caches, session tokens, real endpoints) is dropped by isolated_env.
EMULATOR_ACCESS_KEY = "testing"  # Moto and Floci accept any non-empty value
EMULATOR_SECRET_KEY = "testing"


def is_loopback_host(host: str | None) -> bool:
    if not host:
        return False
    host = host.strip("[]").lower()
    if host in LOOPBACK_HOSTS:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def check_loopback(url: str) -> str:
    """Return the URL if it is http on a loopback address with an explicit port."""
    parts = urlsplit(url)
    if parts.scheme != "http":
        raise GuardError(f"emulator endpoint must be http://<loopback>:<port>, got {url!r}")
    if not is_loopback_host(parts.hostname):
        raise GuardError(f"refusing non-loopback emulator endpoint: {url!r}")
    if parts.port is None:
        raise GuardError(f"emulator endpoint needs an explicit port: {url!r}")
    if parts.path not in ("", "/") or parts.query or parts.username or parts.password:
        raise GuardError(f"emulator endpoint must be scheme://host:port only: {url!r}")
    return f"http://{parts.netloc}"


def runtime_env(endpoint: str, proxy: str, *, home: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for `tofu apply` against an emulator.

    Every AWS endpoint is the emulator, credentials are fake, and every proxy variable
    points at the egress gate so a request to any other host is refused locally.
    NO_PROXY is set empty on purpose: Go and Python skip the proxy for loopback anyway.
    """
    endpoint = check_loopback(endpoint)
    proxy = check_loopback(proxy)
    env = isolated_env(home=home)
    env.update({
        "AWS_ACCESS_KEY_ID": EMULATOR_ACCESS_KEY,
        "AWS_SECRET_ACCESS_KEY": EMULATOR_SECRET_KEY,
        "AWS_ENDPOINT_URL": endpoint,
        "HTTP_PROXY": proxy, "HTTPS_PROXY": proxy, "http_proxy": proxy, "https_proxy": proxy,
        "NO_PROXY": "", "no_proxy": "",
    })
    if extra:
        env.update(extra)
    for key in ("AWS_SESSION_TOKEN", "AWS_PROFILE", "AWS_ROLE_ARN", "AWS_WEB_IDENTITY_TOKEN_FILE",
                "AWS_CONTAINER_CREDENTIALS_FULL_URI", "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI"):
        if key in env:
            raise GuardError(f"{key} must not reach an emulator run")
    for key, value in env.items():
        if key.startswith("AWS_ENDPOINT_URL"):
            check_loopback(value)
    return env


_ACCOUNT_PREFIXED_LOOPBACK = re.compile(r"^\d{12}\.127\.0\.0\.1$")


def refusal_hook(*, via_gate: bool):
    """before-send hook. S3 Control puts the account id in front of the endpoint host
    (`123456789012.127.0.0.1`). That name is allowed only when the request goes through
    the egress gate, which forwards it to the emulator without any DNS lookup."""

    def hook(request, **_kwargs) -> None:
        host = urlsplit(request.url).hostname
        if is_loopback_host(host):
            return
        if via_gate and host and _ACCOUNT_PREFIXED_LOOPBACK.match(host):
            return
        raise GuardError(f"blocked a non-loopback AWS request: {request.url}")

    return hook


def client(service: str, endpoint: str, *, proxy: str, region: str = "us-east-1"):
    """A boto3 client that can only talk to the loopback emulator.

    Two independent barriers: (1) a before-send hook, registered on the least specific
    event name with register_last so it runs after every other handler, raises on any
    non-loopback URL; (2) the egress gate is the client's only proxy (required), so a
    request that got past (1) still reaches nothing but the gate, which refuses it.
    """
    import boto3
    from botocore.config import Config

    endpoint = check_loopback(endpoint)
    proxy = check_loopback(proxy)
    session = boto3.session.Session(
        aws_access_key_id=EMULATOR_ACCESS_KEY, aws_secret_access_key=EMULATOR_SECRET_KEY,
        aws_session_token=None, region_name=region, botocore_session=_bare_botocore_session())
    # Generous read timeout and retries: under load Floci's IAM listing can take minutes.
    cfg = Config(proxies={"http": proxy, "https": proxy}, retries={"max_attempts": 4, "mode": "standard"},
                 connect_timeout=5, read_timeout=180,
                 s3={"addressing_style": "path"} if service in ("s3", "s3control") else None)
    c = session.client(service, endpoint_url=endpoint, config=cfg)
    c.meta.events.register_last("before-send", refusal_hook(via_gate=True))
    return c


def _bare_botocore_session():
    """A botocore session that reads no config/credential file and no profile."""
    import botocore.session

    s = botocore.session.Session()
    s.set_config_variable("config_file", os.devnull)
    s.set_config_variable("credentials_file", os.devnull)
    s.set_config_variable("profile", None)
    s.set_config_variable("metadata_service_num_attempts", 0)
    return s
