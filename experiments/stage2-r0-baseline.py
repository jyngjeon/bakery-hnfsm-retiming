"""Stage 2 R0 & Baseline verification:
1) Analytical makespan lower bounds + CP-SAT reference bounds.
2) Natural order (1..NG) vs Random Search (R0 sanity check, 10 seeds x 15,000 evals).
3) NSGA-II (results/stage2-nsga2/) vs Random Search under identical evaluation budget
   (common PF*, common [0, 1] normalisation, RV=(1.1, 1.1), paired Wilcoxon over 10 seeds).

Usage: uv run python experiments/stage2-r0-baseline.py [BK15] [BK50]
Output: results/stage2-r0-baseline/{summary.json, random_fronts.csv, comparison_metrics.csv}
"""

from __future__ import annotations

import sys
import time
from multiprocessing import Pool

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from bakery.bounds import compute_makespan_lower_bounds
from bakery.checker import verify_schedule
from bakery.decoder import INFEASIBLE, hnfsm_decode, load_hnfsm_instance
from bakery.io import load_json, save_csv, save_json
from bakery.metrics import dpf, msf, normalise, pareto_front, pds, rha
from bakery.paper_ref import PAPER
from bakery.paths import RESULTS, processed_json, results_dir

CONFIG = {
    "experiment": "R0 random search vs natural order & baseline/lower-bound verification",
    "instances": ["BK15", "BK50"],
    "data_files": {"BK15": "data/processed/bk15-clean.json", "BK50": "data/processed/bk50-clean.json"},
    "data_revision": "TODO B2 applied: BK50 Group 31 p=3 Boxing = Manual (2026-12-07)",
    "seeds": list(range(1, 11)),
    "rng": "numpy.random.default_rng(seed), uniform(0, 1) -> SPV mergesort",
    "max_evaluations": 15000,
    "checkpoints": {"50": 2500, "100": 5000, "200": 10000, "300": 15000},
    "decoder": {"oidt": "union", "oven_rule": "first_fit", "cobake": "any", "batch": "expanded"},
    "infeasible": "(1e9, 1e9) penalty",
    "hv_reference_vector": [1.1, 1.1],
    "nsga2_source": "results/stage2-nsga2/fronts.csv",
    "cpsat_sources": {
        "BK15": "results/a-decisions-cpsat/summary-bk15.json",
        "BK50": "results/a-decisions-cpsat/summary-bk50.json",
    },
    "chunk_size": 1500,
    "processes": 8,
}

_WORKER_INST = None


def _init_worker(json_path: str):
    global _WORKER_INST
    _WORKER_INST = load_hnfsm_instance(json_path)


def _eval_chunk(orders: list[list[int]]) -> list[tuple[int, int]]:
    return [hnfsm_decode(_WORKER_INST, order)[:2] for order in orders]


def _dominates(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] <= b[0] and a[1] <= b[1] and a != b


def _paired_wilcoxon(x: np.ndarray, y: np.ndarray) -> dict:
    diff = x - y
    if np.all(diff == 0):
        return {"statistic": 0.0, "p_value": 1.0, "n_nonzero": 0}
    res = wilcoxon(x, y, alternative="two-sided")
    return {"statistic": float(res.statistic), "p_value": float(res.pvalue), "n_nonzero": int(np.sum(diff != 0))}


