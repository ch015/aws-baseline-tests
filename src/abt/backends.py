"""Emulator backends for the v0.2 runtime (DESIGN §7.3, §7.4).

Every backend listens on loopback only and exposes the Moto management API
(`/moto-api/reset`, `/moto-api/seed`). Two forms of backend B are implemented:

- `B-moto-pypi`: `python -m moto.server` from the locked environment (moto==5.2.6).
- `B-moto-docker`: the Moto server image pulled by digest (emulators.lock.json),
  published on 127.0.0.1 only, no Docker socket mount, all capabilities dropped,
  read-only root file system.

Both share the Moto implementation, so their agreement is a shared-implementation
pair and is never used as fidelity evidence (DESIGN §6.3).
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from . import guard
from .paths import ROOT

EMULATORS_LOCK = ROOT / "emulators.lock.json"
CONTAINER_PREFIX = "abt-emu-"


def _remove_container(name: str) -> str | None:
    """Remove a container. Never raises, so a hung daemon cannot abort a run; returns why
    removal failed (no answer, or a non-zero exit), or None. A container that is already
    gone is not a failure."""
    try:
        proc = subprocess.run([docker_cli(), "rm", "--force", name], env=_docker_env(),
                              capture_output=True, text=True, timeout=120)
    except (subprocess.SubprocessError, OSError, RuntimeError) as exc:
        return f"{exc.__class__.__name__}: {' '.join(str(exc).split())[:200]}"
    if proc.returncode != 0 and "No such container" not in proc.stderr:
        return " ".join(proc.stderr.split())[:300] or f"docker rm exited {proc.returncode}"
    return None
# Moto 5 loads the AWS managed policy set (AdministratorAccess, ReadOnlyAccess, ...)
# only when asked. Fixtures attach managed policies, so both forms of B set it.
MOTO_ENV = {"MOTO_IAM_LOAD_MANAGED_POLICIES": "true"}


def load_emulators_lock() -> dict:
    return json.loads(EMULATORS_LOCK.read_text())["backends"]


def _free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _post(url: str, timeout: float = 30.0) -> bytes:
    guard.check_loopback(url.split("/moto-api")[0])
    req = urllib.request.Request(url, data=b"", method="POST")
    # No proxy for the management API: it is loopback and must not reach the gate.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        return resp.read()


class Backend:
    id: str
    lineage: str
    endpoint: str | None = None
    # Containers this instance could not remove, per instance and per run (review
    # IMPL-v0.2 m-04). Reported in manifest.json and timing.md, never in compared files;
    # remove by hand: `docker rm -f $(docker ps -aq --filter label=abt.emulator=1)`.
    cleanup_failed: list[dict]

    def _remove(self, name: str) -> None:
        error = _remove_container(name)
        if error:
            self.cleanup_failed.append({"name": name, "error": error})

    def start(self) -> None: ...
    def stop(self) -> None: ...

    def info(self) -> dict:
        return {"id": self.id, "lineage": self.lineage}

    def wait_ready(self, timeout: float = 60.0) -> None:
        deadline = time.monotonic() + timeout
        last: Exception | None = None
        while time.monotonic() < deadline:
            try:
                _post(f"{self.endpoint}/moto-api/reset", timeout=5)
                return
            except (urllib.error.URLError, OSError) as exc:
                last = exc
                time.sleep(0.3)
        raise RuntimeError(f"{self.id}: emulator not ready at {self.endpoint}: {last}")

    def reset(self) -> None:
        _post(f"{self.endpoint}/moto-api/reset")

    def seed(self, value: int) -> None:
        _post(f"{self.endpoint}/moto-api/seed?a={int(value)}")

    def __enter__(self) -> Backend:
        self.start()
        return self

    def __exit__(self, *_exc) -> None:
        self.stop()


class MotoPypi(Backend):
    id = "B-moto-pypi"
    lineage = "moto"

    def __init__(self):
        self.cleanup_failed = []
        self.proc: subprocess.Popen | None = None
        self.log_path: Path | None = None

    def info(self) -> dict:
        import moto

        return {**super().info(), "kind": "pypi", "version": moto.__version__,
                "pinned_version": load_emulators_lock()[self.id]["version"], "env": MOTO_ENV}

    def start(self) -> None:
        import moto

        pinned = load_emulators_lock()[self.id]["version"]
        if moto.__version__ != pinned:
            raise RuntimeError(f"moto {moto.__version__} installed, {pinned} pinned: run `uv sync --frozen`")
        port = _free_loopback_port()
        self.endpoint = guard.check_loopback(f"http://127.0.0.1:{port}")
        env = guard.isolated_env(home=os.environ.get("TMPDIR", "/tmp"))
        env.pop("AWS_ENDPOINT_URL", None)
        env.update(MOTO_ENV)
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "moto.server", "-H", "127.0.0.1", "-p", str(port)],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.wait_ready()
        except Exception:
            self.stop()
            raise

    def stop(self) -> None:
        if self.proc is not None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=10)
            self.proc = None


def docker_cli() -> str:
    """Docker CLI path: $ABT_DOCKER, else `docker` on PATH. DOCKER_HOST passes through."""
    cli = os.environ.get("ABT_DOCKER") or shutil.which("docker")
    if not cli:
        raise RuntimeError("no docker CLI: set ABT_DOCKER or put docker on PATH")
    return cli


def _docker_env() -> dict[str, str]:
    env = guard.isolated_env(home=os.environ.get("HOME", "/tmp"))
    for key in ("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG"):
        if key in os.environ:
            env[key] = os.environ[key]
    return env


def image_identity(image_ref: str, platform_digests: dict[str, str]) -> dict:
    """Which image `docker run image_ref` starts here: the platform Docker picks, the pinned
    manifest digest for that platform (emulators.lock.json), the local image id and the
    Docker Engine version. Part of the run identity (review IMPL-v0.2 m-07). With the
    containerd image store the local id is the index digest, so the platform digest comes
    from the lock. Never raises: a missing image or daemon is recorded as null."""
    out: dict = {}
    try:
        proc = subprocess.run([docker_cli(), "image", "inspect", "--format", "{{.Id}} {{.Os}}/{{.Architecture}}",
                               image_ref], env=_docker_env(), capture_output=True, text=True, timeout=180)
        if proc.returncode == 0 and len(proc.stdout.split()) == 2:
            out["image_id"], out["platform"] = proc.stdout.split()
        else:
            out["image_id"] = out["platform"] = None
        ver = subprocess.run([docker_cli(), "version", "--format", "{{.Server.Version}}"], env=_docker_env(),
                             capture_output=True, text=True, timeout=60)
        out["docker_server_version"] = ver.stdout.strip() if ver.returncode == 0 else None
    except (subprocess.SubprocessError, OSError, RuntimeError):
        out = {"image_id": None, "platform": None, "docker_server_version": None}
    out["platform_digest"] = platform_digests.get(out["platform"]) if out["platform"] else None
    return out


def container_peer_sample(name: str) -> dict:
    """Remote peers of a running emulator container's sockets (abt.netwatch). Never raises."""
    from .netwatch import PROC_FILES, classify

    tables, errors = {}, []
    for proto in PROC_FILES:
        try:
            proc = subprocess.run([docker_cli(), "exec", name, "cat", f"/proc/net/{proto}"], env=_docker_env(),
                                  capture_output=True, text=True, timeout=60)
        except (subprocess.SubprocessError, OSError, RuntimeError) as exc:
            errors.append(f"{proto}: {exc.__class__.__name__}")
            continue
        if proc.returncode == 0:
            tables[proto] = proc.stdout
        else:
            errors.append(f"{proto}: {' '.join(proc.stderr.split())[:120]}")
    return {**classify(tables), "errors": errors}


