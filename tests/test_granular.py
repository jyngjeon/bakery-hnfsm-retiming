"""Regression tests for Stage 3 analysis defects, without running a MOEA."""
import runpy

import numpy as np
import pandas as pd
import pytest

from bakery.paths import REPO_ROOT


@pytest.fixture(scope="module")
def analysis():
    return runpy.run_path(str(REPO_ROOT / "experiments/stage3-granular.py"))


def test_late_operation_crossing_is_detected_when_group_first_st_is_unchanged(analysis):
    rows = [(1, 1, 3, 67, 69), (1, 1, 4, 69, 70),
            (13, 1, 1, 32, 33), (13, 1, 4, 72, 73), (13, 1, 5, 73, 75)]
    before = pd.DataFrame(rows, columns=["g", "p", "s", "ST", "CT"])
    before["assigned_l"] = 3
    before["assigned_k"] = np.nan
    after = before.copy()
    after.loc[after.g == 1, ["ST", "CT"]] += 10
    result = analysis["_resource_order_changed"](before, after, 1, {"machines": {}})
    assert result["changed"] and result["crossing_operation_pairs"] == 4
    assert result["swaps"] == ["l=3:g13"]
    assert (before.groupby("g").ST.min().sort_values().index.tolist()
            == after.groupby("g").ST.min().sort_values().index.tolist())
    assert not analysis["_resource_order_changed"](before, before, 1, {"machines": {}})["changed"]
    # UNLIMITED resources have no exclusion order.
    before["assigned_k"], after["assigned_k"] = 1, 1
    before["assigned_l"], after["assigned_l"] = np.nan, np.nan
    assert not analysis["_resource_order_changed"](
        before, after, 1, {"machines": {1: {"machine_type": "UNLIMITED"}}})["changed"]


def test_official_holm_and_lower_is_better_wins(analysis, tmp_path):
    np.testing.assert_allclose(analysis["_holm"]([0.005859375, 0.005859375]), [0.01171875] * 2)
    np.testing.assert_allclose(analysis["_holm"]([0.375, 0.6953125]), [0.75] * 2)
    result = analysis["_effect_ci"]([1, 2, 4, 6], [2, 2, 3, 8], np.random.default_rng(42),
                                     n_boot=100, higher_is_better=False)
    assert (result["wins"], result["losses"], result["ties"]) == (2, 1, 1)
    assert result["mean_diff"] == -0.5  # effect-size sign remains P1 minus B0
    assert "approx_n_80_power" not in result
    rows = []
    for instance in ("BK15", "BK50"):
        for seed in range(1, 11):
            for variant, budget in (("B0", "evals"), ("P1", "evals"), ("P1", "time")):
                rows.append({"instance": instance, "seed": seed, "variant": variant, "budget": budget,
                             "HV": seed + (1 if variant == "P1" else 0),
                             "min_oidt": 10 - (1 if variant == "P1" else 0), "min_makespan": 8})
    primary = analysis["_primary_comparisons"](pd.DataFrame(rows), tmp_path)
    assert len(primary) == 12
    for row in primary:
        assert row["wins"] + row["losses"] + row["ties"] == 10
        assert ("holm_p" in row) == (row["metric"] == "HV")
        if row["metric"] == "min_oidt":
            assert (row["wins"], row["losses"], row["ties"]) == (10, 0, 0)
