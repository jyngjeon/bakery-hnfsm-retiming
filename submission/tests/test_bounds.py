"""Tests for analytical makespan lower bounds."""

from bakery.bounds import compute_makespan_lower_bounds
from bakery.paths import REPO_ROOT, processed_json


def test_table1_example_lower_bound():
    path = REPO_ROOT / "tests" / "data" / "paper-table1-example.json"
    lb = compute_makespan_lower_bounds(path)
    assert lb["overall_lb"] == 244
    assert lb["max_group_span"]["lb"] == 244


def test_bk15_and_bk50_bounds_valid():
    bk15 = compute_makespan_lower_bounds(processed_json("BK15"))
    assert bk15["overall_lb"] == 415
    assert bk15["overall_lb"] <= 471
    assert bk15["bottleneck"]["kind"] == "oven_pool"

    bk50 = compute_makespan_lower_bounds(processed_json("BK50"))
    assert bk50["overall_lb"] == 680
    assert bk50["overall_lb"] <= 931
    assert bk50["bottleneck"]["kind"] == "employee_shift"
