"""v0.3 research additions: E_strict / E_lenient judgments (DESIGN §7.3) and resuming an
interrupted runtime run from per-fixture checkpoints."""

import time
from types import SimpleNamespace

import abt.runtime as rt
from abt.deploy import ApplyResult
from abt.fixtures import load_fixtures
from abt.runtime_checks import CheckResult

FX = [SimpleNamespace(id="a/base", expected={"2.8": "pass"}), SimpleNamespace(id="a/m", expected={"2.8": "fail"})]
BACKENDS = {"B-moto-pypi": {"lineage": "moto"}, "B-moto-docker": {"lineage": "moto"}, "C-floci-docker": {"lineage": "floci"}}
TOOLS = ["ours-runtime@B-moto-pypi", "ours-runtime@B-moto-docker", "ours-runtime@C-floci-docker"]
DEPLOYED = {b: {"a/base": {"ok": True}, "a/m": {"ok": True}} for b in BACKENDS}


def _v(tool, fixture, verdict):
    return {"tool": tool, "fixture_id": fixture, "cis_id": "2.8", "verdict": verdict}


def _all_right(tools):
    return [_v(t, "a/base", "pass") for t in tools] + [_v(t, "a/m", "fail") for t in tools]


def test_two_lineages_confirming_is_strict():
    got = rt.e_judgments(FX, _all_right(TOOLS), TOOLS, BACKENDS, DEPLOYED, {t: {"2.8"} for t in TOOLS}, ["2.8"])
    assert got["2.8"]["E_strict"] and got["2.8"]["confirming_lineages"] == ["floci", "moto"]


def test_two_moto_forms_are_one_lineage():
    tools = TOOLS[:2]
    got = rt.e_judgments(FX, _all_right(tools), tools, BACKENDS, DEPLOYED, {t: {"2.8"} for t in tools}, ["2.8"])
    assert not got["2.8"]["E_strict"] and got["2.8"]["E_lenient"]


def test_outside_q_v_b_does_not_confirm():
    covered = {TOOLS[0]: {"2.8"}, TOOLS[1]: {"2.8"}, TOOLS[2]: set()}
    got = rt.e_judgments(FX, _all_right(TOOLS), TOOLS, BACKENDS, DEPLOYED, covered, ["2.8"])
    assert not got["2.8"]["E_strict"]
    assert got["2.8"]["backends"]["C-floci-docker"]["in_Q_v_b"] is False


def test_one_wrong_verdict_breaks_the_lineage():
    verdicts = _all_right(TOOLS)
    verdicts[-1] = _v(TOOLS[2], "a/m", "pass")  # Floci misses the mutant
    got = rt.e_judgments(FX, verdicts, TOOLS, BACKENDS, DEPLOYED, {t: {"2.8"} for t in TOOLS}, ["2.8"])
    assert not got["2.8"]["E_strict"] and got["2.8"]["E_lenient"]
    assert got["2.8"]["backends"]["C-floci-docker"]["mismatches"] == ["a/m"]


def test_moto_forms_disagreeing_do_not_confirm_moto():
    verdicts = _all_right(TOOLS)
    verdicts[TOOLS.index(TOOLS[1]) + 3] = _v(TOOLS[1], "a/m", "pass")
    got = rt.e_judgments(FX, verdicts, TOOLS, BACKENDS, DEPLOYED, {t: {"2.8"} for t in TOOLS}, ["2.8"])
    assert got["2.8"]["confirming_lineages"] == ["floci"]


def test_failed_deploys_are_not_compared():
    deploy = {**DEPLOYED, "C-floci-docker": {"a/base": {"ok": False}, "a/m": {"ok": False}}}
    got = rt.e_judgments(FX, _all_right(TOOLS), TOOLS, BACKENDS, deploy, {t: {"2.8"} for t in TOOLS}, ["2.8"])
    assert got["2.8"]["backends"]["C-floci-docker"]["compared"] == 0 and not got["2.8"]["E_strict"]


# ------------------------------------------------------------------ resume

class Stub:
    id, lineage, endpoint = "X-stub", "none", "http://127.0.0.1:9"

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


def test_interrupted_run_resumes_without_redoing_finished_fixtures(monkeypatch, tmp_path):
    fixtures = load_fixtures()[:3]
    applied = []
    crash_on = {fixtures[1].id}

    def apply(f, *a, **k):
        applied.append(f.id)
        if f.id in crash_on:
            raise OSError("emulator went away")
        return ApplyResult(ok=True, error=None, seconds=0.0)

    monkeypatch.setattr(rt, "apply_fixture", apply)
    monkeypatch.setattr(rt, "run_check", lambda q, ctx: CheckResult("pass", "stub"))
    monkeypatch.setattr(rt, "make_backend", lambda _bid: Stub())
    kw = dict(seed=1, apply_timeout=60, deadline=time.monotonic() + 60, workers=1, log=lambda *_: None,
              resume_dir=tmp_path)
    first = rt.run_backend("X-stub", fixtures, ["2.8"], None, **kw)
    assert [x["fixture_id"] for x in first["incomplete"]] == [fixtures[1].id, fixtures[2].id]
    applied.clear()
    crash_on.clear()
    second = rt.run_backend("X-stub", fixtures, ["2.8"], None, **kw)
    assert applied == [fixtures[1].id, fixtures[2].id]  # the finished fixture was not applied again
    assert second["incomplete"] == []
    assert sorted(r["fixture_id"] for r in second["verdicts"]) == sorted(f.id for f in fixtures)
    assert all(r["verdict"] == "pass" for r in second["verdicts"])
