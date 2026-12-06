"""The five algorithms of the paper with the Table 5 settings (p.20) and front snapshots.

Every algorithm is the jMetalPy 1.9.0 implementation. ``SnapshotMixin`` adds the
same per-generation trace and generation snapshots that NSGA-II uses
(bakery.nsga2), so all five produce results in one format.

One generation = 50 evaluations (population / swarm size 50) and the initial
population counts as generation 1 (A6), for every algorithm.

The front of a generation is the algorithm's own approximation set,
``result()``: the population for NSGA-II, SPEA2 (its archive) and GDE3, the
epsilon archive for OMOPSO and the leaders archive for SMPSO. A PSO swarm is
not an approximation set, so it is not used.

Table 5 vs jMetalPy defaults:
- SPEA2: as NSGA-II (SBX rate 1, polynomial mutation 1/NG, binary tournament).
  Distribution index 20 for SBX and polynomial mutation (jMetalPy default; not in Table 5).
- GDE3: CR = 1, F = 0.4 (jMetalPy has no default). K = 0.5 (jMetalPy default; not in Table 5).
- OMOPSO: C1, C2 ~ U(1.5, 2), W ~ U(0.1, 0.5) are the jMetalPy defaults already.
  Uniform + non-uniform mutation, rate 1/NG, perturbation 0.5 (jMetalPy default),
  non-uniform max_iterations = number of generations. Leaders archive
  CrowdingDistanceArchive(50) and epsilon 0.0075 (jMetalPy example; not in Table 5).
  With integer objectives in the hundreds, epsilon 0.0075 boxes are finer than 1,
  so the epsilon archive keeps the plain nondominated set.
- SMPSO: jMetalPy defaults C1, C2 ~ U(1.5, 2.5), W = 0.1 are overwritten with
  Table 5's C1, C2 ~ U(1, 2.5), W = 0.2. Polynomial mutation 1/NG (distribution
  index 20, jMetalPy default). Leaders archive CrowdingDistanceArchive(50)
  (size not in Table 5; set to the swarm size, as for OMOPSO).
"""

from __future__ import annotations

import time

import numpy as np
from jmetal.algorithm.multiobjective import NSGAII
from jmetal.algorithm.multiobjective.gde3 import GDE3
from jmetal.algorithm.multiobjective.omopso import OMOPSO
from jmetal.algorithm.multiobjective.smpso import SMPSO
from jmetal.algorithm.multiobjective.spea2 import SPEA2
from jmetal.operator.crossover import SBXCrossover
from jmetal.operator.mutation import NonUniformMutation, PolynomialMutation, UniformMutation
from jmetal.util.archive import CrowdingDistanceArchive
from jmetal.util.solution import get_non_dominated_solutions

from bakery.decoder import INFEASIBLE

ALGORITHMS = ("NSGA-II", "SPEA2", "GDE3", "OMOPSO", "SMPSO")


class SnapshotMixin:
    """Records the nondominated front of ``result()`` at given generations and a per-generation trace.

    Put it before the jMetalPy class: ``class X(SnapshotMixin, SPEA2)``.
    """

    def __init__(self, *a, snapshot_generations=(), **kw):
        super().__init__(*a, **kw)
        self.generation_size = getattr(self, "swarm_size", None) or self.population_size
        self.snap_evals = {g * self.generation_size: g for g in snapshot_generations}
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
        objs = np.array([s.objectives for s in self.result()])
        feas = objs[objs[:, 0] < INFEASIBLE]
        gen = self.evaluations // self.generation_size
        self.trace.append({"generation": gen, "evaluations": self.evaluations,
                           "elapsed_s": round(time.time() - self.t0, 2),
                           "min_makespan": float(feas[:, 0].min()) if len(feas) else None,
                           "min_oidt": float(feas[:, 1].min()) if len(feas) else None})
        if self.evaluations in self.snap_evals:
            self.snapshots[self.snap_evals[self.evaluations]] = {
                "elapsed_s": time.time() - self.t0,
                "evaluations": self.evaluations,
                "solutions": feasible_front(self.result()),
            }


class SnapshotNSGAII(SnapshotMixin, NSGAII):
    pass


class SnapshotSPEA2(SnapshotMixin, SPEA2):
    pass


class SnapshotGDE3(SnapshotMixin, GDE3):
    pass


class SnapshotOMOPSO(SnapshotMixin, OMOPSO):
    pass


class SnapshotSMPSO(SnapshotMixin, SMPSO):
    pass


def feasible_front(solutions) -> list[tuple[list[float], float, float]]:
    """(variables, makespan, OIDT) of the feasible nondominated solutions."""
    return [(list(s.variables), s.objectives[0], s.objectives[1])
            for s in get_non_dominated_solutions(solutions) if s.objectives[0] < INFEASIBLE]


def table5_algorithm(name: str, problem, termination, *, generations: int, population_size: int = 50,
                     distribution_index: float = 20, snapshot_generations=()):
    """One of ALGORITHMS with the Table 5 settings (p.20).

    generations: the run length in generations; OMOPSO's non-uniform mutation needs it.
    """
    n = problem.number_of_variables()
    snap = {"snapshot_generations": snapshot_generations}
    if name in ("NSGA-II", "SPEA2"):
        cls = SnapshotNSGAII if name == "NSGA-II" else SnapshotSPEA2
        return cls(problem=problem, population_size=population_size,
                   offspring_population_size=population_size,
                   mutation=PolynomialMutation(probability=1.0 / n, distribution_index=distribution_index),
                   crossover=SBXCrossover(probability=1.0, distribution_index=distribution_index),
                   termination_criterion=termination, **snap)
    if name == "GDE3":
        return SnapshotGDE3(problem=problem, population_size=population_size, cr=1.0, f=0.4,
                            termination_criterion=termination, **snap)
    if name == "OMOPSO":
        algo = SnapshotOMOPSO(problem=problem, swarm_size=population_size,
                              uniform_mutation=UniformMutation(probability=1.0 / n, perturbation=0.5),
                              non_uniform_mutation=NonUniformMutation(probability=1.0 / n, perturbation=0.5,
                                                                      max_iterations=generations),
                              leaders=CrowdingDistanceArchive(population_size), epsilon=0.0075,
                              termination_criterion=termination, **snap)
        # Table 5: C1, C2 ~ U(1.5, 2), W ~ U(0.1, 0.5) (= jMetalPy defaults, set explicitly)
        algo.c1_min, algo.c1_max, algo.c2_min, algo.c2_max = 1.5, 2.0, 1.5, 2.0
        algo.weight_min, algo.weight_max = 0.1, 0.5
        return algo
    if name == "SMPSO":
        algo = SnapshotSMPSO(problem=problem, swarm_size=population_size,
                             mutation=PolynomialMutation(probability=1.0 / n, distribution_index=distribution_index),
                             leaders=CrowdingDistanceArchive(population_size),
                             termination_criterion=termination, **snap)
        # Table 5: C1, C2 ~ U(1, 2.5), W = 0.2 (jMetalPy defaults: U(1.5, 2.5), 0.1)
        algo.c1_min, algo.c1_max, algo.c2_min, algo.c2_max = 1.0, 2.5, 1.0, 2.5
        algo.min_weight = algo.max_weight = 0.2
        return algo
    raise ValueError(f"unknown algorithm {name!r}; expected one of {ALGORITHMS}")
