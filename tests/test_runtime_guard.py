"""Safety guard for the emulator runtime: no request may leave loopback (DESIGN §11)."""

import json
import re
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from abt import deploy, guard
from abt.backends import CONTAINER_PREFIX, docker_run_args
from abt.egress import EgressGate
from abt.fixtures import load_fixtures
from abt.iac import PROVIDER_DIR


@pytest.mark.parametrize("url", ["http://127.0.0.1:5000", "http://localhost:1", "http://[::1]:4566",
                                 "http://127.0.0.2:80"])
def test_loopback_endpoints_are_accepted(url):
    assert guard.check_loopback(url).startswith("http://")


@pytest.mark.parametrize("url", [
    "https://iam.amazonaws.com", "http://s3.us-east-1.amazonaws.com:80", "https://127.0.0.1:5000",
    "http://10.0.0.5:5000", "http://169.254.169.254:80", "http://192.168.1.10:4566",
    "http://127.0.0.1", "http://127.0.0.1:5000/path", "http://user:pw@127.0.0.1:5000",
    "http://localhost.localstack.cloud:4566", "http://127.0.0.1.nip.io:5000",
])
def test_non_loopback_or_malformed_endpoints_are_refused(url):
    with pytest.raises(guard.GuardError):
        guard.check_loopback(url)


def test_runtime_env_drops_inherited_credentials_and_sets_the_gate(monkeypatch):
    for key, value in {"AWS_ACCESS_KEY_ID": "inherited", "AWS_SECRET_ACCESS_KEY": "inherited",
                       "AWS_SESSION_TOKEN": "inherited", "AWS_PROFILE": "prod",
                       "AWS_ENDPOINT_URL_S3": "https://s3.amazonaws.com", "HTTPS_PROXY": "http://corp:3128",
                       "NO_PROXY": "*"}.items():
        monkeypatch.setenv(key, value)
    env = guard.runtime_env("http://127.0.0.1:5000", "http://127.0.0.1:6000", home="/tmp/x")
    assert env["AWS_ACCESS_KEY_ID"] == env["AWS_SECRET_ACCESS_KEY"] == "testing"
    for key in ("AWS_SESSION_TOKEN", "AWS_PROFILE", "AWS_ENDPOINT_URL_S3"):
        assert key not in env
    assert env["AWS_ENDPOINT_URL"] == "http://127.0.0.1:5000"
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        assert env[key] == "http://127.0.0.1:6000"
    assert env["NO_PROXY"] == env["no_proxy"] == ""
    assert env["AWS_CONFIG_FILE"] == env["AWS_SHARED_CREDENTIALS_FILE"]


@pytest.mark.parametrize("extra", [{"AWS_ENDPOINT_URL_IAM": "https://iam.amazonaws.com"},
                                   {"AWS_SESSION_TOKEN": "x"}, {"AWS_PROFILE": "default"}])
def test_runtime_env_refuses_dangerous_extras(extra):
    with pytest.raises(guard.GuardError):
        guard.runtime_env("http://127.0.0.1:5000", "http://127.0.0.1:6000", home="/tmp/x", extra=extra)


def test_runtime_env_refuses_a_remote_gate():
    with pytest.raises(guard.GuardError):
        guard.runtime_env("http://127.0.0.1:5000", "http://proxy.example.com:3128", home="/tmp/x")


class _Req:
    def __init__(self, url):
        self.url = url


@pytest.mark.parametrize("url", ["https://iam.amazonaws.com/", "https://sts.us-east-1.amazonaws.com/",
                                 "http://169.254.169.254/latest/meta-data/", "http://10.1.2.3:5000/"])
def test_boto3_hook_blocks_non_loopback_requests(url):
    for via_gate in (False, True):
        with pytest.raises(guard.GuardError):
            guard.refusal_hook(via_gate=via_gate)(_Req(url))


def test_boto3_hook_allows_account_prefixed_loopback_only_through_the_gate():
    url = "http://123456789012.127.0.0.1:5000/v20180820/configuration/publicAccessBlock"
    guard.refusal_hook(via_gate=True)(_Req(url))
    with pytest.raises(guard.GuardError):
        guard.refusal_hook(via_gate=False)(_Req(url))
    with pytest.raises(guard.GuardError):  # not 12 digits: not an S3 Control account prefix
        guard.refusal_hook(via_gate=True)(_Req("http://evil.127.0.0.1:5000/"))


def test_boto3_client_refuses_a_public_endpoint_or_proxy():
    with pytest.raises(guard.GuardError):
        guard.client("iam", "https://iam.amazonaws.com", proxy="http://127.0.0.1:6000")
    with pytest.raises(guard.GuardError):
        guard.client("iam", "http://127.0.0.1:5000", proxy="http://proxy.example.com:3128")
    with pytest.raises(TypeError):  # the gate is not optional
        guard.client("iam", "http://127.0.0.1:5000")


def test_boto3_client_hook_runs_after_other_handlers():
    # Only .invalid hosts here: they never resolve, and the client's only proxy is a
    # closed loopback port, so nothing can leave this machine even if the hook failed.
    c = guard.client("sts", "http://127.0.0.1:9", proxy=guard.UNREACHABLE_ENDPOINT)
    c.meta.events.register_first("before-send.sts.GetCallerIdentity", lambda request, **_: setattr(
        request, "url", "https://sts.amazonaws.com.invalid/"))
    with pytest.raises(guard.GuardError):
        c.get_caller_identity()