def docker_run_args(image_ref: str, name: str, container_port: int,
                    env: dict[str, str] | None = None) -> list[str]:
    """`docker run` arguments for an emulator container. Tested for the safety rules."""
    if "@sha256:" not in image_ref:
        raise guard.GuardError(f"emulator images are pulled by digest only: {image_ref}")
    if not name.startswith(CONTAINER_PREFIX):
        raise guard.GuardError(f"container name must start with {CONTAINER_PREFIX}")
    return [
        "run", "--detach", "--rm", "--name", name,
        "--publish", f"127.0.0.1::{container_port}",  # loopback only, ephemeral host port
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--read-only", "--tmpfs", "/tmp:rw,size=256m",
        "--pids-limit", "512", "--memory", "2g",
        "--label", "abt.emulator=1",
        *[a for k, v in sorted((env or {}).items()) for a in ("--env", f"{k}={v}")],
        image_ref,
    ]


class MotoDocker(Backend):
    id = "B-moto-docker"
    lineage = "moto"

    def __init__(self):
        self.cleanup_failed = []
        self._identity: dict | None = None
        self.lock = load_emulators_lock()[self.id]
        self.image_ref = f"{self.lock['image']}@{self.lock['index_digest']}"
        self.name = f"{CONTAINER_PREFIX}moto-{uuid.uuid4().hex[:10]}"
        self.started = False

    def info(self) -> dict:
        if self._identity is None:
            self._identity = image_identity(self.image_ref, self.lock.get("platform_digests", {}))
        return {**super().info(), "kind": "docker", "version": self.lock["version"],
                "image": self.image_ref, "env": MOTO_ENV, **self._identity}

    def _docker(self, *args: str, timeout: float = 600.0) -> str:
        proc = subprocess.run([docker_cli(), *args], env=_docker_env(), capture_output=True,
                              text=True, timeout=timeout)
        if proc.returncode != 0:
            raise RuntimeError(f"docker {args[0]} failed: {proc.stderr.strip()[:500]}")
        return proc.stdout

    def pull(self) -> None:
        """(network) Pull the pinned image by digest. Docker verifies the content digest."""
        self._docker("pull", self.image_ref)

    def start(self) -> None:
        present = subprocess.run([docker_cli(), "image", "inspect", self.image_ref], env=_docker_env(),
                                 capture_output=True, text=True, timeout=180).returncode == 0
        if not present:
            raise RuntimeError(f"image {self.image_ref} not present: run `abt runtime prepare --with-docker`")
        self._docker(*docker_run_args(self.image_ref, self.name, self.lock["container_port"], MOTO_ENV))
        self.started = True
        try:
            mapping = self._docker("port", self.name, f"{self.lock['container_port']}/tcp").split()[0]
            host, _, port = mapping.rpartition(":")
            if not guard.is_loopback_host(host):
                raise guard.GuardError(f"container published on non-loopback address {mapping}")
            self.endpoint = guard.check_loopback(f"http://127.0.0.1:{port}")
            self.wait_ready(timeout=120)
        except Exception:
            self.stop()
            raise

    def stop(self) -> None:
        if self.started:
            self._remove(self.name)
            self.started = False

    def peer_sample(self) -> dict | None:
        return container_peer_sample(self.name) if self.started else None


