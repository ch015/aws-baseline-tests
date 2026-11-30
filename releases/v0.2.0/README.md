# v0.2.0 runtime results

Every runtime number in the top-level README and in DESIGN.md §13 comes from one of these
runs. Each directory is a copy of `results/<run_id>/` as `abt runtime run` wrote it at
commit `d041efd` on 2026-11-30, on one development machine (macOS arm64, Rancher Desktop
Docker Engine 29.9.2). Only one emulator container ran at a time.

| run_id | command | fixtures |
|---|---|---|
| `v0.2-runtime-18fdb06c4cae` | `uv run abt runtime run experiments/v0.2-runtime.yaml --backend B-moto-pypi` | 53 (all) |
| `v0.2-runtime-docker-sample-ed14c969ace9` | `uv run abt runtime run experiments/v0.2-runtime-docker-sample.yaml --backend B-moto-docker` | 46 |
| `v0.2-runtime-floci-sample-13500c53e4fb` | `uv run abt runtime run experiments/v0.2-runtime-floci-sample.yaml` | 28 |

Files: `verdicts.jsonl`, `scores.json`, `deviations.json` and `report.md` are the
determinism outputs (DESIGN §6.5). The same inputs must reproduce them byte for byte, and
`run_id` is a hash of those inputs. `timing.json`, `timing.md` and `manifest.json` record
this machine's timings, host and git state, so they differ from run to run.

To check a run, run its command in a fresh clone and compare with `cmp`. The run writes to
`results/<same run_id>/`. A different `run_id` means some input differs, for example the
Python version, the OPA or OpenTofu binary, or the emulator platform image.

These are emulator results. Agreement here is between emulators and with the reviewed
expectations, not with AWS. Nobody has adjudicated the deviations yet (docs/adjudication.md).