def test_a_request_that_passes_the_hook_still_only_reaches_the_gate(echo_server, monkeypatch):
    # Disable barrier 1 on purpose; barrier 2 (the gate as only proxy) must refuse it.
    monkeypatch.setattr(guard, "refusal_hook", lambda **_: (lambda request, **__: None))
    with EgressGate(f"http://127.0.0.1:{echo_server}") as gate:
        c = guard.client("sts", f"http://127.0.0.1:{echo_server}", proxy=gate.url)
        c.meta.events.register_first("before-send.sts.GetCallerIdentity", lambda request, **_: setattr(
            request, "url", "https://sts.amazonaws.com.invalid/"))
        from botocore.exceptions import ProxyConnectionError
        with pytest.raises(ProxyConnectionError):
            c.get_caller_identity()
        assert gate.forwarded == 0
        assert gate.refused and all(r["method"] == "CONNECT" for r in gate.refused)


# ------------------------------------------------------------------ egress gate

class _Echo(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def do_GET(self):  # noqa: N802
        body = json.dumps({"path": self.path, "host": self.headers.get("Host")}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture()
def echo_server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Echo)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def _via(proxy: str, url: str):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return opener.open(url, timeout=10)


def test_gate_forwards_only_the_emulator(echo_server):
    with EgressGate(f"http://127.0.0.1:{echo_server}") as gate:
        resp = _via(gate.url, f"http://123456789012.127.0.0.1:{echo_server}/v20180820/x?y=1")
        got = json.loads(resp.read())
        assert got == {"path": "/v20180820/x?y=1", "host": f"123456789012.127.0.0.1:{echo_server}"}
        assert gate.forwarded == 1 and gate.refused == []


@pytest.mark.parametrize("url", ["http://example.invalid/", "http://sts.amazonaws.com.invalid/",
                                 "http://127.0.0.1:1/", "http://abc.127.0.0.1:{port}/"])
def test_gate_refuses_other_hosts_without_sending(echo_server, url):
    with EgressGate(f"http://127.0.0.1:{echo_server}") as gate:
        with pytest.raises(urllib.error.HTTPError) as err:
            _via(gate.url, url.format(port=echo_server))
        assert err.value.code == 403
        assert gate.forwarded == 0 and len(gate.refused) == 1


def test_gate_refuses_every_tls_tunnel(echo_server):
    with EgressGate(f"http://127.0.0.1:{echo_server}") as gate:
        with pytest.raises(urllib.error.URLError):
            _via(gate.url, "https://example.invalid/")
        assert gate.refused and gate.refused[0]["method"] == "CONNECT"
        assert gate.forwarded == 0


def test_gate_only_binds_loopback(echo_server):
    with EgressGate(f"http://127.0.0.1:{echo_server}") as gate:
        assert gate.url.startswith("http://127.0.0.1:")
    with pytest.raises(guard.GuardError):
        EgressGate("http://10.0.0.1:5000")


# ------------------------------------------------------------------ provider config

def test_runtime_provider_points_every_endpoint_at_the_emulator():
    text = deploy.provider_tf("http://127.0.0.1:5555")
    urls = set(re.findall(r'"(https?://[^"]+)"', text))
    assert urls == {"http://127.0.0.1:5555"}
    for svc in deploy.ENDPOINT_SERVICES:
        assert re.search(rf'^\s+{svc}\s+= "http://127.0.0.1:5555"$', text, re.M)
    for flag in ("skip_credentials_validation = true", "skip_metadata_api_check     = true",
                 "s3_use_path_style           = true"):
        assert flag in text
    with pytest.raises(guard.GuardError):
        deploy.provider_tf("https://iam.amazonaws.com")


def test_runtime_and_planning_providers_override_the_same_services():
    planning = set(re.findall(r"^\s+(\w+)\s+= \"http://127.0.0.1:9\"", (PROVIDER_DIR / "provider.tf").read_text(), re.M))
    assert planning == set(deploy.ENDPOINT_SERVICES)


def test_every_fixture_uses_only_services_with_an_emulator_endpoint():
    for f in load_fixtures():
        assert deploy.check_services(f.main_tf.read_text()) == [], f.id


def test_a_service_without_an_endpoint_is_refused_before_apply(tmp_path):
    assert deploy.check_services('resource "aws_sns_topic" "t" {}\ndata "aws_caller_identity" "c" {}') == [
        "data.aws_caller_identity", "resource.aws_sns_topic"]


# ------------------------------------------------------------------ docker

def test_docker_args_publish_on_loopback_only_and_mount_nothing():
    args = docker_run_args("docker.io/motoserver/moto@sha256:" + "a" * 64, CONTAINER_PREFIX + "x", 5000,
                           {"MOTO_IAM_LOAD_MANAGED_POLICIES": "true"})
    joined = " ".join(args)
    assert args[args.index("--publish") + 1] == "127.0.0.1::5000"
    for banned in ("--volume", "-v", "--mount", "docker.sock", "--privileged", "--network", "--pid",
                   "--cap-add", "0.0.0.0"):
        assert banned not in args and banned not in joined.split()
    assert "docker.sock" not in joined
    assert args[args.index("--cap-drop") + 1] == "ALL"
    assert "--read-only" in args and "no-new-privileges" in args


def test_docker_args_refuse_tags_without_digest_and_foreign_names():
    with pytest.raises(guard.GuardError):
        docker_run_args("motoserver/moto:5.2.6", CONTAINER_PREFIX + "x", 5000)
    with pytest.raises(guard.GuardError):
        docker_run_args("motoserver/moto@sha256:" + "a" * 64, "kind-control-plane", 5000)


def test_runtime_modules_only_build_clients_through_the_guard():
    src = Path(__file__).resolve().parents[1] / "src" / "abt"
    for name in ("runtime.py", "runtime_checks.py", "deploy.py", "backends.py"):
        text = (src / name).read_text()
        assert "boto3.client(" not in text and "boto3.Session(" not in text, name
