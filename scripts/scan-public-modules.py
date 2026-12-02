"""Run `abt scan iac` on pinned public Terraform module examples (v0.3 verification).

    uv run python scripts/scan-public-modules.py [experiments/v0.3-public-modules.yaml] [--out DIR]

For every repository in the experiment file: shallow-clone the tag into the work
directory, check that HEAD is the pinned commit, then scan each example directory with
the abt CLI (`python -m abt.cli scan iac <dir> --out <out>/<repo>/<example>`). Writes
<out>/summary.json and <out>/summary.md (per example: exit code, seconds, resources in
the plan, fail/pass/na/error, failing items). Re-running skips examples whose
findings.json already exists (resume).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def clone(repo: str, tag: str, commit: str, dest: Path) -> None:
    if not dest.exists():
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", tag, repo, str(dest)], check=True)
    head = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], check=True, capture_output=True,
                          text=True).stdout.strip()
    if head != commit:
        raise SystemExit(f"{repo}@{tag}: HEAD {head} is not the pinned commit {commit}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("experiment", nargs="?", default=str(ROOT / "experiments" / "v0.3-public-modules.yaml"))
    ap.add_argument("--out", default=str(ROOT / "results" / "v0.3-public-modules"))
    ap.add_argument("--src", default=str(ROOT / ".work" / "public-modules"))
    args = ap.parse_args()
    exp = yaml.safe_load(Path(args.experiment).read_text())
    out, src = Path(args.out).resolve(), Path(args.src).resolve()
    out.mkdir(parents=True, exist_ok=True)
    src.mkdir(parents=True, exist_ok=True)
    rows = []
    for r in exp["repos"]:
        name = r["repo"].rstrip("/").split("/")[-1]
        dest = src / f"{name}-{r['tag']}"
        clone(r["repo"], r["tag"], r["commit"], dest)
        for ex in r["examples"]:
            target, odir = dest / "examples" / ex, out / name / ex
            meta_path = odir / "run.json"
            if not (odir / "findings.json").exists():
                t0 = time.monotonic()
                # Run from the examples directory with a relative path, so reports name the
                # example (`complete`), not this machine's directories.
                proc = subprocess.run([sys.executable, "-m", "abt.cli", "scan", "iac", ex, "--out", str(odir.resolve()),
                                       "--stdout", "none"], capture_output=True, text=True, timeout=3600,
                                      cwd=target.parent)
                odir.mkdir(parents=True, exist_ok=True)
                (odir / "stderr.txt").write_text(proc.stderr)
                meta_path.write_text(json.dumps({"exit": proc.returncode, "seconds": round(time.monotonic() - t0, 1)}))
            meta = json.loads(meta_path.read_text())
            row = {"repo": name, "tag": r["tag"], "commit": r["commit"], "example": ex, **meta}
            if (odir / "findings.json").exists():
                f = json.loads((odir / "findings.json").read_text())
                row.update(f["summary"])
                row["resources"] = f["stats"].get("resources_in_plan")
                row["opa_eval_s"] = f["stats"].get("opa_eval_s")
                row["failing"] = sorted({x["cis_id"] for x in f["results"] if x["status"] == "fail"},
                                        key=lambda q: tuple(int(p) for p in q.split(".")))
                row["passing"] = sorted({x["cis_id"] for x in f["results"] if x["status"] == "pass"},
                                        key=lambda q: tuple(int(p) for p in q.split(".")))
                row["undetermined"] = sorted({x["cis_id"] for x in f["results"]
                                              if x["status"] == "na" and x["resources"]},
                                             key=lambda q: tuple(int(p) for p in q.split(".")))
            else:
                row["error"] = (odir / "stderr.txt").read_text()[-600:]
            rows.append(row)
            print(f"{name}/{ex}: exit {row['exit']} in {row['seconds']}s "
                  f"{row.get('fail', '?')} fail {row.get('pass', '?')} pass", flush=True)
    (out / "summary.json").write_text(json.dumps(rows, indent=1) + "\n")
    lines = ["| module@tag | example | exit | s | resources | fail | pass | undecided | n/a | failing items | passing items |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for x in rows:
        lines.append(f"| {x['repo']}@{x['tag']} | {x['example']} | {x['exit']} | {x['seconds']} | {x.get('resources', '-')} | "
                     f"{x.get('fail', '-')} | {x.get('pass', '-')} | {len(x.get('undetermined', []))} | "
                     f"{x.get('na', 0) - len(x.get('undetermined', []))} | "
                     f"{', '.join(x.get('failing', [])) or '-'} | {', '.join(x.get('passing', [])) or '-'} |")
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0 if all(x["exit"] in (0, 1, 3) for x in rows) else 2


if __name__ == "__main__":
    sys.exit(main())
