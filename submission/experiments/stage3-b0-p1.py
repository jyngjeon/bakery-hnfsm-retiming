"""B0 vs P1 (equal-evals, equal-time) and BK15 Retiming ablations."""

import random
import sys
import time
from multiprocessing import Pool

import numpy as np
import pandas as pd
from jmetal.util.termination_criterion import StoppingByEvaluations, StoppingByTime
from scipy.stats import wilcoxon

from bakery.checker import verify_schedule
from bakery.decoder import INFEASIBLE
from bakery.io import load_json, save_csv, save_json
from bakery.metrics import hv2d, normalise, pareto_front
from bakery.nsga2 import feasible_front, table5_nsga2
from bakery.paths import RESULTS, processed_json, results_dir
from bakery.problem import BakerySchedulingProblem

CONFIG = {
    "algorithm": "NSGA-II (jMetalPy 1.9.0), Table 5 settings as experiments/stage2-nsga2.py",
    "instances": ["BK15", "BK50"],
    "data_files": {"BK15": "data/processed/bk15-clean.json", "BK50": "data/processed/bk50-clean.json"},
    "data_revision": "BK50 Group 31 p=3 Boxing = Manual",
    "seeds": list(range(1, 11)),
    "population_size": 50, "sbx_probability": 1.0, "distribution_index": 20,
    "mutation_probability": "1/NG",
    "max_evaluations": 15000,
    "snapshot_generations": [50, 100, 200, 300],
    "decoder": {"oidt": "union", "oven_rule": "first_fit", "cobake": "any", "batch": "expanded"},
    "infeasible": "(1e9, 1e9) penalty, not retimed",
    "evaluation_audit": False,
    "variants": {
        "B0": None,
        "P1": {"boundary_only": True, "preserve_order": False},
        "P1-all": {"boundary_only": False, "preserve_order": False},
        "P1-fixed": {"boundary_only": True, "preserve_order": True},
        "P1-all-fixed": {"boundary_only": False, "preserve_order": True},
    },
    "variants_by_instance": {"BK15": ["B0", "P1", "P1-all", "P1-fixed", "P1-all-fixed"],
                             "BK50": ["B0", "P1"]},
    "time_budget_variants": ["P1"],
    "time_budget": "wall time of B0 (same instance and seed, 15,000 evaluations) in this run",
    "normalisation": "min/max of each objective over all final fronts (all variants, budgets) per instance",
    "hv_reference_vector": [1.1, 1.1],
    "test": "Wilcoxon signed-rank, two-sided, paired by seed, each P1 variant vs B0",
    "processes": 4,
}


CHECKPOINTS = RESULTS / "raw" / "stage3-b0-p1"


def checkpoint_path(inst, variant, budget, seed):
    return CHECKPOINTS / f"{inst.lower()}-{variant.lower()}-{budget}-seed{seed}.json"


def load_checkpoint(job):
    """Saved result of a finished run, or None (missing or written under another CONFIG)."""
    inst, variant, seed, budget, _ = job
    path = checkpoint_path(inst, variant, budget, seed)
    if not path.exists():
        return None
    saved = load_json(path)
    return saved["result"] if saved["config"] == CONFIG else None


def run_or_load(job):
    saved = load_checkpoint(job)
    if saved is not None:
        r = saved["run"]
        print(f"{r['instance']} {r['variant']} {r['budget']} seed {r['seed']}: loaded checkpoint", flush=True)
        return saved
    result = run_one(job)
    inst, variant, seed, budget, _ = job
    save_json(checkpoint_path(inst, variant, budget, seed), {"config": CONFIG, "result": result})
    return result


