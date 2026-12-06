"""NSGA-II with the paper's Table 5 settings and front snapshots.

The snapshot logic now lives in bakery.algorithms (shared by all five
algorithms); this module keeps the NSGA-II entry point that
experiments/stage3-b0-p1.py uses. For NSGA-II, ``result()`` is the population,
so the behaviour is unchanged.
"""

from __future__ import annotations

from jmetal.operator.crossover import SBXCrossover
from jmetal.operator.mutation import PolynomialMutation

from bakery.algorithms import SnapshotNSGAII, feasible_front

__all__ = ["SnapshotNSGAII", "feasible_front", "table5_nsga2"]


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
