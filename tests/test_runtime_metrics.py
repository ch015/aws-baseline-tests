"""Runtime metrics (DESIGN §6.3, §6.4) on hand-built verdicts, and the adjudication form."""

import csv
import json

import pytest

from abt.adjudication import COLUMNS, write_form
from abt.catalog import load_catalog
from abt.runners import record
from abt.runtime import (agreement, attribute_support, cohen_kappa, deviations, stable_text, timing_summary,
                         unverifiable)


def recs(tool, backend, rows):
    return [record(x, q, tool, v, backend=backend) for x, q, v in rows]


def test_kappa_hand_computed():
    # 10 pairs: a says p,p,p,p,p,p,f,f,f,f ; b agrees on 8 (two p→f flips)
    pairs = [("pass", "pass")] * 4 + [("pass", "fail")] * 2 + [("fail", "fail")] * 4
    # po = 0.8; pa(p)=0.6 pb(p)=0.4 -> pe = 0.6*0.4 + 0.4*0.6 = 0.48 ; kappa = 0.32/0.52
    assert cohen_kappa(pairs) == round(0.32 / 0.52, 4)
    assert cohen_kappa([]) is None
    assert cohen_kappa([("pass", "pass")] * 3) == 1.0


def test_agreement_counts_only_decided_pairs_and_reports_comparable_rate():
    v = recs("A", "static", [("x1", "q", "pass"), ("x2", "q", "fail"), ("x3", "q", "na"), ("x4", "q", "error")])
    v += recs("B", "b", [("x1", "q", "pass"), ("x2", "q", "pass"), ("x3", "q", "pass"), ("x4", "q", "fail")])
    a = agreement(v, "A", "B", ["q"])
    assert (a["agreement"]["k"], a["agreement"]["n"]) == (1, 2)
    assert (a["comparable_rate"]["k"], a["comparable_rate"]["n"]) == (2, 4)
    assert a["per_item"]["q"]["disagreements"] == ["x2"]


def test_attribute_support_separates_unsupported_from_not_exercised():
    cat = load_catalog()
    obs = {
        ("x1", "3.2.1"): [  # instance answered without the attribute; clusters never exercised
            {"service": "rds", "api": "DescribeDBInstances", "responded": True, "value_present": False, "exercised": True},
            {"service": "rds", "api": "DescribeDBClusters", "responded": True, "value_present": False, "exercised": False}],
        ("x1", "2.8"): [{"service": "iam", "api": "GetAccountPasswordPolicy", "responded": True,
                         "value_present": True, "exercised": True}],
    }
    s = attribute_support(cat, obs, ["3.2.1", "2.8", "3.3.1"])
    assert s["3.2.1"]["unsupported"] == ["rds:DescribeDBInstances"]
    assert s["3.2.1"]["not_exercised"] == ["rds:DescribeDBClusters"]
    assert (s["3.2.1"]["k"], s["3.2.1"]["n"]) == (0, 1)
    assert (s["2.8"]["k"], s["2.8"]["n"]) == (1, 1)
    assert s["3.3.1"]["n"] == 0 and s["3.3.1"]["not_exercised"] == ["efs:DescribeFileSystems"]


class F:
    def __init__(self, fid, expected):
        self.id, self.expected = fid, expected


def test_deviations_list_only_reviewed_pairs_that_differ():
    cat = load_catalog()
    v = recs("ours-runtime@B", "B", [("x1", "3.3.1", "pass"), ("x2", "3.3.1", "fail"), ("x3", "3.3.1", "error"),
                                     ("x1", "2.8", "fail")])
    fx = [F("x1", {"3.3.1": "pass"}), F("x2", {"3.3.1": "pass"}), F("x3", {"3.3.1": "fail"})]
    d = deviations(v, fx, cat, ["ours-runtime@B"], {"B": {"lineage": "moto", "version": "5.2.6"}})
    assert [(x["fixture_id"], x["expected"], x["observed"]) for x in d] == [("x2", "pass", "fail"), ("x3", "fail", "error")]
    assert d[0]["apis"] == ["efs:DescribeFileSystems"] and d[0]["lineage"] == "moto"


