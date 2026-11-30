"""Review IMPL-v0.2 M-03 and m-06: a failure in the middle of a run (reset, apply, the
time cap) is recorded per fixture; finished fixtures are kept and the run is marked
incomplete instead of being thrown away."""

import json
import time

import pytest

import abt.runtime as rt
from abt.deploy import ApplyResult
from abt.fixtures import load_fixtures
from abt.runtime_checks import CheckResult

ITEMS = ["2.8", "3.3.1"]


class Flaky:
    id, lineage, endpoint = "X-flaky", "none", "http://127.0.0.1:9"

    def __init__(self, fail_on_reset=None):
        self.resets, self.fail_on_reset = 0, fail_on_reset

    def start(self):
        pass

    def stop(self):
        pass

    def info(self):
        return {"id": self.id, "lineage": self.lineage}

    def reset(self):
        self.resets += 1
        if self.resets == self.fail_on_reset:
            raise RuntimeError("docker run failed: Cannot connect to the Docker daemon")

    def seed(self, _v):
        pass


@pytest.fixture()
def stubbed(monkeypatch):
    calls = {"apply_timeouts": [], "apply_sleep": 0.0}

    def fake_apply(fixture, tofu, endpoint, proxy, *, workroot, timeout):
        calls["apply_timeouts"].append(timeout)
        time.sleep(calls["apply_sleep"])
        return ApplyResult(ok=True, error=None, seconds=0.0)

    monkeypatch.setattr(rt, "apply_fixture", fake_apply)
    monkeypatch.setattr(rt, "run_check", lambda q, ctx: CheckResult("pass", "stub"))
    return calls


def _run(monkeypatch, backend, *, deadline, apply_timeout=600.0):
    monkeypatch.setattr(rt, "make_backend", lambda _bid: backend)
    return rt.run_backend(backend.id, load_fixtures()[:3], ITEMS, None, seed=1, apply_timeout=apply_timeout,
                          deadline=deadline, workers=1, log=lambda *_: None)


def _by_fixture(out):
    got = {}
    for r in out["verdicts"]:
        got.setdefault(r["fixture_id"], set()).add((r["verdict"], r["_reason"].split(":")[0]))
    return got


def test_a_reset_failure_mid_run_is_recorded_not_fatal(monkeypatch, stubbed):
    out = _run(monkeypatch, Flaky(fail_on_reset=2), deadline=time.monotonic() + 600)
    ids = [f.id for f in load_fixtures()[:3]]
    got = _by_fixture(out)
    assert got[ids[0]] == {("pass", "stub")}
    assert got[ids[1]] == {("error", "fixture aborted")}
    assert got[ids[2]] == {("error", "not run")}
    assert [i["fixture_id"] for i in out["incomplete"]] == ids[1:]
    assert not out["deploy"][ids[1]]["ok"] and not out["deploy"][ids[2]]["ok"]


def test_time_cap_keeps_finished_fixtures(monkeypatch, stubbed):
    stubbed["apply_sleep"] = 0.6
    out = _run(monkeypatch, Flaky(), deadline=time.monotonic() + 0.5)
    ids = [f.id for f in load_fixtures()[:3]]
    got = _by_fixture(out)
    assert got[ids[0]] == {("pass", "stub")}
    assert got[ids[1]] == got[ids[2]] == {("error", "not run")}
    assert all("time cap" in i["reason"] for i in out["incomplete"])


def test_apply_timeout_never_runs_past_the_cap(monkeypatch, stubbed):
    _run(monkeypatch, Flaky(), deadline=time.monotonic() + 30, apply_timeout=600.0)
    assert stubbed["apply_timeouts"] and max(stubbed["apply_timeouts"]) <= 30


def test_an_incomplete_run_exits_non_zero(monkeypatch, tmp_path, capsys):
    from abt import cli

    out = tmp_path / "run"
    out.mkdir()
    (out / "report.md").write_text("report\n")
    (out / "timing.md").write_text("timing\n")
    (out / "scores.json").write_text(json.dumps({"runtime": {"incomplete": {"X": [{"fixture_id": "a"}]}}}))
    monkeypatch.setattr(rt, "run_runtime", lambda *_a, **_k: out)
    rc = cli.main(["runtime", "run", "experiments/v0.2-runtime.yaml"])
    assert rc == 2
    assert "incomplete" in capsys.readouterr().err
