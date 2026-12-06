"""bakery.algorithms: the five Table 5 algorithms run, count generations alike and snapshot result()."""

import random

import numpy as np
import pytest
from jmetal.util.termination_criterion import StoppingByEvaluations

from bakery.algorithms import ALGORITHMS, table5_algorithm
from bakery.checker import verify_schedule
from bakery.decoder import hnfsm_decode
from bakery.nsga2 import table5_nsga2
from bakery.paths import processed_json
from bakery.problem import BakerySchedulingProblem

GENS = 6


def _run(name, seed=1):
    random.seed(seed)
    np.random.seed(seed)
    problem = BakerySchedulingProblem(processed_json("BK15"))
    algo = table5_algorithm(name, problem, StoppingByEvaluations(GENS * 50), generations=GENS,
                            snapshot_generations=[1, 3, GENS])
    algo.run()
    return problem, algo


@pytest.mark.parametrize("name", ALGORITHMS)
def test_generations_snapshots_and_valid_front(name):
    problem, algo = _run(name)
    # initial population = generation 1, 50 evaluations per generation for every algorithm
    assert problem.eval_count == algo.evaluations == GENS * 50
    assert [t["generation"] for t in algo.trace] == list(range(1, GENS + 1))
    assert sorted(algo.snapshots) == [1, 3, GENS]
    front = algo.snapshots[GENS]["solutions"]
    assert front
    pts = [(ms, oi) for _, ms, oi in front]
    assert not any(a[0] <= b[0] and a[1] <= b[1] and a != b for a in pts for b in pts)
    x, ms, oi = front[0]
    order = problem.decode(x)
    assert hnfsm_decode(problem.inst, order)[:2] == (ms, oi)
    sched = hnfsm_decode(problem.inst, order, return_schedule=True)[2]
    assert verify_schedule(processed_json("BK15"), sched, ms, oi)["is_valid"]


@pytest.mark.parametrize("name", ALGORITHMS)
def test_seeded_runs_repeat(name):
    a = _run(name)[1].snapshots[GENS]["solutions"]
    b = _run(name)[1].snapshots[GENS]["solutions"]
    assert [(ms, oi) for _, ms, oi in a] == [(ms, oi) for _, ms, oi in b]


def test_table5_coefficients():
    problem = BakerySchedulingProblem(processed_json("BK15"))
    term = StoppingByEvaluations(50)
    smpso = table5_algorithm("SMPSO", problem, term, generations=1)
    assert (smpso.c1_min, smpso.c1_max, smpso.c2_min, smpso.c2_max) == (1.0, 2.5, 1.0, 2.5)
    assert smpso.min_weight == smpso.max_weight == 0.2
    omopso = table5_algorithm("OMOPSO", problem, term, generations=300)
    assert (omopso.c1_min, omopso.c1_max, omopso.weight_min, omopso.weight_max) == (1.5, 2.0, 0.1, 0.5)
    assert omopso.non_uniform_mutation.max_iterations == 300
    gde3 = table5_algorithm("GDE3", problem, term, generations=1)
    assert (gde3.crossover_operator.CR, gde3.crossover_operator.F) == (1.0, 0.4)
    with pytest.raises(ValueError):
        table5_algorithm("MOEA/D", problem, term, generations=1)


def test_nsga2_entry_points_agree():
    random.seed(1)
    np.random.seed(1)
    problem = BakerySchedulingProblem(processed_json("BK15"))
    algo = table5_nsga2(problem, StoppingByEvaluations(GENS * 50), snapshot_generations=[GENS])
    algo.run()
    old = [(ms, oi) for _, ms, oi in algo.snapshots[GENS]["solutions"]]
    new = [(ms, oi) for _, ms, oi in _run("NSGA-II")[1].snapshots[GENS]["solutions"]]
    assert old == new
