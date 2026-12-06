"""NSGA-II with the paper's Table 5 settings and front snapshots.

SnapshotNSGAII is the class used in experiments/stage2-nsga2.py, moved here so
other experiments (stage3-b0-p1.py) can reuse it with the same behaviour.
"""

from __future__ import annotations

import time

import numpy as np
from jmetal.algorithm.multiobjective import NSGAII
from jmetal.operator.crossover import SBXCrossover
from jmetal.operator.mutation import PolynomialMutation
from jmetal.util.solution import get_non_dominated_solutions

from bakery.decoder import INFEASIBLE


class SnapshotNSGAII(NSGAII):
    """NSGA-II that records the nondominated front at given generations and a per-generation trace."""

    def __init__(self, *a, snapshot_generations=(), **kw):
        super().__init__(*a, **kw)
        self.snap_evals = {g * self.population_size: g for g in snapshot_generations}
        self.snapshots, self.trace = {}, []
        self.t0 = None

    def init_progress(self):
        self.t0 = time.time()
        super().init_progress()
        self._record()

    def update_progress(self):
        super().update_progress()
        self._record()

    def _record(self):
        objs = np.array([s.objectives for s in self.solutions])
        feas = objs[objs[:, 0] < INFEASIBLE]
        gen = self.evaluations // self.population_size
        self.trace.append({"generation": gen, "evaluations": self.evaluations,
                           "elapsed_s": round(time.time() - self.t0, 2),
                           "min_makespan": float(feas[:, 0].min()) if len(feas) else None,
                           "min_oidt": float(feas[:, 1].min()) if len(feas) else None})
        if self.evaluations in self.snap_evals:
            self.snapshots[self.snap_evals[self.evaluations]] = {
                "elapsed_s": time.time() - self.t0,
                "evaluations": self.evaluations,
                "solutions": feasible_front(self.solutions),
            }


def feasible_front(solutions) -> list[tuple[list[float], float, float]]:
    """(variables, makespan, OIDT) of the feasible nondominated solutions."""
    return [(list(s.variables), s.objectives[0], s.objectives[1])
            for s in get_non_dominated_solutions(solutions) if s.objectives[0] < INFEASIBLE]


def table5_nsga2(problem, termination, *, population_size=50, sbx_probability=1.0,
                 distribution_index=20, snapshot_generations=()) -> SnapshotNSGAII:
    """Table 5 (p.20): population 50, SBX rate 1, polynomial mutation 1/NG, binary tournament."""
    return SnapshotNSGAII(
        problem=problem,
        population_size=population_size,
        offspring_population_size=population_size,
        mutation=PolynomialMutation(probability=1.0 / problem.number_of_variables(),
                                    distribution_index=distribution_index),
        crossover=SBXCrossover(probability=sbx_probability, distribution_index=distribution_index),
        termination_criterion=termination,
        snapshot_generations=snapshot_generations,
    )
