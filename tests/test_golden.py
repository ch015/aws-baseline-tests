"""M-05: the sample run must reproduce the committed golden scores (run_id excluded).

When a change is meant to move the numbers, regenerate the golden file in the same
commit and explain the change in the commit message:
    uv run abt run experiments/v0.1-static.yaml
    then copy results/<run_id>/scores.json without "run_id" to tests/golden/.
"""

import json

from abt.paths import ROOT
from abt.run import run_experiment

GOLDEN = ROOT / "tests" / "golden" / "v0.1-static.scores.json"


def test_sample_run_matches_golden_scores(opa_path, tmp_path):
    out = run_experiment(ROOT / "experiments" / "v0.1-static.yaml", out_root=tmp_path)
    scores = json.loads((out / "scores.json").read_text())
    scores.pop("run_id")
    assert scores == json.loads(GOLDEN.read_text())