def run_one(job):
    inst, variant, seed, budget, seconds = job
    random.seed(seed)
    np.random.seed(seed)
    path = processed_json(inst)
    problem = BakerySchedulingProblem(path, retiming=CONFIG["variants"][variant],
                                      audit_evaluations=CONFIG["evaluation_audit"])
    if budget == "evals":
        term = StoppingByEvaluations(max_evaluations=CONFIG["max_evaluations"])
        snaps = CONFIG["snapshot_generations"]
    else:
        term = StoppingByTime(max_seconds=seconds)
        snaps = ()
    algo = table5_nsga2(problem, term, population_size=CONFIG["population_size"],
                        sbx_probability=CONFIG["sbx_probability"],
                        distribution_index=CONFIG["distribution_index"],
                        snapshot_generations=snaps)
    cpu0 = time.process_time()
    algo.run()
    cpu_s = round(time.process_time() - cpu0, 2)
    elapsed = round(algo.total_computing_time, 2)

    fronts = {it: s["solutions"] for it, s in algo.snapshots.items()}
    fronts["final"] = feasible_front(algo.solutions)
    b0 = BakerySchedulingProblem(path)
    rows = []
    for it, sols in fronts.items():
        seen = set()
        for x, ms, oi in sols:
            ms, oi = int(ms), int(oi)
            if (ms, oi) in seen:
                continue
            seen.add((ms, oi))
            order = problem.decode(x)
            ms2, oi2, sched, res = problem.schedule(order)
            rep = verify_schedule(path, sched, ms2, oi2)
            b0_ms, b0_oi = b0.schedule(order)[:2]
            rows.append({"instance": inst, "variant": variant, "budget": budget, "seed": seed,
                         "iteration": it, "makespan": ms, "oidt": oi,
                         "b0_makespan": int(b0_ms), "b0_oidt": int(b0_oi),
                         "moved_group": None if res is None else res.moved_group,
                         "delta": 0 if res is None else res.delta,
                         "checker_valid": bool(rep["is_valid"] and (ms2, oi2) == (ms, oi)),
                         "order": " ".join(map(str, order))})
    run = {"instance": inst, "variant": variant, "budget": budget, "seed": seed,
           "time_budget_s": seconds, "elapsed_s": elapsed, "cpu_s": cpu_s,
           "wall_cpu_ratio": round(elapsed / cpu_s, 3) if cpu_s else None, "evaluations": algo.evaluations,
           "generations": algo.evaluations // CONFIG["population_size"]}
    final = sorted({(r["makespan"], r["oidt"]) for r in rows if r["iteration"] == "final"})
    print(f"{inst} {variant} {budget} seed {seed}: {elapsed} s, {algo.evaluations} evals, front {final}",
          flush=True)
    trace = [{"instance": inst, "variant": variant, "budget": budget, "seed": seed, **t} for t in algo.trace]
    return {"run": run, "rows": rows, "trace": trace}


def wilcoxon_p(a, b):
    d = np.asarray(a, float) - np.asarray(b, float)
    if np.allclose(d, 0):
        return 1.0
    return float(wilcoxon(a, b, alternative="two-sided").pvalue)


def analyse(fronts: pd.DataFrame, runs: pd.DataFrame, inst: str) -> tuple[pd.DataFrame, dict]:
    fin = fronts[(fronts.instance == inst) & (fronts.iteration == "final")]
    lo = [fin.makespan.min(), fin.oidt.min()]
    hi = [fin.makespan.max(), fin.oidt.max()]
    ref = CONFIG["hv_reference_vector"]
    rows = []
    for (variant, budget, seed), g in fin.groupby(["variant", "budget", "seed"]):
        pf = pareto_front(zip(g.makespan, g.oidt))
        rows.append({"instance": inst, "variant": variant, "budget": budget, "seed": seed,
                     "HV": hv2d([tuple(p) for p in normalise(pf, lo, hi)], ref),
                     "min_makespan": pf[0][0], "min_oidt": pf[-1][1], "front_size": len(pf)})
    m = pd.DataFrame(rows).merge(runs, on=["instance", "variant", "budget", "seed"])

    base = m[(m.variant == "B0") & (m.budget == "evals")].sort_values("seed")
    comparisons = {}
    for (variant, budget), g in m.groupby(["variant", "budget"]):
        g = g.sort_values("seed")
        stats = {c: {"mean": float(g[c].mean()), "median": float(g[c].median()), "std": float(g[c].std())}
                 for c in ("HV", "min_makespan", "min_oidt", "front_size", "elapsed_s", "evaluations")}
        if variant != "B0":
            assert list(g.seed) == list(base.seed)
            for c in ("HV", "min_makespan", "min_oidt"):
                stats[c]["wilcoxon_p_vs_B0"] = wilcoxon_p(g[c], base[c])
                stats[c]["wins_vs_B0"] = int((g[c].values > base[c].values).sum() if c == "HV"
                                             else (g[c].values < base[c].values).sum())
                stats[c]["losses_vs_B0"] = int((g[c].values < base[c].values).sum() if c == "HV"
                                               else (g[c].values > base[c].values).sum())
        comparisons[f"{variant}/{budget}"] = stats
    pooled = {f"{v}/{b}": pareto_front(zip(g.makespan, g.oidt)) for (v, b), g in fin.groupby(["variant", "budget"])}
    p1 = fin[fin.variant != "B0"]
    info = {"normalisation_lower": [int(x) for x in lo], "normalisation_upper": [int(x) for x in hi],
            "comparisons": comparisons, "pooled_final_fronts": pooled,
            "all_fronts_checker_valid": bool(fronts[fronts.instance == inst].checker_valid.all()),
            "runs_wall_cpu_ratio_max": float(runs[runs.instance == inst].wall_cpu_ratio.max()),
            "runs_suspect_timing": runs[(runs.instance == inst) & (runs.wall_cpu_ratio > 1.2)][
                ["variant", "budget", "seed", "elapsed_s", "cpu_s"]].to_dict("records"),
            "p1_final_rows_moved_share": float((p1.moved_group.notna()).mean()) if len(p1) else None}
    return m, info


if __name__ == "__main__":
    insts = sys.argv[1:] or CONFIG["instances"]
    out = results_dir("stage3-b0-p1")
    jobs = [(i, v, s, "evals", None) for i in sorted(insts, reverse=True)
            for v in CONFIG["variants_by_instance"][i] for s in CONFIG["seeds"]]
    with Pool(CONFIG["processes"]) as pool:
        res1 = pool.map(run_or_load, jobs, chunksize=1)
        b0_time = {(r["run"]["instance"], r["run"]["seed"]): r["run"]["elapsed_s"]
                   for r in res1 if r["run"]["variant"] == "B0"}
        jobs2 = [(i, v, s, "time", b0_time[i, s]) for i in sorted(insts, reverse=True)
                 for v in CONFIG["time_budget_variants"] for s in CONFIG["seeds"]]
        res2 = pool.map(run_or_load, jobs2, chunksize=1)
    results = res1 + res2

    fronts = pd.DataFrame([r for x in results for r in x["rows"]])
    fronts["iteration"] = fronts["iteration"].astype(str)
    runs = pd.DataFrame([x["run"] for x in results])
    trace = pd.DataFrame([t for x in results for t in x["trace"]])

    s2 = pd.read_csv(results_dir("stage2-nsga2") / "fronts.csv")
    metric_tables, per_inst = [], {}
    for inst in insts:
        m, info = analyse(fronts, runs, inst)
        metric_tables.append(m)
        mine = fronts[(fronts.instance == inst) & (fronts.variant == "B0") & (fronts.iteration == "300")]
        ref = s2[(s2.instance == inst) & (s2.iteration == 300)]
        info["b0_matches_stage2"] = (sorted(zip(mine.seed, mine.makespan, mine.oidt))
                                     == sorted(zip(ref.seed, ref.makespan, ref.oidt)))
        per_inst[inst] = info
        print(inst, {k: (v["HV"]["mean"], v["HV"].get("wilcoxon_p_vs_B0")) for k, v in info["comparisons"].items()},
              "valid", info["all_fronts_checker_valid"], "B0==stage2", info["b0_matches_stage2"], flush=True)

    save_csv(out / "fronts.csv", fronts)
    save_csv(out / "runs.csv", pd.concat(metric_tables, ignore_index=True))
    save_csv(out / "trace.csv", trace)
    save_json(out / "summary.json", {"config": CONFIG, "instances": per_inst})
    print(f"saved -> {out}")
