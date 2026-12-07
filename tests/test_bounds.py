"""Tests for analytical makespan lower bounds (src/bakery/bounds.py)."""

from bakery.bounds import compute_makespan_lower_bounds
from bakery.paths import REPO_ROOT, processed_json


def test_table1_example_lower_bound():
    path = REPO_ROOT / "tests" / "data" / "paper-table1-example.json"
    lb = compute_makespan_lower_bounds(path)
    # Table 1 example optimal makespan is 244; analytical LB must be <= 244
    assert lb["overall_lb"] == 244
    assert lb["max_group_span"]["lb"] == 244


def test_bk15_and_bk50_bounds_valid():
    bk15 = compute_makespan_lower_bounds(processed_json("BK15"))
    # BK15 CP-SAT optimal makespan is 471; Oven B (k=10) gives 415
    assert bk15["overall_lb"] == 415
    assert bk15["overall_lb"] <= 471
    assert bk15["bottleneck"]["kind"] == "oven_pool"

    bk50 = compute_makespan_lower_bounds(processed_json("BK50"))
    # BK50 shift-aware employee capacity gives 680 (678 before TODO B2 added one
    # Manual operation), tighter than CP-SAT 600s best_bound 547
    assert bk50["overall_lb"] == 680
    assert bk50["overall_lb"] <= 931
    assert bk50["bottleneck"]["kind"] == "employee_shift"
