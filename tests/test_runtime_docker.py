"""B-moto-docker: the pinned image starts on loopback only and is removed afterwards."""

import json
import subprocess

import pytest

from abt import guard
from abt.backends import MotoDocker, _docker_env, docker_cli
from abt.egress import EgressGate
from abt.runtime_checks import Ctx, run_check

pytestmark = pytest.mark.docker


@pytest.fixture(scope="module")
def docker_ready():
    try:
        cli = docker_cli()
        ok = subprocess.run([cli, "info"], env=_docker_env(), capture_output=True, timeout=30).returncode == 0
    except (RuntimeError, OSError, subprocess.SubprocessError):
        ok = False
    if not ok:
        pytest.skip("no reachable Docker daemon (set ABT_DOCKER / DOCKER_HOST)")
    b = MotoDocker()
    if subprocess.run([cli, "image", "inspect", b.image_ref], env=_docker_env(), capture_output=True,
                      timeout=60).returncode != 0:
        pytest.skip("pinned Moto image not pulled; run `abt runtime prepare --with-docker`")
    return cli


def test_moto_container_is_loopback_only_and_cleaned_up(docker_ready):
    b = MotoDocker()
    with b, EgressGate(b.endpoint) as gate:
        info = json.loads(subprocess.run([docker_ready, "inspect", b.name], env=_docker_env(),
                                         capture_output=True, text=True, timeout=60).stdout)[0]
        ports = info["NetworkSettings"]["Ports"]["5000/tcp"]
        assert ports and all(p["HostIp"] == "127.0.0.1" for p in ports)
        assert info["HostConfig"]["CapDrop"] == ["ALL"] and info["HostConfig"]["ReadonlyRootfs"] is True
        assert not info["Mounts"]
        ctx = Ctx(lambda svc: guard.client(svc, b.endpoint, proxy=gate.url))
        assert run_check("2.8", ctx).verdict == "fail"
        ctx("iam").update_account_password_policy(MinimumPasswordLength=14)
        assert run_check("2.8", ctx).verdict == "pass"
        b.reset()
        assert run_check("2.8", ctx).verdict == "fail"
        assert gate.refused == []
    left = subprocess.run([docker_ready, "ps", "-a", "--filter", f"name={b.name}", "--format", "{{.Names}}"],
                          env=_docker_env(), capture_output=True, text=True, timeout=60).stdout.strip()
    assert left == ""