def test_unverifiable_reasons():
    cat = load_catalog()
    t = "ours-runtime@B"
    v = recs(t, "B", [("x1", "3.3.1", "error"), ("x1", "2.8", "pass")])
    support = {t: {"3.3.1": {"supported": [], "unsupported": [], "not_exercised": ["efs:DescribeFileSystems"]},
                   "2.8": {"supported": ["iam:GetAccountPasswordPolicy"], "unsupported": [], "not_exercised": []},
                   "3.2.1": {"supported": [], "unsupported": [], "not_exercised": ["rds:x"]}}}
    u = unverifiable(cat, ["3.3.1", "2.8", "3.2.1"], v, [t], support)
    assert u["implemented_items"] == {"3.3.1": {t: ["no fixture reached a pass/fail runtime verdict"]}}
    assert u["not_exercised"] == {"3.2.1": [t]}
    assert "2.8" not in u["catalog_items"]
    assert u["catalog_items"]["2.11"].startswith("time dependent")
    assert sum(u["catalog_reason_counts"].values()) == len(cat.ids()) - 3


def test_timing_estimate_is_mean_times_planned_count():
    per = {"B": {"startup_s": 1.0, "workers": 2, "wall_s": 9.0, "timing": [
        {"fixture_id": "a", "reset_s": 1, "apply_s": 6, "check_s": 1, "deploy_ok": True},
        {"fixture_id": "b", "reset_s": 1, "apply_s": 2, "check_s": 1, "deploy_ok": True}]}}
    t = timing_summary(per, 350)["B"]
    assert t["mean_per_fixture_s"] == 6.0
    assert t["estimate_planned_total_s"] == 1.0 + 6.0 * 350
    assert t["estimate_planned_wall_s"] == 1.0 + 6.0 * 350 / 2


