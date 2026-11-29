"""M-05: the fixed verdict rules of DESIGN §6.2, checked against hand calculations.
M-01: per-tool Q_v excludes items the tool has no check for.
M-08: metrics listed in DESIGN §6.1/§6.2/§6.6."""

import pytest

from abt.catalog import Catalog
from abt.scoring import ItemSets, accuracy, compare_tools, coverage, holm, sign_test


def entry(q, cls=("S-state",), section=2, level="Level 1", partial=None, td=False, implemented=True):
    return {"id": q, "section": section, "profile": level, "class": list(cls), "time_dependent": td,
            "partial": partial, "implemented": {"static": implemented, "runtime": False}}


CAT = Catalog({"1.1": entry("1.1"), "1.2": entry("1.2"), "1.3": entry("1.3")})
SETS = ItemSets(
    negatives={"1.1": ["n1", "n2", "n3"], "1.2": ["m1", "m2", "m3"], "1.3": ["k1", "k2", "k3"]},
    positives={"1.1": ["p1", "p2"], "1.2": ["p3"], "1.3": ["q1", "q2"]},
    multi=["x"],
    multi_affected={"x": ["1.1", "1.3"]},
)


def verdicts(tool="t"):
    table = {
        ("n1", "1.1"): "fail", ("n2", "1.1"): "na", ("n3", "1.1"): "error",
        ("p1", "1.1"): "pass", ("p2", "1.1"): "error",
        ("m1", "1.2"): "fail", ("m2", "1.2"): "fail", ("m3", "1.2"): "fail", ("p3", "1.2"): "pass",
        ("k1", "1.3"): "fail", ("k2", "1.3"): "fail", ("k3", "1.3"): "fail",
        ("q1", "1.3"): "pass", ("q2", "1.3"): "na",
        ("x", "1.1"): "fail", ("x", "1.3"): "na",
    }
    return [{"tool": tool, "fixture_id": f, "cis_id": q, "verdict": v} for (f, q), v in table.items()]


@pytest.fixture
def acc():
    return accuracy(CAT, SETS, verdicts(), "t", seed=1, resamples=200)


def test_vdr_counts_only_fail_and_keeps_na_error_in_denominator(acc):
    it = acc["items"]["1.1"]
    assert (it["VDR"]["k"], it["VDR"]["n"]) == (1, 3)
    assert (it["VDR_error_as_fail"]["k"], it["VDR_error_as_fail"]["n"]) == (2, 3)


def test_fpr_ignores_na_error_but_sensitivity_counts_error(acc):
    it = acc["items"]["1.1"]
    assert (it["FPR"]["k"], it["FPR"]["n"]) == (0, 2)
    assert (it["FPR_error_as_fail"]["k"], it["FPR_error_as_fail"]["n"]) == (1, 2)


def test_abstain_counts_na_and_error_over_both_sets(acc):
    it = acc["items"]["1.1"]
    assert (it["Abstain"]["k"], it["Abstain"]["n"]) == (3, 5)


def test_items_below_minimum_counts_leave_q_v(acc):
    assert acc["Q_v"] == ["1.1", "1.3"]          # 1.2 has |P| = 1
    assert acc["excluded_min_counts"] == ["1.2"]


def test_vc_and_relaxed_vc(acc):
    assert (acc["VC"]["k"], acc["VC"]["n"]) == (1, 2)          # only 1.3 is VDR=1, FPR=0
    assert (acc["VC_0.9"]["k"], acc["VC_0.9"]["n"]) == (1, 2)


def test_micro_averages_pool_fixtures(acc):
    assert (acc["micro_VDR"]["k"], acc["micro_VDR"]["n"]) == (4, 6)
    assert (acc["micro_FPR"]["k"], acc["micro_FPR"]["n"]) == (0, 4)


def test_vdr_multi(acc):
    assert acc["VDR_multi"]["1.1"]["value"] == 1.0
    assert acc["VDR_multi"]["1.3"]["value"] == 0.0


def test_uncovered_items_are_reported_not_scored():
    a = accuracy(CAT, SETS, verdicts(), "t", seed=1, resamples=200, covered={"1.3"})
    assert a["Q_v"] == ["1.3"]
    assert a["not_covered"] == ["1.1"]           # 1.2 is already out on minimum counts
    assert (a["VC"]["k"], a["VC"]["n"]) == (1, 1)


def test_bootstrap_interval_by_hand():
    from abt.scoring import macro_with_bootstrap

    assert macro_with_bootstrap([1.0, 1.0, 1.0], seed=3, resamples=500)["bootstrap95"] == (1.0, 1.0)
    # n=2 values {0,1}: resample means are 0 (p=.25), .5 (p=.5), 1 (p=.25); 2.5%/97.5% -> 0 and 1.
    assert macro_with_bootstrap([0.0, 1.0], seed=3, resamples=2000)["bootstrap95"] == (0.0, 1.0)


def test_sign_test_and_holm():
    assert sign_test([0.5, 0.2, 0.1, 0.0]) == {"positive": 3, "negative": 0, "ties": 1, "p_two_sided": 0.25}
    assert holm([0.01, 0.04, 0.03]) == [0.03, 0.06, 0.06]


def test_compare_tools_uses_common_items():
    a = accuracy(CAT, SETS, verdicts("a"), "a", seed=1, resamples=200)
    b = accuracy(CAT, SETS, verdicts("b"), "b", seed=1, resamples=200, covered={"1.3"})
    cmp = compare_tools(a, b, seed=1, resamples=200)
    assert cmp["items"] == ["1.3"]
    assert cmp["VDR_diff"]["value"] == 0.0


def test_coverage_breakdowns_and_partial_weight():
    cat = Catalog({
        "2.1": entry("2.1", section=2, level="Level 1"),
        "2.2": entry("2.2", section=2, level="Level 2", partial="single region only"),
        "3.1": entry("3.1", cls=("R",), section=3, level="Level 1", implemented=False),
    })
    cov = coverage(cat)["all"]
    assert cov["rac_strict_v01_static_only"]["k"] == 2
    assert cov["rac_strict_v01_static_only_partial_weighted"]["value"] == pytest.approx(1.5 / 3, abs=1e-4)
    assert cov["by_section"]["2"]["rac_strict_v01_static_only"]["k"] == 2
    assert cov["by_level"]["Level 2"]["rac_strict_v01_static_only"]["n"] == 1