def run_random_search_instance(inst_name: str) -> tuple[dict, pd.DataFrame]:
    path = processed_json(inst_name)
    inst = load_hnfsm_instance(path)
    group_ids = np.array(inst["group_ids"], dtype=int)
    ng = len(group_ids)
    n_evals = CONFIG["max_evaluations"]
    chunk_size = CONFIG["chunk_size"]
    assert n_evals % chunk_size == 0
    chunks_per_seed = n_evals // chunk_size

    # Generate all random orders deterministically per seed in main process
    all_orders_by_seed: dict[int, list[list[int]]] = {}
    tasks: list[list[list[int]]] = []
    for seed in CONFIG["seeds"]:
        rng = np.random.default_rng(seed)
        vecs = rng.uniform(0.0, 1.0, size=(n_evals, ng))
        idx = np.argsort(vecs, axis=1, kind="mergesort")
        orders = group_ids[idx].tolist()
        all_orders_by_seed[seed] = orders
        for c in range(chunks_per_seed):
            tasks.append(orders[c * chunk_size:(c + 1) * chunk_size])

    t0 = time.time()
    with Pool(CONFIG["processes"], initializer=_init_worker, initargs=(str(path),)) as pool:
        chunk_results = pool.map(_eval_chunk, tasks, chunksize=1)
    elapsed_s = round(time.time() - t0, 2)

    all_ms, all_oi = [], []
    infeasible_per_seed = {}
    front_rows = []
    checkpoints = sorted((int(it), ev) for it, ev in CONFIG["checkpoints"].items())

    for s_idx, seed in enumerate(CONFIG["seeds"]):
        orders = all_orders_by_seed[seed]
        evals = [pair for c in range(chunks_per_seed) for pair in chunk_results[s_idx * chunks_per_seed + c]]
        inf_cnt = sum(1 for ms, _ in evals if ms >= INFEASIBLE)
        infeasible_per_seed[seed] = inf_cnt

        for ms, oi in evals:
            if ms < INFEASIBLE:
                all_ms.append(ms)
                all_oi.append(oi)

        # Track first order achieving each (ms, oi) up to each checkpoint
        best_order_by_obj: dict[tuple[int, int], list[int]] = {}
        prev_ev = 0
        for it, ev in checkpoints:
            for k in range(prev_ev, ev):
                ms, oi = evals[k]
                if ms < INFEASIBLE and (ms, oi) not in best_order_by_obj:
                    best_order_by_obj[(ms, oi)] = orders[k]
            prev_ev = ev

            pf = pareto_front(best_order_by_obj.keys())
            for ms_f, oi_f in pf:
                ms_i, oi_i = int(ms_f), int(oi_f)
                order = best_order_by_obj[(ms_i, oi_i)]
                _, oi_m2, sched = hnfsm_decode(inst, order, return_schedule=True, oidt="m2")
                rep = verify_schedule(path, sched, reported_makespan=ms_i, reported_oidt=oi_i)
                front_rows.append({
                    "instance": inst_name, "seed": seed, "iteration": it, "evaluations": ev,
                    "makespan": ms_i, "oidt": oi_i, "oidt_m2": oi_m2,
                    "checker_valid": bool(rep["is_valid"]),
                    "order": " ".join(map(str, order)),
                })

        print(f"  {inst_name} seed {seed}: inf={inf_cnt}/{n_evals}, "
              f"front@300={[(r['makespan'], r['oidt']) for r in front_rows if r['seed'] == seed and r['iteration'] == 300]}",
              flush=True)

    fronts_df = pd.DataFrame(front_rows)
    ms_arr = np.asarray(all_ms, dtype=float)
    oi_arr = np.asarray(all_oi, dtype=float)
    total_evals = len(CONFIG["seeds"]) * n_evals
    total_inf = sum(infeasible_per_seed.values())

    info = {
        "total_evaluations": total_evals,
        "elapsed_s": elapsed_s,
        "infeasible_count": total_inf,
        "infeasible_rate": total_inf / total_evals,
        "infeasible_per_seed": infeasible_per_seed,
        "feasible_summary": {
            "count": int(len(ms_arr)),
            "makespan": {"min": int(ms_arr.min()), "median": float(np.median(ms_arr)),
                         "mean": float(ms_arr.mean()), "std": float(ms_arr.std()), "max": int(ms_arr.max())},
            "oidt": {"min": int(oi_arr.min()), "median": float(np.median(oi_arr)),
                     "mean": float(oi_arr.mean()), "std": float(oi_arr.std()), "max": int(oi_arr.max())},
        },
        "all_ms": all_ms,
        "all_oi": all_oi,
    }
    return info, fronts_df