def _results(tmp_path):
    scores = {"run_id": "r-1", "runtime": {"static_runtime_agreement": {"ours-runtime@B": {"per_item": {
        "3.3.1": {"disagreements": ["efs/m-enc-unset"]}, "2.8": {"disagreements": []}}}}}}
    devs = [{"backend": "B", "cis_id": "3.2.3", "fixture_id": "rds/x", "expected": "fail", "observed": "pass",
             "detail": "1 instance(s) ok"}]
    verdicts = [
        {"tool": "ours-static", "fixture_id": "efs/m-enc-unset", "cis_id": "3.3.1", "verdict": "na"},
        {"tool": "ours-runtime@B", "fixture_id": "efs/m-enc-unset", "cis_id": "3.3.1", "verdict": "fail",
         "reason": "unencrypted: fs-1"},
        {"tool": "ours-static", "fixture_id": "rds/x", "cis_id": "3.2.3", "verdict": "fail"}]
    (tmp_path / "scores.json").write_text(json.dumps(scores))
    (tmp_path / "deviations.json").write_text(json.dumps(devs))
    (tmp_path / "verdicts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in verdicts))
    return tmp_path


def test_adjudication_form_is_blank_and_marked_incomplete(tmp_path):
    path = write_form(_results(tmp_path))
    first, *rest = path.read_text().splitlines()
    assert first.startswith("# status: INCOMPLETE")
    rows = list(csv.DictReader(rest))
    assert [r["kind"] for r in rows] == ["deviation", "static-runtime-disagreement"]
    assert rows[0]["static"] == "fail" and rows[1]["runtime"] == "fail" and rows[1]["static"] == "na"
    for r in rows:
        assert r["decision"] == r["reviewer"] == r["reviewed_on"] == r["evidence"] == ""
    assert list(rows[0]) == list(COLUMNS)


def test_adjudication_form_never_overwrites(tmp_path):
    write_form(_results(tmp_path))
    with pytest.raises(RuntimeError):
        write_form(tmp_path)


def test_a_backend_that_does_not_start_is_recorded_not_fatal(tmp_path):
    from abt.fixtures import load_fixtures
    from abt.runtime import run_backend

    class Broken:
        id, lineage, endpoint = "X-broken", "none", None

        def start(self):
            raise RuntimeError("daemon not answering")

        def stop(self):
            pass

        def info(self):
            return {"id": self.id, "lineage": self.lineage}

    import abt.runtime as rt
    fixtures = load_fixtures()[:3]
    orig = rt.make_backend
    rt.make_backend = lambda _bid: Broken()
    try:
        out = run_backend("X-broken", fixtures, ["2.8", "3.3.1"], tmp_path, seed=1, apply_timeout=1,
                          deadline=1e18, workers=2, log=lambda *_: None)
    finally:
        rt.make_backend = orig
    assert len(out["verdicts"]) == 6 and {r["verdict"] for r in out["verdicts"]} == {"error"}
    assert all(not d["ok"] for d in out["deploy"].values())
    assert out["start_errors"] == ["backend did not start: RuntimeError: daemon not answering"]


def test_floci_start_retries_a_port_race(monkeypatch):
    from abt import backends

    calls = []

    def fake_docker(self, *args, timeout=600.0):
        calls.append(args)
        if args[0] == "run" and sum(1 for c in calls if c[0] == "run") == 1:
            raise RuntimeError("docker run failed: ... failed to bind host port 127.0.0.1:1/tcp: address already in use")
        if args[0] == "port":
            return f"127.0.0.1:{self.host_port}\n"
        return ""

    monkeypatch.setattr(backends.FlociDocker, "_docker", fake_docker)
    monkeypatch.setattr(backends.FlociDocker, "_http_ready", lambda self, timeout: None)
    monkeypatch.setattr(backends, "docker_cli", lambda: "true")
    monkeypatch.setattr(backends.subprocess, "run", lambda *a, **k: type("P", (), {"returncode": 0})())
    monkeypatch.setattr(backends.time, "sleep", lambda s: None)
    ports = iter([40001, 40002])
    monkeypatch.setattr(backends, "_free_loopback_port", lambda: next(ports))
    b = backends.FlociDocker()
    b.start()
    runs = [c for c in calls if c[0] == "run"]
    assert len(runs) == 2 and b.endpoint == "http://127.0.0.1:40002"
    assert "127.0.0.1:40002:4566" in runs[1]


def test_emulator_generated_ids_are_removed_from_compared_outputs():
    from abt.runtime import stable_text

    a = stable_text("no instance profile on i-3add55e0fd4396ece; RequestID: OCRRqPKsk5R5HE9b, x")
    b = stable_text("no instance profile on i-bdb3835fbf59b052d; RequestID: E9baK6kVrLHHipH7, x")
    assert a == b == "no instance profile on i-<id>; RequestID: <id>, x"
    assert stable_text("unencrypted: fs-2ffbba04") == "unencrypted: fs-<id>"
    assert stable_text("RequestID: 6f1dc530-35c8-4b18-aa2d-988d7bc825eb, api") == "RequestID: <id>, api"
    # logical names written by the fixtures stay as they are
    assert stable_text("direct policies on abt-alice; bucket abt-fixture-data") == \
        "direct policies on abt-alice; bucket abt-fixture-data"


def test_container_cleanup_never_raises_on_a_hung_daemon(monkeypatch):
    import subprocess as sp

    from abt import backends

    def hang(*_a, **_k):
        raise sp.TimeoutExpired(cmd="docker rm", timeout=120)

    monkeypatch.setattr(backends, "docker_cli", lambda: "docker")
    monkeypatch.setattr(backends.subprocess, "run", hang)
    b = backends.MotoDocker()
    b.started = True
    b.stop()  # must not raise
    assert [c["name"] for c in b.cleanup_failed] == [b.name] and b.started is False


def test_cleanup_failure_with_an_exit_code_is_recorded(monkeypatch):
    """Review IMPL-v0.2 m-03: the daemon answered but `docker rm` failed."""
    import subprocess as sp

    from abt import backends

    def failing(cmd, **_k):
        return sp.CompletedProcess(cmd, 1, "", "error during connect: context deadline exceeded")

    monkeypatch.setattr(backends, "docker_cli", lambda: "docker")
    monkeypatch.setattr(backends.subprocess, "run", failing)
    b = backends.MotoDocker()
    b.started = True
    b.stop()
    assert [c["name"] for c in b.cleanup_failed] == [b.name]
    assert "context deadline exceeded" in b.cleanup_failed[0]["error"]


def test_already_removed_container_is_not_a_cleanup_failure(monkeypatch):
    import subprocess as sp

    from abt import backends

    monkeypatch.setattr(backends, "docker_cli", lambda: "docker")
    monkeypatch.setattr(backends.subprocess, "run",
                        lambda cmd, **_k: sp.CompletedProcess(cmd, 1, "", "Error: No such container: x"))
    b = backends.MotoDocker()
    b.started = True
    b.stop()
    assert b.cleanup_failed == []


def test_cleanup_failures_are_per_backend_and_outside_compared_files(monkeypatch):
    """Review IMPL-v0.2 m-04: no process-wide list leaks into a later run's scores.json."""
    import subprocess as sp

    from abt import backends

    monkeypatch.setattr(backends, "docker_cli", lambda: "docker")
    monkeypatch.setattr(backends.subprocess, "run",
                        lambda cmd, **_k: sp.CompletedProcess(cmd, 1, "", "daemon gone"))
    first, second = backends.MotoDocker(), backends.MotoDocker()
    first.started = True
    first.stop()
    assert not hasattr(backends, "CLEANUP_FAILED")
    assert second.cleanup_failed == []
    import abt.runtime_report as rr
    import inspect
    assert "containers_not_removed" not in inspect.getsource(rr)


@pytest.mark.parametrize("name", ["abt-db-primary01", "abt-r-readonly1", "db-primary01", "abt-fs-archive01",
                                  "cluster-reporting1", "i-reader-0001"])
def test_logical_names_with_id_like_prefixes_are_kept(name):
    """Review IMPL-v0.2 m-05: only emulator id formats are masked, not hyphenated names."""
    assert stable_text(f"unencrypted: {name}") == f"unencrypted: {name}"


@pytest.mark.parametrize("raw,masked", [
    ("i-01a59e868901727d9", "i-<id>"), ("i-7fbab879", "i-<id>"), ("fs-000ecd5e", "fs-<id>"),
    ("fs-3abe9c7fd4bb4b3a9", "fs-<id>"), ("db-M5ENSHXFPU6XHZ4G4ZEI5QIO2U", "db-<id>"),
    ("db-CB2D03793EFD459BBB755ED6", "db-<id>"), ("cluster-ABCDEFGHIJKLMNOPQRSTUVWXYZ", "cluster-<id>")])
def test_emulator_id_formats_are_masked(raw, masked):
    assert stable_text(f"no instance profile on {raw}") == f"no instance profile on {masked}"


@pytest.mark.parametrize("cls_name", ["MotoDocker", "FlociDocker"])
def test_docker_backend_identity_names_the_platform_image_and_engine(monkeypatch, cls_name):
    """Review IMPL-v0.2 m-07: the index digest alone does not say which platform image ran."""
    import subprocess as sp

    from abt import backends

    def fake(cmd, **_k):
        if cmd[1:3] == ["image", "inspect"]:
            return sp.CompletedProcess(cmd, 0, "sha256:" + "a" * 64 + " linux/arm64\n", "")
        if cmd[1] == "version":
            return sp.CompletedProcess(cmd, 0, "29.9.2\n", "")
        raise AssertionError(cmd)

    monkeypatch.setattr(backends, "docker_cli", lambda: "docker")
    monkeypatch.setattr(backends.subprocess, "run", fake)
    info = getattr(backends, cls_name)().info()
    assert info["image_id"] == "sha256:" + "a" * 64
    assert info["platform"] == "linux/arm64"
    assert info["docker_server_version"] == "29.9.2"
    assert info["platform_digest"] == backends.load_emulators_lock()[info["id"]]["platform_digests"]["linux/arm64"]
