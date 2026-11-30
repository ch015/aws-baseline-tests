"""Blank adjudication form for a runtime run (docs/adjudication.md).

abt never fills in a decision. The form lists every deviation (runtime verdict differs
from the reviewed expectation) and every static–runtime disagreement, with empty
decision columns for a person to complete.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

DECISIONS = ("emulator-deviation", "expectation-error", "fixture-error", "runtime-check-error",
             "static-policy-error", "out-of-scope")
COLUMNS = ("case_id", "kind", "backend", "cis_id", "fixture_id", "expected", "static", "runtime",
           "detail", "decision", "evidence", "reviewer", "reviewed_on")


def _verdicts(results: Path) -> dict[tuple[str, str, str], dict]:
    out = {}
    for line in (results / "verdicts.jsonl").read_text().splitlines():
        r = json.loads(line)
        out[(r["tool"], r["fixture_id"], r["cis_id"])] = r
    return out


def form_rows(results: Path) -> list[dict]:
    scores = json.loads((results / "scores.json").read_text())
    devs = json.loads((results / "deviations.json").read_text())
    verdicts = _verdicts(results)

    def static(fid, q):
        r = verdicts.get(("ours-static", fid, q))
        return r["verdict"] if r else ""

    rows = []
    for d in devs:
        rows.append({"kind": "deviation", "backend": d["backend"], "cis_id": d["cis_id"],
                     "fixture_id": d["fixture_id"], "expected": d["expected"],
                     "static": static(d["fixture_id"], d["cis_id"]), "runtime": d["observed"],
                     "detail": d["detail"]})
    for tool, a in scores["runtime"]["static_runtime_agreement"].items():
        backend = tool.split("@", 1)[1]
        for q, per in a["per_item"].items():
            for fid in per["disagreements"]:
                r = verdicts[(tool, fid, q)]
                rows.append({"kind": "static-runtime-disagreement", "backend": backend, "cis_id": q,
                             "fixture_id": fid, "expected": "", "static": static(fid, q),
                             "runtime": r["verdict"], "detail": r.get("reason", "")})
    rows.sort(key=lambda r: (r["kind"], r["backend"], r["cis_id"], r["fixture_id"]))
    for i, r in enumerate(rows, 1):
        r.update({"case_id": f"{scores['run_id']}#{i}", "decision": "", "evidence": "",
                  "reviewer": "", "reviewed_on": ""})
    return rows


def write_form(results: Path) -> Path:
    rows = form_rows(results)
    path = results / "adjudication.csv"
    if path.exists():
        raise RuntimeError(f"{path} exists; it may hold decisions. Move it away first.")
    with path.open("w", newline="") as fh:
        fh.write(f"# status: INCOMPLETE. decision is one of: {', '.join(DECISIONS)}. See docs/adjudication.md\n")
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in COLUMNS})
    return path
