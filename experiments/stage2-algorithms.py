"""Stage 2: SPEA2, GDE3, OMOPSO, SMPSO with the Table 5 settings on BK15 and BK50 (docs/TODO.md C-4).

Same seeds, budget, snapshots and output columns as experiments/stage2-nsga2.py,
so the five algorithms can be pooled for PF* (experiments/stage2-reproduction-a.py).

Settings (paper Table 5, p.20; details and jMetalPy defaults in bakery.algorithms):
- population / swarm size 50, mutation rate 1/NG
- SPEA2: SBX rate 1, polynomial mutation, binary tournament
- GDE3: CR = 1, F = 0.4
- OMOPSO: uniform + non-uniform mutation, C1, C2 ~ U(1.5, 2), W ~ U(0.1, 0.5)
- SMPSO: polynomial mutation, C1, C2 ~ U(1, 2.5), W = 0.2
- iteration = generation (A6): 50 evaluations each, the initial population is
  generation 1, so 300 generations = 15,000 evaluations. Snapshots of the
  nondominated front of result() (population or archive) at 50/100/200/300.
- decoder as stage2-nsga2 (union OIDT objective, M2 reported; first-fit oven;
  any co-baking; batches expanded); infeasible orders -> (1e9, 1e9) and the
  infeasible rate per algorithm is reported (A2: revisit if large for PSO).

Indicators are not computed here: they need PF* over all five algorithms.

Checkpoints: every finished run is written to
results/raw/stage2-algorithms/<instance>-<algorithm>-seed<k>.json (git-ignored).
A rerun skips runs whose checkpoint exists and was written under the current CONFIG.

Usage: caffeinate -is uv run python experiments/stage2-algorithms.py [BK15] [BK50] [--algo SPEA2 ...]
Output: results/stage2-algorithms/{summary.json, fronts.csv, runs.csv, snapshots.csv, trace.csv}
"""

import random
import sys
import time
from multiprocessing import Pool

import numpy as np
import pandas as pd
from jmetal.util.termination_criterion import StoppingByEvaluations

from bakery.algorithms import table5_algorithm
from bakery.checker import verify_schedule
from bakery.decoder import INFEASIBLE, hnfsm_decode
from bakery.io import load_json, save_csv, save_json
from bakery.metrics import pareto_front
from bakery.paths import RESULTS, processed_json, results_dir
from bakery.problem import BakerySchedulingProblem

CONFIG = {
    "library": "jMetalPy 1.9.0",
    "algorithms": ["SPEA2", "GDE3", "OMOPSO", "SMPSO"],
    "instances": ["BK15", "BK50"],
    "data_files": {"BK15": "data/processed/bk15-clean.json", "BK50": "data/processed/bk50-clean.json"},
    "data_revision": "TODO B2 applied: BK50 Group 31 p=3 Boxing = Manual (2026-12-07)",
    "seeds": list(range(1, 11)),
    "population_size": 50,
    "mutation_probability": "1/NG",
    "distribution_index": 20,
    "parameters": {
        "SPEA2": "SBX rate 1, polynomial mutation 1/NG, binary tournament (strength + kNN density)",
        "GDE3": "CR 1, F 0.4, K 0.5 (jMetalPy default)",
        "OMOPSO": "C1, C2 ~ U(1.5, 2), W ~ U(0.1, 0.5); uniform + non-uniform mutation 1/NG, "
                  "perturbation 0.5, non-uniform max_iterations 300; leaders CrowdingDistanceArchive(50); "
                  "epsilon 0.0075",
        "SMPSO": "C1, C2 ~ U(1, 2.5), W 0.2 (overrides jMetalPy U(1.5, 2.5), 0.1); polynomial mutation 1/NG; "
                 "leaders CrowdingDistanceArchive(50)",
    },
    "iterations": [50, 100, 200, 300],
    "iteration_definition": "generation; evaluations = 50 * iteration (initial population = generation 1)",
    "max_evaluations": 15000,
    "front_source": "nondominated feasible solutions of result(): population (SPEA2, GDE3), "
                    "epsilon archive (OMOPSO), leaders archive (SMPSO)",
    "decoder": {"oidt": "union", "oven_rule": "first_fit", "cobake": "any", "batch": "expanded"},
    "oidt_reported": ["union (objective)", "m2 (paper M2 as written)"],
    "infeasible": "(1e9, 1e9) penalty",
    "processes": 8,
}

CHECKPOINTS = RESULTS / "raw" / "stage2-algorithms"


class CountingProblem(BakerySchedulingProblem):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.infeasible_count = 0

    def evaluate(self, solution):
        solution = super().evaluate(solution)
        if solution.objectives[0] >= INFEASIBLE:
            self.infeasible_count += 1
        return solution


def checkpoint_path(inst, algo, seed):
    return CHECKPOINTS / f"{inst.lower()}-{algo.lower()}-seed{seed}.json"


def run_or_load(job):
    path = checkpoint_path(*job)
    if path.exists():
        saved = load_json(path)
        if saved["config"] == CONFIG:
            print(f"{job[0]} {job[1]} seed {job[2]}: loaded checkpoint", flush=True)
            return saved["result"]
    result = run_one(job)
    save_json(path, {"config": CONFIG, "result": result})
    return result