class FlociDocker(Backend):
    """Backend C: Floci, a separate Java code base (no Moto or LocalStack code).

    Floci has no reset or seed API, so `reset()` replaces the container with a fresh one
    (state is in memory; /app/data is a tmpfs). Same container rules as B-moto-docker.
    """

    id = "C-floci-docker"
    lineage = "floci"

    def __init__(self):
        self.cleanup_failed = []
        self._identity: dict | None = None
        self.lock = load_emulators_lock()[self.id]
        self.image_ref = f"{self.lock['image']}@{self.lock['index_digest']}"
        self.name: str | None = None
        self.host_port: int | None = None

    def info(self) -> dict:
        if self._identity is None:
            self._identity = image_identity(self.image_ref, self.lock.get("platform_digests", {}))
        return {**super().info(), "kind": "docker", "version": self.lock["version"], "image": self.image_ref,
                **self._identity}

    def _docker(self, *args: str, timeout: float = 600.0) -> str:
        proc = subprocess.run([docker_cli(), *args], env=_docker_env(), capture_output=True,
                              text=True, timeout=timeout)
        if proc.returncode != 0:
            raise RuntimeError(f"docker {args[0]} failed: {proc.stderr.strip()[:500]}")
        return proc.stdout

    def pull(self) -> None:
        self._docker("pull", self.image_ref)

    def _http_ready(self, timeout: float) -> None:
        deadline = time.monotonic() + timeout
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        last: Exception | None = None
        while time.monotonic() < deadline:
            try:
                opener.open(f"{self.endpoint}/", timeout=5)
                return
            except urllib.error.HTTPError:
                return  # any HTTP answer means the server is up
            except (urllib.error.URLError, OSError) as exc:
                last = exc
                time.sleep(0.3)
        raise RuntimeError(f"{self.id}: not ready at {self.endpoint}: {last}")

    def start(self) -> None:
        present = subprocess.run([docker_cli(), "image", "inspect", self.image_ref], env=_docker_env(),
                                 capture_output=True, text=True, timeout=180).returncode == 0
        if not present:
            raise RuntimeError(f"image {self.image_ref} not present: run `abt runtime prepare --with-docker`")
        self.name = f"{CONTAINER_PREFIX}floci-{uuid.uuid4().hex[:10]}"
        # reset() replaces the container, so keep one host port for the whole run: the
        # egress gate and the clients keep pointing at the same endpoint.
        first = self.host_port is None
        for attempt in range(10):
            if self.host_port is None:
                self.host_port = _free_loopback_port()
            args = docker_run_args(self.image_ref, self.name, self.lock["container_port"])
            args[args.index("--publish") + 1] = f"127.0.0.1:{self.host_port}:{self.lock['container_port']}"
            # The image entrypoint starts as root only to chroot to uid 1001 and to join the
            # Docker socket's group. abt never mounts the socket and drops every capability,
            # so start directly as the image's unprivileged user instead.
            extra = ["--tmpfs", "/app/data:rw,size=256m,mode=1777", "--user", "1001:0"]
            at = args.index(self.image_ref)
            args[at:at] = extra
            try:
                self._docker(*args)
                break
            except RuntimeError as exc:
                if "address already in use" not in str(exc) or attempt == 9:
                    raise
                # Port race: on the first start take another free port; on reset wait for
                # the old container's port to be released (the gate points at it).
                subprocess.run([docker_cli(), "rm", "--force", self.name], env=_docker_env(),
                               capture_output=True, text=True, timeout=120)
                if first:
                    self.host_port = None
                time.sleep(0.5 * (attempt + 1))
        try:
            mapping = self._docker("port", self.name, f"{self.lock['container_port']}/tcp").split()[0]
            host, _, port = mapping.rpartition(":")
            if not guard.is_loopback_host(host):
                raise guard.GuardError(f"container published on non-loopback address {mapping}")
            self.endpoint = guard.check_loopback(f"http://127.0.0.1:{port}")
            self._http_ready(timeout=120)
        except Exception:
            self.stop()
            raise

    def stop(self) -> None:
        if self.name:
            self._remove(self.name)
            self.name = None

    def reset(self) -> None:
        self.stop()
        self.start()

    def peer_sample(self) -> dict | None:
        return container_peer_sample(self.name) if self.name else None

    def seed(self, value: int) -> None:
        """Floci has no seed API; its generated ids are not used in verdicts (DESIGN §9.2)."""


BACKENDS = {"B-moto-pypi": MotoPypi, "B-moto-docker": MotoDocker, "C-floci-docker": FlociDocker}


def make_backend(backend_id: str) -> Backend:
    try:
        return BACKENDS[backend_id]()
    except KeyError:
        raise ValueError(f"unknown backend {backend_id}; known: {', '.join(BACKENDS)}") from None
