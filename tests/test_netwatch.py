"""Review IMPL-v0.2 m-09: the emulator containers' own sockets are sampled after every
fixture, and any peer outside loopback and private ranges is reported."""

import time

import abt.runtime as rt
from abt.deploy import ApplyResult
from abt.fixtures import load_fixtures
from abt.runtime_checks import CheckResult

# /proc/net/{tcp,tcp6,udp6} excerpts (addresses little-endian per 32-bit word, as Linux prints them)
TCP = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 00000000:1388 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 1 1 0 100 0 0 10 0
   1: 020011AC:1388 010011AC:C350 01 00000000:00000000 00:00000000 00000000     0        0 2 1 0 100 0 0 10 0
   2: 020011AC:D431 22D8B85D:01BB 06 00000000:00000000 03:00000F9C 00000000     0        0 0 3 0
   3: 0100007F:1388 0100007F:9C40 01 00000000:00000000 00:00000000 00000000     0        0 4 1 0 100 0 0 10 0
"""
TCP6 = """  sl  local_address                         remote_address                        st tx_queue rx_queue
   0: 00000000000000000000000000000000:11D6 00000000000000000000000000000000:0000 0A 00000000:00000000
   1: 00000000000000000000000001000000:11D6 00000000000000000000000001000000:A000 01 00000000:00000000
"""
UDP6 = """  sl  local_address                         remote_address                        st tx_queue rx_queue
  10: 0000000000000000FFFF0000020011AC:9F3A 0000000000000000FFFF000008080808:0035 01 00000000:00000000
"""


def test_parser_reports_only_peers_outside_loopback_and_private_ranges():
    from abt.netwatch import classify

    got = classify({"tcp": TCP, "tcp6": TCP6, "udp6": UDP6})
    assert got["external"] == ["tcp 93.184.216.34:443", "udp6 8.8.8.8:53"]
    assert got["private"] == ["tcp 172.17.0.1:50000"]


class Watched:
    id, lineage, endpoint = "X-watched", "none", "http://127.0.0.1:9"

    def __init__(self):
        self.cleanup_failed = []

    def start(self):
        pass

    def stop(self):
        pass

    def reset(self):
        pass

    def seed(self, _v):
        pass

    def info(self):
        return {"id": self.id, "lineage": self.lineage}

    def peer_sample(self):
        return {"external": ["tcp 93.184.216.34:443"], "private": ["tcp 172.17.0.1:50000"]}


def test_worker_collects_container_peer_samples(monkeypatch):
    monkeypatch.setattr(rt, "apply_fixture",
                        lambda *a, **k: ApplyResult(ok=True, error=None, seconds=0.0))
    monkeypatch.setattr(rt, "run_check", lambda q, ctx: CheckResult("pass", "stub"))
    monkeypatch.setattr(rt, "make_backend", lambda _bid: Watched())
    out = rt.run_backend("X-watched", load_fixtures()[:2], ["2.8"], None, seed=1, apply_timeout=60,
                         deadline=time.monotonic() + 60, workers=1, log=lambda *_: None)
    eg = out["container_egress"]
    assert eg["samples"] == 2 and eg["external_peers"] == ["tcp 93.184.216.34:443"]
    assert eg["private_peers"] == ["tcp 172.17.0.1:50000"]
