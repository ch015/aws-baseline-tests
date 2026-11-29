import math

import pytest

from abt.scoring import macro_with_bootstrap, ratio, wilson


def test_wilson_matches_design_power_numbers():
    # DESIGN §6.6: p=0.5 half-widths 0.169 / 0.148 / 0.134 for n = 30 / 40 / 50.
    for n, half in ((30, 0.169), (40, 0.148), (50, 0.134)):
        lo, hi = wilson(n // 2, n)
        assert math.isclose((hi - lo) / 2, half, abs_tol=0.001)


def test_wilson_edges():
    assert wilson(0, 0) is None
    lo, hi = wilson(3, 3)
    assert hi == 1.0 and lo == pytest.approx(0.4385, abs=1e-3)


def test_ratio():
    assert ratio(1, 4)["value"] == 0.25
    assert ratio(0, 0)["value"] is None


def test_bootstrap_is_deterministic_for_a_seed():
    vals = [1.0, 0.5, 1.0, 0.0, 1.0]
    a = macro_with_bootstrap(vals, seed=7, resamples=500)
    b = macro_with_bootstrap(vals, seed=7, resamples=500)
    assert a == b and a["value"] == 0.7
    assert a["bootstrap95"][0] <= 0.7 <= a["bootstrap95"][1]
