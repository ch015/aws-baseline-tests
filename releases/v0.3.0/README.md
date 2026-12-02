# v0.3.0 results

Files behind the v0.3 numbers in the top-level README, DESIGN.md §13 and
docs/verification.md. All runs on one development machine (macOS arm64, Rancher Desktop
Docker Engine 29.9.2), one emulator container at a time. Nothing here was run against a
real AWS account.

## Research run: all fixtures on Moto and Floci

| run_id | command | commit | fixtures | wall |
|---|---|---|---|---|
| `v0.3-runtime-pairs-18c6c9873b3d` | `uv run abt runtime run experiments/v0.3-runtime-pairs.yaml` | `63cffba` | 53 on B-moto-pypi (4 workers) and C-floci-docker (1 worker) | 49 min 28 s |

Moto–Floci independent pair agreement 0.96 (163/170), κ 0.9065. E_strict: 2.8, 2.9,
2.13, 2.16, 3.1.1, 3.2.1, 3.2.2, 3.3.1; E_lenient only: 2.14, 3.1.4, 3.2.3.

`verdicts.jsonl`, `scores.json`, `deviations.json` and `report.md` are the determinism
outputs (DESIGN §6.5); `timing.*` and `manifest.json` record this machine and differ
between runs. `run_id` hashes every input including the abt code, so a different commit
gives a different `run_id`. Agreement here is between emulators and with the reviewed
expectations, not with AWS; nobody has adjudicated the deviations yet.

## Real-use checks

Re-run on 2026-12-03 at commit `dca6e31`, after the implementation review fixes
(docs/verification.md §5); verdicts are the same as the first run, timings differ.

- `public-modules/`: `abt scan iac` on 14 pinned terraform-aws-modules examples
  (`uv run python scripts/scan-public-modules.py`). Per example `report.md`,
  `findings.json`, `findings.sarif`; `summary.md` and `summary.json` for all. The
  `vpc/complete` example has no files: its plan failed (Moto lacks the API one of its data
  sources needs), see summary.json.
- `account-verify/<backend>/` (B-moto-pypi, B-moto-docker, C-floci-docker; Floci 33/33, Moto 28/33): `abt verify account --backend <id>`: the demo account
  (examples/account-demo) applied to the emulator and scanned through the read-only
  session; `comparison.md` lists every item with the expected and the observed verdict.