def compare_instance(inst_name: str, rand_info: dict, rand_fronts: pd.DataFrame, nsga_fronts: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    path = processed_json(inst_name)
    inst = load_hnfsm_instance(path)

    # 1. Analytical lower bounds + CP-SAT reference
    lb = compute_makespan_lower_bounds(path)
    cpsat_raw = load_json(RESULTS / "a-decisions-cpsat" / f"summary-{inst_name.lower()}.json")
    cpsat_base = next(r for r in cpsat_raw["results"] if r["batch"] == "expanded" and r["cobake"] == "any")

    # 2. Natural order (1..NG)
    ms_nat, oi_nat, sched_nat = hnfsm_decode(inst, inst["group_ids"], return_schedule=True)
    _, oi_nat_m2, _ = hnfsm_decode(inst, inst["group_ids"], return_schedule=False, oidt="m2")
    rep_nat = verify_schedule(path, sched_nat, reported_makespan=ms_nat, reported_oidt=oi_nat)
    natural = {
        "order": inst["group_ids"],
        "makespan": int(ms_nat),
        "oidt": int(oi_nat),
        "oidt_m2": int(oi_nat_m2),
        "checker_valid": bool(rep_nat["is_valid"]),
        "oven_breakdown": rep_nat["oven_breakdown"],
    }

    # 3. Random search vs natural order
    all_ms = np.asarray(rand_info.pop("all_ms"))
    all_oi = np.asarray(rand_info.pop("all_oi"))
    n_feas = len(all_ms)
    better_ms = int(np.sum(all_ms < ms_nat))
    better_oi = int(np.sum(all_oi < oi_nat))
    dom_nat = int(np.sum((all_ms <= ms_nat) & (all_oi <= oi_nat) & ((all_ms < ms_nat) | (all_oi < oi_nat))))

    r300 = rand_fronts[rand_fronts.iteration == 300]
    rand_pooled_300 = pareto_front(zip(r300.makespan, r300.oidt))
    rand_info["pooled_front_300"] = rand_pooled_300
    rand_info["all_fronts_checker_valid"] = bool(rand_fronts.checker_valid.all())
    rand_info["vs_natural"] = {
        "better_makespan_count": better_ms,
        "better_makespan_pct": 100.0 * better_ms / n_feas,
        "better_oidt_count": better_oi,
        "better_oidt_pct": 100.0 * better_oi / n_feas,
        "dominates_natural_count": dom_nat,
        "dominates_natural_pct": 100.0 * dom_nat / n_feas,
        "pooled_front_dominates_natural": any(_dominates((int(p[0]), int(p[1])), (ms_nat, oi_nat)) for p in rand_pooled_300),
    }

    # 4. NSGA-II vs Random Search (common PF* and common normalisation)
    nsga_sub = nsga_fronts[nsga_fronts.instance == inst_name]
    nsga_300 = nsga_sub[nsga_sub.iteration == 300]
    nsga_pooled_300 = pareto_front(zip(nsga_300.makespan, nsga_300.oidt))

    both_ms = list(nsga_sub.makespan) + list(rand_fronts.makespan)
    both_oi = list(nsga_sub.oidt) + list(rand_fronts.oidt)
    lo = [int(min(both_ms)), int(min(both_oi))]
    hi = [int(max(both_ms)), int(max(both_oi))]
    pf_common = pareto_front(zip(both_ms, both_oi))
    star_n = normalise(pf_common, lo, hi)
    ref = CONFIG["hv_reference_vector"]

    comp_rows = []
    for algo_name, df in (("NSGA-II", nsga_sub), ("Random", rand_fronts)):
        for (seed, it), g in df.groupby(["seed", "iteration"]):
            pf = pareto_front(zip(g.makespan, g.oidt))
            pf_n = normalise(pf, lo, hi)
            comp_rows.append({
                "instance": inst_name, "algorithm": algo_name, "seed": int(seed), "iteration": int(it),
                "front_size": len(pf), "min_makespan": pf[0][0], "min_oidt": pf[-1][1],
                "PDS": pds(pf, pf_common), "MSF": msf(pf, pf_common),
                "DPF_norm": dpf(pf_n, star_n), "DPF_raw": dpf(pf, pf_common),
                "RHA": rha(pf_n, star_n, ref),
            })
    comp_df = pd.DataFrame(comp_rows)

    # Pooled dominance check at 300 iterations (15,000 evaluations)
    rand_dom_by_nsga = sum(any(_dominates(q, p) for q in nsga_pooled_300) for p in rand_pooled_300)
    nsga_dom_by_rand = sum(any(_dominates(q, p) for q in rand_pooled_300) for p in nsga_pooled_300)

    by_it = {}
    for it in sorted(CONFIG["checkpoints"], key=int):
        it_i = int(it)
        sub_it = comp_df[comp_df.iteration == it_i].sort_values(["algorithm", "seed"])
        ns_g = sub_it[sub_it.algorithm == "NSGA-II"].set_index("seed")
        rn_g = sub_it[sub_it.algorithm == "Random"].set_index("seed")
        assert list(ns_g.index) == list(rn_g.index) == CONFIG["seeds"]

        metrics_cmp = {}
        for col in ("RHA", "DPF_norm", "DPF_raw", "min_makespan", "min_oidt", "front_size"):
            ns_v = ns_g[col].to_numpy(dtype=float)
            rn_v = rn_g[col].to_numpy(dtype=float)
            metrics_cmp[col] = {
                "nsga2_median": float(np.median(ns_v)), "nsga2_mean": float(ns_v.mean()), "nsga2_std": float(ns_v.std(ddof=1)),
                "random_median": float(np.median(rn_v)), "random_mean": float(rn_v.mean()), "random_std": float(rn_v.std(ddof=1)),
                "wilcoxon_two_sided": _paired_wilcoxon(ns_v, rn_v),
            }
        by_it[str(it_i)] = metrics_cmp

    # Lower bound & baseline summary chain
    makespan_chain = {
        "analytical_lb": lb["overall_lb"],
        "analytical_bottleneck": lb["bottleneck"],
        "cpsat_best_bound": int(cpsat_base["best_bound"]),
        "cpsat_min_makespan": int(cpsat_base["makespan"]),
        "cpsat_status": cpsat_base["status"],
        "paper_pf_star_min_makespan": int(PAPER[inst_name]["pf_star"][0][0]),
        "nsga2_min_makespan_pooled_300": int(nsga_pooled_300[0][0]),
        "nsga2_min_makespan_seed_median_300": by_it["300"]["min_makespan"]["nsga2_median"],
        "random_min_makespan_pooled_300": int(rand_pooled_300[0][0]),
        "random_min_makespan_seed_median_300": by_it["300"]["min_makespan"]["random_median"],
        "natural_makespan": int(ms_nat),
    }

    payload = {
        "lower_bounds": lb,
        "cpsat_reference": cpsat_base,
        "makespan_chain": makespan_chain,
        "natural": natural,
        "random_search": rand_info,
        "nsga2_vs_random": {
            "common_pf_star": pf_common,
            "common_normalisation_lower": lo,
            "common_normalisation_upper": hi,
            "nsga2_pooled_300": nsga_pooled_300,
            "random_pooled_300": rand_pooled_300,
            "random_pooled_dominated_by_nsga2": f"{rand_dom_by_nsga}/{len(rand_pooled_300)}",
            "nsga2_pooled_dominated_by_random": f"{nsga_dom_by_rand}/{len(nsga_pooled_300)}",
            "by_iteration": by_it,
        },
    }
    return payload, comp_df


if __name__ == "__main__":
    insts = sys.argv[1:] or CONFIG["instances"]
    out = results_dir("stage2-r0-baseline")
    nsga_fronts = pd.read_csv(RESULTS / "stage2-nsga2" / "fronts.csv")

    per_inst = {}
    all_rand_fronts, all_comp = [], []
    for inst_name in insts:
        print(f"=== Running R0 random search on {inst_name} ({len(CONFIG['seeds'])} seeds x {CONFIG['max_evaluations']} evals) ===",
              flush=True)
        rand_info, rand_fronts = run_random_search_instance(inst_name)
        payload, comp_df = compare_instance(inst_name, rand_info, rand_fronts, nsga_fronts)
        per_inst[inst_name] = payload
        all_rand_fronts.append(rand_fronts)
        all_comp.append(comp_df)

        mc = payload["makespan_chain"]
        c300 = payload["nsga2_vs_random"]["by_iteration"]["300"]
        print(f"[{inst_name}] LB={mc['analytical_lb']} ({mc['analytical_bottleneck']['kind']}) "
              f"<= CP-SAT={mc['cpsat_min_makespan']} ({mc['cpsat_status']}) "
              f"<= NSGA2={mc['nsga2_min_makespan_pooled_300']} (med {mc['nsga2_min_makespan_seed_median_300']}) "
              f"vs Random={mc['random_min_makespan_pooled_300']} (med {mc['random_min_makespan_seed_median_300']}) "
              f"vs Natural={mc['natural_makespan']}", flush=True)
        print(f"[{inst_name}] RHA@300 NSGA2 med={c300['RHA']['nsga2_median']:.2f} vs "
              f"Random med={c300['RHA']['random_median']:.2f} "
              f"(Wilcoxon p={c300['RHA']['wilcoxon_two_sided']['p_value']:.4g})", flush=True)

    save_csv(out / "random_fronts.csv", pd.concat(all_rand_fronts, ignore_index=True))
    save_csv(out / "comparison_metrics.csv", pd.concat(all_comp, ignore_index=True))
    save_json(out / "summary.json", {"config": CONFIG, "instances": per_inst})
    print(f"saved -> {out}")
