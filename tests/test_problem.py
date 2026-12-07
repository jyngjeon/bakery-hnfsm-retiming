"""BakerySchedulingProblem: B0 (decoder only) and P1 (decoder + Retiming)."""

import pytest
from jmetal.core.solution import FloatSolution

from bakery.checker import verify_schedule
from bakery.decoder import hnfsm_decode
from bakery.paths import processed_json
from bakery.problem import BakerySchedulingProblem


def _solution_for_order(problem, order):
    """Real vector whose SPV order is `order` (smallest value first)."""
    n = problem.number_of_variables()
    sol = FloatSolution(problem.lower_bound, problem.upper_bound, 2)
    pos = {g: i for i, g in enumerate(problem.inst["group_ids"])}
    x = [0.0] * n
    for rank, g in enumerate(order):
        x[pos[g]] = (rank + 0.5) / n
    sol.variables = x
    assert problem.decode(sol.variables) == list(order)
    return sol


@pytest.mark.parametrize("name, b0, p1", [("BK15", (519, 273), (519, 272)),
                                          ("BK50", (1277, 3646), (1277, 3594))])  # after TODO B2
def test_b0_p1_natural_order(name, b0, p1):
    path = processed_json(name)
    base = BakerySchedulingProblem(path)
    ret = BakerySchedulingProblem(path, retiming={})
    order = base.inst["group_ids"]
    assert tuple(base.evaluate(_solution_for_order(base, order)).objectives) == b0
    assert tuple(ret.evaluate(_solution_for_order(ret, order)).objectives) == p1
    ms, oi, sched, res = ret.schedule(order)
    assert (ms, oi) == p1 and res.moved
    assert verify_schedule(path, sched, ms, oi)["is_valid"]
    # B0 schedule() is the plain decoder output
    assert base.schedule(order)[:2] == hnfsm_decode(base.inst, order)[:2]


def test_p1_never_worse_than_b0_and_rejects_m2():
    path = processed_json("BK15")
    base = BakerySchedulingProblem(path)
    ret = BakerySchedulingProblem(path, retiming={"boundary_only": False, "preserve_order": True})
    order = list(reversed(base.inst["group_ids"]))
    b = base.schedule(order)[:2]
    p = ret.schedule(order)[:2]
    assert p[0] <= b[0] and p[1] <= b[1]
    with pytest.raises(ValueError):
        BakerySchedulingProblem(path, retiming={}, oidt="m2")