def run_one(job):
    inst, name, seed = job
    random.seed(seed)
    np.random.seed(seed)
    path = processed_json(inst)
    problem = CountingProblem(path)  # decoder defaults = CONFIG["decoder"]
    gens = CONFIG["max_evaluations"] // CONFIG["population_size"]
    algo = table5_algorithm(name, problem, StoppingByEvaluations(max_evaluations=CONFIG["max_evaluations"]),
                            generations=gens, population_size=CONFIG["population_size"],
                            distribution_index=CONFIG["distribution_index"],
                            snapshot_generations=CONFIG["iterations"])
    cpu0 = time.process_time()
    algo.run()
    cpu_s = round(time.process_time() - cpu0, 2)

    rows = []
    for it, snap in sorted(algo.snapshots.items()):
        seen = set()
        for x, ms, oi in snap["solutions"]:
            ms, oi = int(ms), int(oi)
            if (ms, oi) in seen:
                continue
            seen.add((ms, oi))
            order = problem.decode(x)
            _, oi_m2, sched = hnfsm_decode(problem.inst, order, return_schedule=True, oidt="m2")
            rep = verify_schedule(path, sched, reported_makespan=ms)
            rows.append({"instance": inst, "algorithm": name, "seed": seed, "iteration": it,
                         "makespan": ms, "oidt": oi, "oidt_m2": oi_m2,
                         "checker_valid": bool(rep["is_valid"] and rep["oidt"] == oi),
                         "order": " ".join(map(str, order))})
    snaps = [{"instance": inst, "algorithm": name, "seed": seed, "iteration": it,
              "evaluations": s["evaluations"], "elapsed_s": round(s["elapsed_s"], 1)}
             for it, s in sorted(algo.snapshots.items())]
    run = {"instance": inst, "algorithm": name, "seed": seed, "evaluations": problem.eval_count,
           "infeasible": problem.infeasible_count, "elapsed_s": round(algo.total_computing_time, 2),
           "cpu_s": cpu_s}
    trace = [{"instance": inst, "algorithm": name, "seed": seed, **t} for t in algo.trace]
    front = sorted({(r["makespan"], r["oidt"]) for r in rows if r["iteration"] == 300})
    print(f"{inst} {name} seed {seed}: {run['elapsed_s']} s, infeasible {run['infeasible']}, "
          f"front@300 {front}", flush=True)
    return {"run": run, "rows": rows, "snapshots": snaps, "trace": trace}


if __name__ == "__main__":
    args = sys.argv[1:]
    algos = args[args.index("--algo") + 1:] if "--algo" in args else CONFIG["algorithms"]
    insts = (args[:args.index("--algo")] if "--algo" in args else args) or CONFIG["instances"]
    out = results_dir("stage2-algorithms")
    # slow BK50 jobs first
    jobs = [(i, a, s) for i in sorted(insts, reverse=True) for a in algos for s in CONFIG["seeds"]]
    with Pool(CONFIG["processes"]) as pool:
        results = pool.map(run_or_load, jobs, chunksize=1)

    fronts = pd.DataFrame([r for x in results for r in x["rows"]])
    runs = pd.DataFrame([x["run"] for x in results])
    snaps = pd.DataFrame([s for x in results for s in x["snapshots"]])
    trace = pd.DataFrame([t for x in results for t in x["trace"]])

    per = {}
    for (inst, name), g in fronts.groupby(["instance", "algorithm"]):
        r = runs[(runs.instance == inst) & (runs.algorithm == name)]
        f300 = g[g.iteration == 300]
        by_seed = f300.groupby("seed").agg(min_makespan=("makespan", "min"), min_oidt=("oidt", "min"))
        per.setdefault(inst, {})[name] = {
            "infeasible_rate": float(r.infeasible.sum() / r.evaluations.sum()),
            "evaluations_per_run": sorted(int(e) for e in r.evaluations.unique()),
            "all_fronts_checker_valid": bool(g.checker_valid.all()),
            "pooled_front_300": pareto_front(zip(f300.makespan, f300.oidt)),
            "elapsed_s_300": {"mean": float(r.elapsed_s.mean()), "std": float(r.elapsed_s.std())},
            "min_makespan_300": {"mean": float(by_seed.min_makespan.mean()),
                                 "min": int(by_seed.min_makespan.min())},
            "min_oidt_300": {"mean": float(by_seed.min_oidt.mean()), "min": int(by_seed.min_oidt.min())},
        }
        print(inst, name, {k: per[inst][name][k] for k in
                           ("infeasible_rate", "all_fronts_checker_valid", "pooled_front_300")}, flush=True)

    save_csv(out / "fronts.csv", fronts)
    save_csv(out / "runs.csv", runs)
    save_csv(out / "snapshots.csv", snaps)
    save_csv(out / "trace.csv", trace)
    save_json(out / "summary.json", {"config": CONFIG, "instances": per})
    print(f"saved -> {out}")
