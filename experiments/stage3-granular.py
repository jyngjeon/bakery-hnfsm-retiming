"""Unified granular Retiming analysis (G3–G8) for slide 6 (`docs/report-plan.md` section 4).

- G3 (Move): Delta distribution, moved groups/oven compartments, resource order swaps.
- G4 (Solution): Per-solution OIDT reduction (minutes and %) on BK15 vs BK50.
- G5 (Front): Where gains occur along the front, matched-makespan OIDT comparison.
- G6 (Search): P0 (one-shot post-hoc Retiming on B0 final front) vs P1
  (Baldwinian gain = P1 - P0, post-hoc gain = P0 - B0), plus HV convergence.
- G7 (Instance): Effect sizes (d_z), 95% t/bootstrap CIs, BK50 seed 3 & 5 diagnosis.
- G8 (Comparison): B0, P0, P1 placed onto the Stage 2 R2 5-algorithm PF* and RHA axes.

Reads stored results only (`stage3-b0-p1`, `stage2-reproduction-a`) and runs
deterministic decode -> retime (`audit=True`, checker PASS).

Usage: uv run python experiments/stage3-granular.py
Output: results/stage3-granular/{summary.json, g3_moves.csv, g3_compartment_impacts.csv,
        g4_solution_gains.csv, g5_matched_makespan.csv, g6_p0_vs_p1_runs.csv,
        g6_hv_by_generation.csv, g7_seed_details.csv, g8_vs_five_algos.csv, figures/*.png}
"""

from __future__ import annotations

import math
import hashlib
from pathlib import Path
from time import perf_counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import spearmanr, t as student_t, wilcoxon

from bakery.checker import verify_schedule
from bakery.decoder import hnfsm_decode, load_hnfsm_instance
from bakery.gantt import oven_interval_details
from bakery.io import load_json, save_csv, save_json
from bakery.metrics import dpf, hv2d, normalise, pareto_front
from bakery.paths import RESULTS, processed_json, results_dir
from bakery.retiming import PreparedRetimingInstance

CONFIG = {
    "experiment": "Stage 3 unified granular analysis G3-G8",
    "sources": [
        "results/stage3-b0-p1/{fronts.csv, runs.csv, trace.csv, summary.json}",
        "results/stage2-reproduction-a/{summary.json, metrics.csv}",
    ],
    "instances": ["BK15", "BK50"],
    "hv_reference_vector": [1.1, 1.1],
    "bootstrap_samples": 10000,
    "bootstrap_seed": 42,
    "primary_holm_family": "two B0/P1 HV comparisons per instance (evals, time)",
    "auxiliary_tests": "raw p; wins/losses/ties use the better direction",
    "p0_timing": "current-session postprocess + historical B0 time; estimate, not matched-time",
}


def _describe(vals) -> dict:
    arr = np.asarray(list(vals), dtype=float)
    if len(arr) == 0:
        return {"n": 0}
    return {
        "n": int(len(arr)),
        "min": float(arr.min()),
        "q25": float(np.percentile(arr, 25)),
        "median": float(np.median(arr)),
        "mean": float(arr.mean()),
        "q75": float(np.percentile(arr, 75)),
        "max": float(arr.max()),
        "std": float(arr.std(ddof=1)) if len(arr) > 1 else 0.0,
    }


def _oidt_at_makespan(pts, m: float) -> float | None:
    elig = [oi for ms, oi in pts if ms <= m]
    return float(min(elig)) if elig else None


def _paired_wilcoxon(x, y) -> dict:
    ax = np.asarray(x, dtype=float)
    ay = np.asarray(y, dtype=float)
    diff = ax - ay
    if np.allclose(diff, 0):
        return {"statistic": 0.0, "p_value": 1.0, "n_nonzero": 0}
    res = wilcoxon(ax, ay, alternative="two-sided")
    return {"statistic": float(res.statistic), "p_value": float(res.pvalue), "n_nonzero": int(np.sum(diff != 0))}


def _dominates(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return a[0] <= b[0] and a[1] <= b[1] and a != b


def _effect_ci(x, y, rng: np.random.Generator, n_boot: int = 10000, *, higher_is_better: bool = True) -> dict:
    d = np.asarray(x, dtype=float) - np.asarray(y, dtype=float)
    n = len(d)
    mean = float(d.mean())
    sd = float(d.std(ddof=1))
    dz = float(mean / sd) if sd > 0 else 0.0
    se = sd / math.sqrt(n)
    t_crit = float(student_t.ppf(0.975, df=n - 1))
    t_ci = [float(mean - t_crit * se), float(mean + t_crit * se)]

    idx = rng.integers(0, n, size=(n_boot, n))
    boot_means = d[idx].mean(axis=1)
    boot_ci = [float(np.percentile(boot_means, 2.5)), float(np.percentile(boot_means, 97.5))]

    return {
        "n": n,
        "mean_diff": mean,
        "sd_diff": sd,
        "median_diff": float(np.median(d)),
        "d_z": dz,
        "t_ci95": t_ci,
        "boot_ci95": boot_ci,
        "wilcoxon_p": _paired_wilcoxon(x, y)["p_value"],
        "wins": int(((d if higher_is_better else -d) > 0).sum()),
        "losses": int(((d if higher_is_better else -d) < 0).sum()),
        "ties": int((d == 0).sum()),
    }


def _resource_order_changed(sched_before: pd.DataFrame, sched_after: pd.DataFrame,
                            moved_group: int, instance: dict) -> dict:
    """Detect cross-group operation precedence reversals on finite resources.

    Half-open intervals may touch. Group-first-ST comparisons miss later
    operations crossing a group whose first operation is still earlier.
    UNLIMITED resources impose no processing order.
    """
    after = sched_after.set_index(["g", "p", "s"])
    swapped_resources = set()
    pairs = 0
    for a in sched_before[sched_before.g == moved_group].itertuples():
        if a.CT <= a.ST:
            continue
        for col, prefix in (("assigned_k", "k"), ("assigned_l", "l")):
            resource = getattr(a, col)
            if pd.isna(resource):
                continue
            rid = int(resource)
            if prefix == "k" and instance["machines"][rid]["machine_type"] == "UNLIMITED":
                continue
            aa = after.loc[(a.g, a.p, a.s)]
            others = sched_before[(sched_before.g != moved_group) & (sched_before[col] == rid)]
            for b in others.itertuples():
                if b.CT <= b.ST:
                    continue
                bb = after.loc[(b.g, b.p, b.s)]
                if ((a.CT <= b.ST and bb.CT <= aa.ST)
                        or (b.CT <= a.ST and aa.CT <= bb.ST)):
                    pairs += 1
                    swapped_resources.add(f"{prefix}={rid}:g{int(b.g)}")
    return {"changed": bool(pairs), "swaps": sorted(swapped_resources),
            "crossing_operation_pairs": pairs}


def _holm(p_values):
    order = np.argsort(p_values)
    adjusted = np.empty(len(order))
    running = 0.0
    for rank, index in enumerate(order):
        running = max(running, min(1.0, (len(order) - rank) * p_values[index]))
        adjusted[index] = running
    return adjusted


def _primary_comparisons(all_runs, out):
    """Team-approved HV family; auxiliaries retain raw p and correct W/L/T."""
    rows = []
    for name in CONFIG["instances"]:
        sub = all_runs[all_runs.instance == name]
        b0 = sub[sub.variant == "B0"].sort_values("seed")
        instance_rows = []
        for budget in ("evals", "time"):
            p1 = sub[(sub.variant == "P1") & (sub.budget == budget)].sort_values("seed")
            assert b0.seed.tolist() == p1.seed.tolist()
            for metric in ("HV", "min_oidt", "min_makespan"):
                difference = p1[metric].to_numpy() - b0[metric].to_numpy()
                improvement = difference if metric == "HV" else -difference
                instance_rows.append({
                    "instance": name, "budget": budget, "metric": metric,
                    "mean_diff_P1_minus_B0": float(difference.mean()),
                    "raw_p": _paired_wilcoxon(p1[metric], b0[metric])["p_value"],
                    "wins": int((improvement > 0).sum()),
                    "losses": int((improvement < 0).sum()),
                    "ties": int((improvement == 0).sum()),
                    "direction": "higher" if metric == "HV" else "lower",
                })
        primary = [r for r in instance_rows if r["metric"] == "HV"]
        for row, adjusted in zip(primary, _holm([r["raw_p"] for r in primary])):
            row["holm_p"] = float(adjusted)
        rows.extend(instance_rows)
    save_csv(out / "primary_comparisons.csv", pd.DataFrame(rows))
    return rows


def _build_instance_context() -> dict[str, dict]:
    ctx = {}
    for inst_name in CONFIG["instances"]:
        jpath = processed_json(inst_name)
        inst = load_hnfsm_instance(jpath)
        prep = PreparedRetimingInstance(jpath)
        g_meta = {}
        for g, gops in inst["ops_by_group"].items():
            ov_cats = sorted({
                inst["machines"][k]["machine_category"]
                for op, _, _, _ in gops
                if op["resource_type"] == "OVEN"
                for k in op["eligible_k"]
            })
            prods = sorted({op["product_name"] for op, _, _, _ in gops})
            g_meta[g] = {
                "orig_group": int(gops[0][0]["orig_pr_group"]),
                "batch": int(gops[0][0]["batch_no"]),
                "span": int(inst["group_span"][g]),
                "n_products": len({op["p"] for op, _, _, _ in gops}),
                "oven_categories": "+".join(ov_cats),
                "products": "; ".join(prods[:2]) + ("..." if len(prods) > 2 else ""),
            }
        ctx[inst_name] = {"jpath": jpath, "inst": inst, "prep": prep, "g_meta": g_meta}
    return ctx


def _run_g3_g4(fin: pd.DataFrame, ctx: dict[str, dict], out) -> tuple[pd.DataFrame, pd.DataFrame, dict, dict]:
    move_rows = []
    comp_rows = []
    for inst_name in CONFIG["instances"]:
        c = ctx[inst_name]
        jpath, inst, prep, g_meta = c["jpath"], c["inst"], c["prep"], c["g_meta"]
        sub = fin[(fin.instance == inst_name) & (fin.variant == "P1")]
        for _, r in sub.iterrows():
            order = [int(x) for x in r["order"].split()]
            b0_ms, b0_oi, sched_b0 = hnfsm_decode(inst, order, return_schedule=True)
            res = prep.retime(sched_b0, boundary_only=True, preserve_order=False)
            res_fix = prep.retime(sched_b0, boundary_only=True, preserve_order=True)

            assert res.invariants["is_valid"] and res_fix.invariants["is_valid"]
            assert res_fix.checker["is_valid"]
            assert res.checker["is_valid"], f"Checker failed on {inst_name} {r.budget} seed {r.seed}"
            assert (res.makespan, res.oidt) == (int(r.makespan), int(r.oidt))
            assert (b0_ms, b0_oi) == (int(r.b0_makespan), int(r.b0_oidt))

            d_oidt = int(b0_oi - res.oidt)
            pct_oidt = 100.0 * d_oidt / b0_oi if b0_oi > 0 else 0.0
            row = {
                "instance": inst_name,
                "budget": r.budget,
                "seed": int(r.seed),
                "b0_makespan": int(b0_ms),
                "b0_oidt": int(b0_oi),
                "p1_makespan": int(res.makespan),
                "p1_oidt": int(res.oidt),
                "d_makespan": int(b0_ms - res.makespan),
                "d_oidt": d_oidt,
                "pct_oidt": pct_oidt,
                "moved": bool(res.moved),
                "moved_group": int(res.moved_group) if res.moved else None,
                "old_tg": int(res.old_tg) if res.moved else None,
                "new_tg": int(res.new_tg) if res.moved else None,
                "delta": int(res.delta),
                "fixed_oidt": int(res_fix.oidt),
                "fixed_d_oidt": int(b0_oi - res_fix.oidt),
                "order_change_extra_gain": int(res_fix.oidt - res.oidt),
                "order": r["order"],
            }

            if res.moved:
                g = int(res.moved_group)
                gm = g_meta[g]
                swap_info = _resource_order_changed(sched_b0, res.schedule, g, inst)
                aud_b = oven_interval_details(jpath, sched_b0)
                aud_a = oven_interval_details(jpath, res.schedule)
                imp_comps = []
                comp_deltas = {}
                for k in sorted(aud_b["compartments"]):
                    cb = aud_b["compartments"][k]
                    ca = aud_a["compartments"][k]
                    diff = cb["idle"] - ca["idle"]
                    if diff != 0 or cb["first_st"] != ca["first_st"] or cb["last_ct"] != ca["last_ct"]:
                        comp_deltas[cb["machine_name"]] = int(diff)
                        imp_comps.append(cb["machine_name"])
                        comp_rows.append({
                            "instance": inst_name, "budget": r.budget, "seed": int(r.seed),
                            "moved_group": g, "delta": int(res.delta),
                            "k": int(k), "machine_name": cb["machine_name"],
                            "machine_category": cb["machine_category"],
                            "before_idle": int(cb["idle"]), "after_idle": int(ca["idle"]),
                            "idle_reduction": int(diff),
                            "first_st_shift": int((ca["first_st"] or 0) - (cb["first_st"] or 0)),
                            "last_ct_shift": int((ca["last_ct"] or 0) - (cb["last_ct"] or 0)),
                        })
                row.update({
                    "orig_group": gm["orig_group"], "batch": gm["batch"],
                    "group_span": gm["span"], "oven_categories": gm["oven_categories"],
                    "resource_order_changed": swap_info["changed"],
                    "n_swaps": len(swap_info["swaps"]),
                    "crossing_operation_pairs": swap_info["crossing_operation_pairs"],
                    "compartments_changed": ", ".join(imp_comps),
                    "total_idle_reduction_check": sum(comp_deltas.values()),
                })
            else:
                row.update({
                    "orig_group": None, "batch": None, "group_span": None, "oven_categories": None,
                    "resource_order_changed": False, "n_swaps": 0, "crossing_operation_pairs": 0,
                    "compartments_changed": "", "total_idle_reduction_check": 0,
                })
            move_rows.append(row)

    moves_df = pd.DataFrame(move_rows)
    comps_df = pd.DataFrame(comp_rows)
    save_csv(out / "g3_moves.csv", moves_df)
    save_csv(out / "g3_compartment_impacts.csv", comps_df)
    save_csv(out / "g4_solution_gains.csv",
             moves_df[["instance", "budget", "seed", "b0_makespan", "b0_oidt", "p1_makespan", "p1_oidt",
                       "d_makespan", "d_oidt", "pct_oidt", "moved", "moved_group", "delta"]])

    g3_summary, g4_summary = {}, {}
    for inst_name in CONFIG["instances"]:
        g3_summary[inst_name] = {}
        g4_summary[inst_name] = {}
        for budget in ("evals", "time"):
            sub = moves_df[(moves_df.instance == inst_name) & (moves_df.budget == budget)]
            mv = sub[sub.moved]
            c_sub = comps_df[(comps_df.instance == inst_name) & (comps_df.budget == budget)]
            top_groups = [
                {
                    "group": int(g),
                    "orig_group": int(grp["orig_group"].iloc[0]),
                    "count": int(len(grp)),
                    "median_delta": float(grp["delta"].median()),
                    "median_d_oidt": float(grp["d_oidt"].median()),
                }
                for g, grp in mv.groupby("moved_group")
            ]
            top_groups.sort(key=lambda x: (-x["count"], -x["median_d_oidt"]))

            comp_agg = (
                c_sub.groupby("machine_name").agg(
                    count=("idle_reduction", "size"),
                    total_idle_saved=("idle_reduction", "sum"),
                    mean_idle_saved=("idle_reduction", "mean"),
                    first_st_delayed_count=("first_st_shift", lambda s: int((s > 0).sum())),
                    last_ct_shifted_count=("last_ct_shift", lambda s: int((s != 0).sum())),
                ).sort_values("total_idle_saved", ascending=False)
                if not c_sub.empty else pd.DataFrame()
            )
            g3_summary[inst_name][budget] = {
                "n_solutions": int(len(sub)),
                "n_moved": int(len(mv)),
                "moved_pct": float(100.0 * len(mv) / len(sub)),
                "delta_stats": _describe(mv["delta"]),
                "resource_order_changed_count": int(mv["resource_order_changed"].sum()),
                "resource_order_changed_pct": float(100.0 * mv["resource_order_changed"].mean()),
                "strictly_better_than_fixed_count": int((mv["order_change_extra_gain"] > 0).sum()),
                "extra_gain_over_fixed_stats": _describe(mv["order_change_extra_gain"]),
                "top_moved_groups": top_groups[:8],
                "compartment_impacts": comp_agg.reset_index().to_dict(orient="records") if not comp_agg.empty else [],
            }
            g4_summary[inst_name][budget] = {
                "d_makespan_nonzero": int((sub["d_makespan"] != 0).sum()),
                "d_oidt_all": _describe(sub["d_oidt"]),
                "pct_oidt_all": _describe(sub["pct_oidt"]),
                "d_oidt_moved": _describe(mv["d_oidt"]),
                "pct_oidt_moved": _describe(mv["pct_oidt"]),
                "unique_orders_count": int(sub["order"].nunique()),
            }
    return moves_df, comps_df, g3_summary, g4_summary


def _run_g5(fin: pd.DataFrame, moves_df: pd.DataFrame, out) -> dict:
    g5_summary = {}
    matched_rows = []
    for inst_name in CONFIG["instances"]:
        f_inst = fin[fin.instance == inst_name]
        b0_df = f_inst[(f_inst.variant == "B0") & (f_inst.budget == "evals")]
        p1e_df = f_inst[(f_inst.variant == "P1") & (f_inst.budget == "evals")]
        p1t_df = f_inst[(f_inst.variant == "P1") & (f_inst.budget == "time")]

        b0_pool = pareto_front(zip(b0_df.makespan, b0_df.oidt))
        p1e_pool = pareto_front(zip(p1e_df.makespan, p1e_df.oidt))
        p1t_pool = pareto_front(zip(p1t_df.makespan, p1t_df.oidt))

        all_ms = sorted({int(ms) for pts in (b0_pool, p1e_pool, p1t_pool) for ms, _ in pts})
        pooled_grid = []
        for m in all_ms:
            o_b0 = _oidt_at_makespan(b0_pool, m)
            o_p1e = _oidt_at_makespan(p1e_pool, m)
            o_p1t = _oidt_at_makespan(p1t_pool, m)
            pooled_grid.append({
                "makespan": m, "b0_oidt": o_b0, "p1_evals_oidt": o_p1e, "p1_time_oidt": o_p1t,
                "evals_saving": (o_b0 - o_p1e) if (o_b0 is not None and o_p1e is not None) else None,
                "time_saving": (o_b0 - o_p1t) if (o_b0 is not None and o_p1t is not None) else None,
            })

        ref_ms_list = [471, 475, 480, 490] if inst_name == "BK15" else [980, 990, 1000, 1015, 1030, 1045]
        seed_tests = {}
        for bname, p1_df in (("evals", p1e_df), ("time", p1t_df)):
            tight_b0, tight_p1, tight_ms = [], [], []
            for seed in range(1, 11):
                sb = list(zip(b0_df[b0_df.seed == seed].makespan, b0_df[b0_df.seed == seed].oidt))
                sp = list(zip(p1_df[p1_df.seed == seed].makespan, p1_df[p1_df.seed == seed].oidt))
                m_star = max(min(x for x, _ in sb), min(x for x, _ in sp))
                tight_ms.append(m_star)
                tight_b0.append(_oidt_at_makespan(sb, m_star))
                tight_p1.append(_oidt_at_makespan(sp, m_star))
            tb0, tp1 = np.asarray(tight_b0, float), np.asarray(tight_p1, float)
            matched_rows.extend([
                {"instance": inst_name, "budget": bname, "threshold": "seed_tightest_common",
                 "seed": s + 1, "makespan_cutoff": tight_ms[s], "b0_oidt": tight_b0[s],
                 "p1_oidt": tight_p1[s], "saving": tight_b0[s] - tight_p1[s]}
                for s in range(10)
            ])
            ref_res = {}
            for m in ref_ms_list:
                vb0, vp1 = [], []
                for seed in range(1, 11):
                    ob = _oidt_at_makespan(list(zip(b0_df[b0_df.seed == seed].makespan,
                                                   b0_df[b0_df.seed == seed].oidt)), m)
                    op = _oidt_at_makespan(list(zip(p1_df[p1_df.seed == seed].makespan,
                                                   p1_df[p1_df.seed == seed].oidt)), m)
                    if ob is not None and op is not None:
                        vb0.append(ob)
                        vp1.append(op)
                if len(vb0) >= 6:
                    a, b = np.asarray(vb0, float), np.asarray(vp1, float)
                    ref_res[str(m)] = {
                        "n_seeds": len(vb0),
                        "b0_mean": float(a.mean()), "p1_mean": float(b.mean()),
                        "b0_median": float(np.median(a)), "p1_median": float(np.median(b)),
                        "mean_saving": float((a - b).mean()),
                        "p1_wins": int(np.sum(b < a)), "ties": int(np.sum(b == a)),
                        "wilcoxon": _paired_wilcoxon(a, b),
                    }
            seed_tests[bname] = {
                "tightest_common_makespan": {
                    "cutoffs": tight_ms,
                    "b0_mean": float(tb0.mean()), "p1_mean": float(tp1.mean()),
                    "b0_median": float(np.median(tb0)), "p1_median": float(np.median(tp1)),
                    "mean_saving": float((tb0 - tp1).mean()), "median_saving": float(np.median(tb0 - tp1)),
                    "p1_wins": int(np.sum(tp1 < tb0)), "ties": int(np.sum(tp1 == tb0)),
                    "wilcoxon": _paired_wilcoxon(tb0, tp1),
                },
                "fixed_makespan_thresholds": ref_res,
            }

        sub_mv = moves_df[(moves_df.instance == inst_name) & (moves_df.budget == "evals")]
        rho, sp_p = spearmanr(sub_mv["p1_makespan"], sub_mv["d_oidt"])
        bins = ([(0, 471, "ms=471 (opt)"), (472, 480, "472..480 (knee)"), (481, 9999, ">=481 (low-OIDT)")]
                if inst_name == "BK15"
                else [(0, 990, "<=990 (low-ms)"), (991, 1020, "991..1020 (mid)"), (1021, 9999, ">=1021 (low-OIDT)")])
        regions = []
        for lo_m, hi_m, label in bins:
            rg = sub_mv[(sub_mv.p1_makespan >= lo_m) & (sub_mv.p1_makespan <= hi_m)]
            regions.append({
                "region": label, "n": int(len(rg)),
                "median_d_oidt": float(rg["d_oidt"].median()) if len(rg) else None,
                "mean_d_oidt": float(rg["d_oidt"].mean()) if len(rg) else None,
                "median_pct_oidt": float(rg["pct_oidt"].median()) if len(rg) else None,
            })

        g5_summary[inst_name] = {
            "pooled_fronts": {"B0": b0_pool, "P1_evals": p1e_pool, "P1_time": p1t_pool},
            "pooled_matched_grid": pooled_grid,
            "per_seed_matched_makespan": seed_tests,
            "gain_vs_makespan_spearman": {"rho": float(rho), "p_value": float(sp_p)},
            "gain_by_front_region_evals": regions,
        }
    save_csv(out / "g5_matched_makespan.csv", pd.DataFrame(matched_rows))
    return g5_summary


def _run_g6(fr: pd.DataFrame, runs: pd.DataFrame, s3: dict, ctx: dict[str, dict], out, ref: list[float]):
    p0_front_rows, p0_run_rows = [], []
    p0_checker_ok = True
    for inst_name in CONFIG["instances"]:
        jpath, inst, prep = ctx[inst_name]["jpath"], ctx[inst_name]["inst"], ctx[inst_name]["prep"]
        lo = s3["instances"][inst_name]["normalisation_lower"]
        hi = s3["instances"][inst_name]["normalisation_upper"]
        b0_fin = fr[(fr.instance == inst_name) & (fr.variant == "B0") & (fr.iteration == "final")]
        for seed, grp in b0_fin.groupby("seed"):
            started = perf_counter()
            # Include JSON/metadata preparation in each seed's standalone P0 cost.
            prep = PreparedRetimingInstance(jpath)
            inst = prep.instance
            retimed_pts = []
            for _, r in grp.iterrows():
                order = [int(x) for x in r["order"].split()]
                _, _, sched = hnfsm_decode(inst, order, return_schedule=True)
                res = prep.retime(sched, boundary_only=True, preserve_order=False)
                rep = verify_schedule(jpath, res.schedule, res.makespan, res.oidt)
                if not rep["is_valid"] or not res.invariants["is_valid"]:
                    p0_checker_ok = False
                retimed_pts.append((res.makespan, res.oidt, r["order"], res.moved_group, res.delta))
            nd_pts = pareto_front((m, o) for m, o, _, _, _ in retimed_pts)
            pt_map = {}
            for m, o, ord_s, mg, dl in retimed_pts:
                pt_map.setdefault((float(m), float(o)), (ord_s, mg, dl))
            for m, o in nd_pts:
                ord_s, mg, dl = pt_map[(m, o)]
                p0_front_rows.append({
                    "instance": inst_name, "variant": "P0", "budget": "evals", "seed": int(seed),
                    "makespan": int(m), "oidt": int(o), "moved_group": mg, "delta": dl, "order": ord_s,
                })
            postprocess_s = perf_counter() - started
            b0_elapsed = float(runs[(runs.instance == inst_name) & (runs.variant == "B0")
                                   & (runs.seed == seed)]["elapsed_s"].iloc[0])
            hv_val = hv2d([tuple(p) for p in normalise(nd_pts, lo, hi)], ref)
            p0_run_rows.append({
                "instance": inst_name, "variant": "P0", "budget": "evals", "seed": int(seed),
                "HV": hv_val, "min_makespan": nd_pts[0][0], "min_oidt": nd_pts[-1][1],
                "front_size": len(nd_pts), "evaluations": 15000,
                "b0_elapsed_s": b0_elapsed, "postprocess_s": postprocess_s,
                "elapsed_s": b0_elapsed + postprocess_s,
                "timing_basis": CONFIG["p0_timing"],
            })

    assert p0_checker_ok, "P0 checker validation failed!"
    p0_fronts = pd.DataFrame(p0_front_rows)
    p0_runs = pd.DataFrame(p0_run_rows)
    all_runs = pd.concat([
        runs[runs.variant.isin(["B0", "P1"])][["instance", "variant", "budget", "seed", "HV",
                                              "min_makespan", "min_oidt", "front_size", "evaluations", "elapsed_s"]],
        p0_runs,
    ], ignore_index=True)
    save_csv(out / "g6_p0_vs_p1_runs.csv", all_runs)

    hv_gen_rows = []
    for inst_name in CONFIG["instances"]:
        lo = s3["instances"][inst_name]["normalisation_lower"]
        hi = s3["instances"][inst_name]["normalisation_upper"]
        sub_snap = fr[(fr.instance == inst_name) & (fr.variant.isin(["B0", "P1"]))
                      & (fr.budget == "evals") & (fr.iteration.isin(["50", "100", "200", "300"]))]
        for (var, it, seed), grp in sub_snap.groupby(["variant", "iteration", "seed"]):
            pf = pareto_front(zip(grp.makespan, grp.oidt))
            hv_val = hv2d([tuple(p) for p in normalise(pf, lo, hi)], ref)
            hv_gen_rows.append({
                "instance": inst_name, "variant": var, "iteration": int(it), "evaluations": int(it) * 50,
                "seed": int(seed), "HV": hv_val, "min_makespan": pf[0][0], "min_oidt": pf[-1][1],
            })
    hv_gen_df = pd.DataFrame(hv_gen_rows)
    save_csv(out / "g6_hv_by_generation.csv", hv_gen_df)

    g6_summary = {}
    for inst_name in CONFIG["instances"]:
        r_inst = all_runs[all_runs.instance == inst_name]
        b0_r = r_inst[r_inst.variant == "B0"].sort_values("seed")
        p0_r = r_inst[r_inst.variant == "P0"].sort_values("seed")
        p1e_r = r_inst[(r_inst.variant == "P1") & (r_inst.budget == "evals")].sort_values("seed")
        p1t_r = r_inst[(r_inst.variant == "P1") & (r_inst.budget == "time")].sort_values("seed")
        p0_pool = pareto_front(zip(p0_fronts[p0_fronts.instance == inst_name].makespan,
                                   p0_fronts[p0_fronts.instance == inst_name].oidt))
        hv_traj = {
            var: {
                str(it): {
                    "mean": float(g["HV"].mean()), "median": float(g["HV"].median()), "std": float(g["HV"].std(ddof=1))
                }
                for it, g in hv_gen_df[(hv_gen_df.instance == inst_name) & (hv_gen_df.variant == var)].groupby("iteration")
            }
            for var in ("B0", "P1")
        }
        g6_summary[inst_name] = {
            "p0_checker_valid": True,
            "p0_postprocess_s": _describe(p0_r.postprocess_s),
            "p0_total_elapsed_estimate_s": _describe(p0_r.elapsed_s),
            "p0_timing_basis": CONFIG["p0_timing"],
            "p0_pooled_front": p0_pool,
            "means": {
                "B0": {"HV": float(b0_r.HV.mean()), "min_oidt": float(b0_r.min_oidt.mean()), "min_makespan": float(b0_r.min_makespan.mean())},
                "P0": {"HV": float(p0_r.HV.mean()), "min_oidt": float(p0_r.min_oidt.mean()), "min_makespan": float(p0_r.min_makespan.mean())},
                "P1_evals": {"HV": float(p1e_r.HV.mean()), "min_oidt": float(p1e_r.min_oidt.mean()), "min_makespan": float(p1e_r.min_makespan.mean())},
                "P1_time": {"HV": float(p1t_r.HV.mean()), "min_oidt": float(p1t_r.min_oidt.mean()), "min_makespan": float(p1t_r.min_makespan.mean())},
            },
            "paired_HV": {
                "P0_vs_B0_posthoc_gain": {
                    "mean_diff": float((p0_r.HV.values - b0_r.HV.values).mean()),
                    "wins": int((p0_r.HV.values > b0_r.HV.values).sum()),
                    "wilcoxon_p": _paired_wilcoxon(p0_r.HV, b0_r.HV)["p_value"],
                },
                "P1_evals_vs_P0_baldwinian_gain": {
                    "mean_diff": float((p1e_r.HV.values - p0_r.HV.values).mean()),
                    "wins": int((p1e_r.HV.values > p0_r.HV.values).sum()),
                    "losses": int((p1e_r.HV.values < p0_r.HV.values).sum()),
                    "wilcoxon_p": _paired_wilcoxon(p1e_r.HV, p0_r.HV)["p_value"],
                },
                "P1_time_vs_P0": {
                    "mean_diff": float((p1t_r.HV.values - p0_r.HV.values).mean()),
                    "wins": int((p1t_r.HV.values > p0_r.HV.values).sum()),
                    "losses": int((p1t_r.HV.values < p0_r.HV.values).sum()),
                    "wilcoxon_p": _paired_wilcoxon(p1t_r.HV, p0_r.HV)["p_value"],
                },
            },
            "hv_by_generation_evals": hv_traj,
        }
    return p0_fronts, all_runs, hv_gen_df, g6_summary


def _run_g7(all_runs: pd.DataFrame, trace: pd.DataFrame, hv_gen_df: pd.DataFrame, rng, out):
    g7_effects = {}
    for inst_name in CONFIG["instances"]:
        r_inst = all_runs[all_runs.instance == inst_name]
        b0_r = r_inst[r_inst.variant == "B0"].sort_values("seed")
        p0_r = r_inst[r_inst.variant == "P0"].sort_values("seed")
        p1e_r = r_inst[(r_inst.variant == "P1") & (r_inst.budget == "evals")].sort_values("seed")
        p1t_r = r_inst[(r_inst.variant == "P1") & (r_inst.budget == "time")].sort_values("seed")
        g7_effects[inst_name] = {
            "P1_evals_minus_B0_HV": _effect_ci(p1e_r.HV, b0_r.HV, rng, CONFIG["bootstrap_samples"]),
            "P1_time_minus_B0_HV": _effect_ci(p1t_r.HV, b0_r.HV, rng, CONFIG["bootstrap_samples"]),
            "P1_evals_minus_P0_HV": _effect_ci(p1e_r.HV, p0_r.HV, rng, CONFIG["bootstrap_samples"]),
            "P1_evals_minus_B0_min_oidt": _effect_ci(p1e_r.min_oidt, b0_r.min_oidt, rng, CONFIG["bootstrap_samples"], higher_is_better=False),
            "P1_evals_minus_B0_min_makespan": _effect_ci(p1e_r.min_makespan, b0_r.min_makespan, rng, CONFIG["bootstrap_samples"], higher_is_better=False),
        }

    bk50_r = all_runs[all_runs.instance == "BK50"]
    b0_50 = bk50_r[bk50_r.variant == "B0"].set_index("seed")
    p0_50 = bk50_r[bk50_r.variant == "P0"].set_index("seed")
    p1e_50 = bk50_r[(bk50_r.variant == "P1") & (bk50_r.budget == "evals")].set_index("seed")
    p1t_50 = bk50_r[(bk50_r.variant == "P1") & (bk50_r.budget == "time")].set_index("seed")

    seed_rows = [
        {
            "seed": s,
            "b0_HV": float(b0_50.loc[s, "HV"]), "p0_HV": float(p0_50.loc[s, "HV"]),
            "p1_evals_HV": float(p1e_50.loc[s, "HV"]), "p1_time_HV": float(p1t_50.loc[s, "HV"]),
            "d_HV_evals": float(p1e_50.loc[s, "HV"] - b0_50.loc[s, "HV"]),
            "d_HV_time": float(p1t_50.loc[s, "HV"] - b0_50.loc[s, "HV"]),
            "b0_ms": float(b0_50.loc[s, "min_makespan"]), "p1_ms": float(p1e_50.loc[s, "min_makespan"]),
            "b0_oidt": float(b0_50.loc[s, "min_oidt"]), "p1_oidt": float(p1e_50.loc[s, "min_oidt"]),
            "b0_HV_rank": int((b0_50["HV"] > b0_50.loc[s, "HV"]).sum() + 1),
            "p1_HV_rank": int((p1e_50["HV"] > p1e_50.loc[s, "HV"]).sum() + 1),
        }
        for s in range(1, 11)
    ]
    seed_df = pd.DataFrame(seed_rows)
    save_csv(out / "g7_seed_details.csv", seed_df)

    seed35_trace = {}
    for s in (3, 5):
        snap_rows = []
        for var in ("B0", "P1"):
            tr = trace[(trace.instance == "BK50") & (trace.variant == var) & (trace.budget == "evals") & (trace.seed == s)]
            hg = hv_gen_df[(hv_gen_df.instance == "BK50") & (hv_gen_df.variant == var) & (hv_gen_df.seed == s)].set_index("iteration")
            for gen in (1, 50, 100, 200, 300):
                row_t = tr[tr.generation == gen].iloc[0]
                snap_rows.append({
                    "variant": var, "generation": gen,
                    "pop_min_ms": float(row_t["min_makespan"]), "pop_min_oidt": float(row_t["min_oidt"]),
                    "front_HV": float(hg.loc[gen, "HV"]) if gen in hg.index else None,
                })
        seed35_trace[f"seed_{s}"] = snap_rows

    return g7_effects, seed_df, seed_rows, seed35_trace


def _run_g8(fr: pd.DataFrame, p0_fronts: pd.DataFrame, s2r: dict, s2r_metrics: pd.DataFrame, ref: list[float], out):
    g8_summary = {}
    g8_rows = []
    for inst_name in CONFIG["instances"]:
        r2_ref = s2r["instances"][inst_name]["R2"]
        pf5 = [tuple(p) for p in r2_ref["pf_star"]]
        lo5, hi5 = r2_ref["normalisation_lower"], r2_ref["normalisation_upper"]
        hv_pf5 = hv2d([tuple(p) for p in normalise(pf5, lo5, hi5)], ref)

        m5 = s2r_metrics[(s2r_metrics.instance == inst_name) & (s2r_metrics.scope == "R2") & (s2r_metrics.iteration == 300)]
        for algo, grp in m5.groupby("algorithm"):
            g8_rows.append({
                "instance": inst_name, "method": algo, "source": "Stage2 R2 (300 it)",
                "RHA_mean": float(grp.RHA.mean()), "RHA_median": float(grp.RHA.median()),
                "RHA_std": float(grp.RHA.std(ddof=1)),
                "DPF_raw_mean": float(grp.DPF_raw.mean()),
                "min_ms_mean": float(grp.min_makespan.mean()), "min_oidt_mean": float(grp.min_oidt.mean()),
            })

        variants_data = {
            "B0 (Stage3)": fr[(fr.instance == inst_name) & (fr.variant == "B0") & (fr.iteration == "final")],
            "P0 (B0+posthoc)": p0_fronts[p0_fronts.instance == inst_name],
            "P1 (evals)": fr[(fr.instance == inst_name) & (fr.variant == "P1") & (fr.budget == "evals") & (fr.iteration == "final")],
            "P1 (time)": fr[(fr.instance == inst_name) & (fr.variant == "P1") & (fr.budget == "time") & (fr.iteration == "final")],
        }
        s3_vs_pf5 = {}
        for label, df_v in variants_data.items():
            rhas, dpfs, mss, ois = [], [], [], []
            for _, grp in df_v.groupby("seed"):
                pf = pareto_front(zip(grp.makespan, grp.oidt))
                rhas.append(100.0 * hv2d([tuple(p) for p in normalise(pf, lo5, hi5)], ref) / hv_pf5)
                dpfs.append(dpf(pf, pf5))
                mss.append(pf[0][0])
                ois.append(pf[-1][1])
            pool_pf = pareto_front(zip(df_v.makespan, df_v.oidt))
            pool_rha = 100.0 * hv2d([tuple(p) for p in normalise(pool_pf, lo5, hi5)], ref) / hv_pf5
            pf5_dom = sum(any(_dominates(q, p) for q in pool_pf) for p in pf5)
            cand_dom = sum(any(_dominates(q, p) for q in pf5) for p in pool_pf)
            combined_pf = pareto_front(pf5 + pool_pf)
            from_cand = sum(p in set(pool_pf) for p in combined_pf)

            g8_rows.append({
                "instance": inst_name, "method": label, "source": "Stage3 final",
                "RHA_mean": float(np.mean(rhas)), "RHA_median": float(np.median(rhas)),
                "RHA_std": float(np.std(rhas, ddof=1)),
                "DPF_raw_mean": float(np.mean(dpfs)),
                "min_ms_mean": float(np.mean(mss)), "min_oidt_mean": float(np.mean(ois)),
            })
            s3_vs_pf5[label] = {
                "RHA_seed_mean": float(np.mean(rhas)), "RHA_seed_median": float(np.median(rhas)),
                "RHA_pooled": float(pool_rha),
                "DPF_raw_mean": float(np.mean(dpfs)),
                "pooled_front": pool_pf,
                "pf5_dominated_by_pooled": f"{pf5_dom}/{len(pf5)}",
                "pooled_dominated_by_pf5": f"{cand_dom}/{len(pool_pf)}",
                "combined_pf_size": len(combined_pf),
                "combined_pf_from_candidate": from_cand,
                "combined_pf_candidate_exclusive": sum(p in set(pool_pf) and p not in set(pf5) for p in combined_pf),
                "combined_pf_candidate_shared": sum(p in set(pool_pf) and p in set(pf5) for p in combined_pf),
                "combined_pf": combined_pf,
            }
        g8_summary[inst_name] = {
            "stage2_5algo_pf_star": pf5,
            "stage2_normalisation": {"lower": lo5, "upper": hi5},
            "stage2_rha300_rank": s2r["instances"][inst_name]["R2_rha300_rank"],
            "stage3_on_stage2_axes": s3_vs_pf5,
        }

    g8_df = pd.DataFrame(g8_rows)
    save_csv(out / "g8_vs_five_algos.csv", g8_df)
    return g8_df, g8_summary


def _make_figures(fig_dir, moves_df, g5_summary, all_runs, hv_gen_df, g6_summary,
                  g7_effects, seed_df, trace, g8_df, g8_summary) -> None:
    # Figure 1 (G3)
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.2))
    for col_i, inst_name in enumerate(CONFIG["instances"]):
        mv = moves_df[(moves_df.instance == inst_name) & (moves_df.budget == "evals") & moves_df.moved]
        ax_hist = axes[0, col_i]
        ax_hist.hist(mv["delta"], bins=15, color="#1f56d1", alpha=0.85, edgecolor="white")
        med_d = mv["delta"].median()
        ax_hist.axvline(med_d, color="#d6283c", linestyle="--", linewidth=1.5, label=f"median = {med_d:.0f} min")
        ax_hist.set_title(f"{inst_name} P1 (evals): Move Shift Δ Distribution (n={len(mv)})")
        ax_hist.set_xlabel("Delay Δ [min] (100% Δ > 0)")
        ax_hist.set_ylabel("Front solutions")
        ax_hist.legend()
        ax_hist.grid(axis="y", linestyle=":", alpha=0.5)

        ax_grp = axes[1, col_i]
        top_g = mv["moved_group"].value_counts().head(8)
        labels = [f"G{int(g)}" for g in top_g.index]
        ax_grp.barh(labels[::-1], top_g.values[::-1], color="#e8590c", alpha=0.88)
        swaps = moves_df[(moves_df.instance == inst_name) & moves_df.moved].groupby("budget").resource_order_changed.agg(["sum", "size"])
        counts = "; ".join(f"{b}: {int(swaps.loc[b, 'sum'])}/{int(swaps.loc[b, 'size'])}" for b in ("evals", "time"))
        ax_grp.set_title(f"{inst_name}: Moved Groups (evals)\nOperation-order changes — {counts}", fontsize=10)
        ax_grp.set_xlabel("Move count across 10 seeds")
        ax_grp.grid(axis="x", linestyle=":", alpha=0.5)
    fig.suptitle("G3: Retiming Move Shifts (Δ) and Frequently Moved Groups", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(fig_dir / "g3-delta-and-groups.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    # Figure 2 (G4)
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8))
    groups_plot = [
        ("BK15\nevals", moves_df[(moves_df.instance == "BK15") & (moves_df.budget == "evals")]),
        ("BK15\ntime", moves_df[(moves_df.instance == "BK15") & (moves_df.budget == "time")]),
        ("BK50\nevals", moves_df[(moves_df.instance == "BK50") & (moves_df.budget == "evals")]),
        ("BK50\ntime", moves_df[(moves_df.instance == "BK50") & (moves_df.budget == "time")]),
    ]
    colors = ["#1f56d1", "#6f9bff", "#e8590c", "#f8b27a"]
    for ax, metric, ylabel, title in (
        (axes[0], "d_oidt", "OIDT reduction per solution [min]", "Absolute OIDT Reduction (d_oidt)"),
        (axes[1], "pct_oidt", "Relative OIDT reduction [%]", "Relative OIDT Reduction (% of B0 OIDT)"),
    ):
        data = [g[metric].to_numpy() for _, g in groups_plot]
        bp = ax.boxplot(data, tick_labels=[k for k, _ in groups_plot], patch_artist=True, showfliers=False)
        for patch, c in zip(bp["boxes"], colors):
            patch.set_facecolor(c)
            patch.set_alpha(0.35)
        for i, (arr, c) in enumerate(zip(data, colors), start=1):
            jitter = np.linspace(-0.14, 0.14, len(arr)) if len(arr) > 1 else np.array([0.0])
            ax.scatter(np.full_like(arr, i, dtype=float) + jitter, arr, color=c, s=18, alpha=0.75, zorder=3)
            ax.text(i, np.median(arr), f" {np.median(arr):.1f}", va="bottom", ha="left", fontsize=8.5, fontweight="bold")
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.grid(axis="y", linestyle=":", alpha=0.5)
    fig.suptitle("G4: Per-Solution OIDT Gain on P1 Final Fronts", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(fig_dir / "g4-solution-gains.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    # Figure 3 (G5)
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.5))
    for col_i, inst_name in enumerate(CONFIG["instances"]):
        pf = g5_summary[inst_name]["pooled_fronts"]
        ax_f = axes[0, col_i]
        for key, label, col, mk, ls in (
            ("B0", "B0 (10-seed pooled)", "#6c757d", "s", "--"),
            ("P1_evals", "P1 evals (10-seed pooled)", "#1f56d1", "o", "-"),
            ("P1_time", "P1 time (10-seed pooled)", "#2b8a3e", "^", "-."),
        ):
            pts = pf[key]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            ax_f.step(xs, ys, where="post", color=col, linestyle=ls, linewidth=1.8, label=label)
            ax_f.scatter(xs, ys, color=col, marker=mk, s=42, zorder=4)
        ax_f.set_title(f"{inst_name}: Pooled Pareto Front & Matched-Makespan OIDT")
        ax_f.set_xlabel("Makespan [min]")
        ax_f.set_ylabel("OIDT [min]")
        ax_f.legend(fontsize=8.5)
        ax_f.grid(linestyle=":", alpha=0.5)

        ax_loc = axes[1, col_i]
        sub_e = moves_df[(moves_df.instance == inst_name) & (moves_df.budget == "evals")]
        sc = ax_loc.scatter(sub_e["p1_makespan"], sub_e["d_oidt"], c=sub_e["delta"],
                            cmap="viridis", s=38, alpha=0.88, edgecolors="#222222", linewidths=0.5)
        cbar = fig.colorbar(sc, ax=ax_loc)
        cbar.set_label("Move Δ [min]")
        rho_info = g5_summary[inst_name]["gain_vs_makespan_spearman"]
        ax_loc.set_title(f"{inst_name} P1 (evals): Where OIDT Gain Occurs (Spearman r={rho_info['rho']:.2f})")
        ax_loc.set_xlabel("Final makespan [min]")
        ax_loc.set_ylabel("Per-solution OIDT reduction d_oidt [min]")
        ax_loc.grid(linestyle=":", alpha=0.5)
    fig.suptitle("G5: Front Region Gains & Matched-Makespan OIDT Comparison", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(fig_dir / "g5-front-location-and-matched-oidt.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    # Figure 4 (G6)
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.2))
    for col_i, inst_name in enumerate(CONFIG["instances"]):
        ax_bar = axes[0, col_i]
        r_inst = all_runs[all_runs.instance == inst_name]
        labels = ["B0\n(no retime)", "P0\n(post-hoc)", "P1\n(time)", "P1\n(evals)"]
        series_list = [
            r_inst[r_inst.variant == "B0"].sort_values("seed")["HV"].to_numpy(),
            r_inst[r_inst.variant == "P0"].sort_values("seed")["HV"].to_numpy(),
            r_inst[(r_inst.variant == "P1") & (r_inst.budget == "time")].sort_values("seed")["HV"].to_numpy(),
            r_inst[(r_inst.variant == "P1") & (r_inst.budget == "evals")].sort_values("seed")["HV"].to_numpy(),
        ]
        cols = ["#6c757d", "#f59f00", "#2b8a3e", "#1f56d1"]
        bp = ax_bar.boxplot(series_list, tick_labels=labels, patch_artist=True, showfliers=False)
        for patch, c in zip(bp["boxes"], cols):
            patch.set_facecolor(c)
            patch.set_alpha(0.32)
        for i, (arr, c) in enumerate(zip(series_list, cols), start=1):
            jit = np.linspace(-0.12, 0.12, len(arr))
            ax_bar.scatter(np.full_like(arr, i, dtype=float) + jit, arr, color=c, s=22, zorder=3)
            ax_bar.text(i, arr.mean(), f" μ={arr.mean():.3f}", va="bottom", ha="left", fontsize=8.5, fontweight="bold")
        ax_bar.set_title(f"{inst_name}: B0 vs P0 (post-hoc) vs P1 (in-loop)")
        ax_bar.set_ylabel("Normalised HV (10 seeds)")
        ax_bar.grid(axis="y", linestyle=":", alpha=0.5)

        ax_conv = axes[1, col_i]
        for var, col, mk in (("B0", "#6c757d", "s"), ("P1", "#1f56d1", "o")):
            sub_g = hv_gen_df[(hv_gen_df.instance == inst_name) & (hv_gen_df.variant == var)]
            agg = sub_g.groupby("evaluations")["HV"].agg(["mean", "std"]).reset_index()
            ax_conv.errorbar(agg["evaluations"], agg["mean"], yerr=agg["std"], marker=mk,
                             color=col, capsize=3, linewidth=1.8, label=f"{var} (mean ± sd)")
        p0_mean = g6_summary[inst_name]["means"]["P0"]["HV"]
        ax_conv.axhline(p0_mean, color="#f59f00", linestyle="--", linewidth=1.5,
                        label=f"P0 (B0@15k + 1x retime) = {p0_mean:.3f}")
        ax_conv.set_title(f"{inst_name}: HV Convergence by Evaluations")
        ax_conv.set_xlabel("Evaluations")
        ax_conv.set_ylabel("Normalised HV")
        ax_conv.legend(fontsize=8.5)
        ax_conv.grid(linestyle=":", alpha=0.5)
    fig.suptitle("G6: Post-hoc (P0) vs In-loop Retiming (P1) & HV Convergence", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(fig_dir / "g6-p0-vs-p1-convergence.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    # Figure 5 (G7)
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.4))
    ax_s = axes[0]
    bar_cols = ["#d6283c" if v < 0 else "#1f56d1" for v in seed_df["d_HV_evals"]]
    ax_s.bar(seed_df["seed"], seed_df["d_HV_evals"], color=bar_cols, alpha=0.85)
    ax_s.axhline(0, color="#222222", linewidth=1)
    ax_s.axhline(seed_df["d_HV_evals"].mean(), color="#2b8a3e", linestyle="--",
                 label=f"mean={seed_df['d_HV_evals'].mean():.3f} (d_z={g7_effects['BK50']['P1_evals_minus_B0_HV']['d_z']:.2f})")
    ax_s.set_xticks(range(1, 11))
    ax_s.set_title("BK50: Per-Seed ΔHV (P1_evals − B0)")
    ax_s.set_xlabel("Seed")
    ax_s.set_ylabel("HV(P1) − HV(B0)")
    ax_s.legend(fontsize=8.5)
    ax_s.grid(axis="y", linestyle=":", alpha=0.5)

    for ax, s in zip(axes[1:], (3, 5)):
        for var, col, ls in (("B0", "#6c757d", "--"), ("P1", "#1f56d1", "-")):
            tr = trace[(trace.instance == "BK50") & (trace.variant == var) & (trace.budget == "evals") & (trace.seed == s)]
            ax.plot(tr["evaluations"], tr["min_oidt"], color=col, linestyle=ls, linewidth=1.8,
                    label=f"{var} pop min OIDT")
        ax_hv = ax.twinx()
        for var, col, mk in (("B0", "#6c757d", "s"), ("P1", "#1f56d1", "o")):
            hg = hv_gen_df[(hv_gen_df.instance == "BK50") & (hv_gen_df.variant == var) & (hv_gen_df.seed == s)]
            ax_hv.plot(hg["evaluations"], hg["HV"], color=col, marker=mk, linestyle=":", linewidth=1.3,
                       markersize=5, alpha=0.85, label=f"{var} HV")
        ax_hv.set_ylim(0.0, 1.08)
        y_min, y_max = ax.get_ylim()
        ax.set_ylim(y_min, y_max + (y_max - y_min) * 0.18)
        ax.set_title(f"BK50 Seed {s}: B0 Rank #{int(seed_df[seed_df.seed==s]['b0_HV_rank'].iloc[0])} vs P1")
        ax.set_xlabel("Evaluations")
        ax.set_ylabel("Population min OIDT [min]")
        ax_hv.set_ylabel("Normalised HV (dotted)")
        h1, l1 = ax.get_legend_handles_labels()
        h2, l2 = ax_hv.get_legend_handles_labels()
        ax.legend(h1 + h2, l1 + l2, loc="upper center", ncol=2, fontsize=7.5, frameon=True, framealpha=0.9)
        ax.grid(linestyle=":", alpha=0.5)
    fig.suptitle("G7: BK50 Seed-Level ΔHV & Seeds 3 and 5: Observed Trajectories", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(fig_dir / "g7-bk50-seed35-and-effects.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    # Figure 6 (G8)
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.2))
    order_methods = ["SMPSO", "OMOPSO", "GDE3", "SPEA2", "NSGA-II", "B0 (Stage3)", "P0 (B0+posthoc)", "P1 (time)", "P1 (evals)"]
    bar_c = ["#adb5bd"] * 5 + ["#6c757d", "#f59f00", "#2b8a3e", "#1f56d1"]
    for col_i, inst_name in enumerate(CONFIG["instances"]):
        ax_rha = axes[0, col_i]
        sub_g8 = g8_df[g8_df.instance == inst_name].copy()
        sub_g8["method"] = pd.Categorical(sub_g8["method"], categories=order_methods, ordered=True)
        sub_g8 = sub_g8.sort_values("method")
        ax_rha.barh(sub_g8["method"].astype(str), sub_g8["RHA_mean"], color=bar_c, alpha=0.88)
        ax_rha.axvline(100.0, color="#d6283c", linestyle="--", linewidth=1.2, label="Stage 2 5-algo PF* (100%)")
        for idx_y, val in enumerate(sub_g8["RHA_mean"]):
            ax_rha.text(val + 0.6, idx_y, f"{val:.1f}%", va="center", fontsize=8)
        ax_rha.set_xlim(0, 115)
        ax_rha.set_title(f"{inst_name}: RHA (10-seed mean) vs Stage 2 5-Algo PF*", pad=20)
        ax_rha.set_xlabel("RHA [%] (HV ratio to 5-algorithm PF*)")
        ax_rha.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), frameon=False, fontsize=8)
        ax_rha.grid(axis="x", linestyle=":", alpha=0.5)

        ax_pf = axes[1, col_i]
        pf5 = g8_summary[inst_name]["stage2_5algo_pf_star"]
        p1e_pool = g8_summary[inst_name]["stage3_on_stage2_axes"]["P1 (evals)"]["pooled_front"]
        p0_pool = g8_summary[inst_name]["stage3_on_stage2_axes"]["P0 (B0+posthoc)"]["pooled_front"]
        for pts, lbl, col, mk, ls in (
            (pf5, "Stage 2 5-algo PF* (R2)", "#222222", "s", "--"),
            (p0_pool, "P0 (B0 + posthoc)", "#f59f00", "^", "-."),
            (p1e_pool, "P1 (evals, 10-seed pooled)", "#1f56d1", "o", "-"),
        ):
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            ax_pf.step(xs, ys, where="post", color=col, linestyle=ls, linewidth=1.6, label=lbl)
            ax_pf.scatter(xs, ys, color=col, marker=mk, s=40, zorder=4)
        ax_pf.set_title(f"{inst_name}: P1 & P0 vs 5-Algorithm PF*")
        ax_pf.set_xlabel("Makespan [min]")
        ax_pf.set_ylabel("OIDT [min]")
        ax_pf.legend(fontsize=8.5)
        ax_pf.grid(linestyle=":", alpha=0.5)
    fig.suptitle("G8: P1 & P0 Placed Against Stage 2 Five-Algorithm Benchmark (R2)", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(fig_dir / "g8-p1-vs-five-algorithms.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    out = results_dir("stage3-granular")
    fig_dir = out / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(CONFIG["bootstrap_seed"])
    ref = CONFIG["hv_reference_vector"]

    fr = pd.read_csv(RESULTS / "stage3-b0-p1" / "fronts.csv")
    fr["iteration_str"] = fr["iteration"].astype(str)
    last_it = fr.groupby(["instance", "variant", "budget", "seed"]).iteration.transform("max")
    fin = fr[fr.iteration == last_it].copy()
    runs = pd.read_csv(RESULTS / "stage3-b0-p1" / "runs.csv")
    trace = pd.read_csv(RESULTS / "stage3-b0-p1" / "trace.csv")
    s3 = load_json(RESULTS / "stage3-b0-p1" / "summary.json")
    s2r = load_json(RESULTS / "stage2-reproduction-a" / "summary.json")
    s2r_metrics = pd.read_csv(RESULTS / "stage2-reproduction-a" / "metrics.csv")

    ctx = _build_instance_context()
    moves_df, comps_df, g3_summary, g4_summary = _run_g3_g4(fin, ctx, out)
    g5_summary = _run_g5(fin, moves_df, out)
    # Use iteration_str == 'final' for G6/G8 snapshots
    fr_str = fr.assign(iteration=fr["iteration_str"])
    p0_fronts, all_runs, hv_gen_df, g6_summary = _run_g6(fr_str, runs, s3, ctx, out, ref)
    primary = _primary_comparisons(all_runs, out)
    g7_effects, seed_df, seed_rows, seed35_trace = _run_g7(all_runs, trace, hv_gen_df, rng, out)
    g8_df, g8_summary = _run_g8(fr_str, p0_fronts, s2r, s2r_metrics, ref, out)

    _make_figures(fig_dir, moves_df, g5_summary, all_runs, hv_gen_df, g6_summary,
                  g7_effects, seed_df, trace, g8_df, g8_summary)

    save_json(out / "summary.json", {
        "config": CONFIG,
        "analysis_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "primary_comparisons": primary,
        "G3_moves": g3_summary,
        "G4_solutions": g4_summary,
        "G5_fronts": g5_summary,
        "G6_p0_vs_p1": g6_summary,
        "G7_effect_sizes_and_bk50_seeds": {
            "effects": g7_effects,
            "bk50_per_seed": seed_rows,
            "bk50_seed35_trace": seed35_trace,
        },
        "G8_vs_five_algos": g8_summary,
    })

    for inst_name in CONFIG["instances"]:
        g3e = g3_summary[inst_name]["evals"]
        g4e = g4_summary[inst_name]["evals"]
        g5t = g5_summary[inst_name]["per_seed_matched_makespan"]["evals"]["tightest_common_makespan"]
        m6 = g6_summary[inst_name]["means"]
        p6 = g6_summary[inst_name]["paired_HV"]
        e7 = g7_effects[inst_name]["P1_evals_minus_B0_HV"]
        s8 = g8_summary[inst_name]["stage3_on_stage2_axes"]
        print(f"\n=== {inst_name} ===")
        print(f"G3: moved={g3e['n_moved']}/{g3e['n_solutions']}, med_delta={g3e['delta_stats']['median']:.1f}, "
              f"order_changed={g3e['resource_order_changed_count']}/{g3e['n_moved']} ({g3e['resource_order_changed_pct']:.1f}%)")
        print(f"G4: d_oidt med={g4e['d_oidt_all']['median']:.1f} ({g4e['pct_oidt_all']['median']:.1f}%)")
        print(f"G5 tightest common ms: B0={g5t['b0_mean']:.1f} vs P1={g5t['p1_mean']:.1f}, wins={g5t['p1_wins']}/10, p={g5t['wilcoxon']['p_value']:.4g}")
        print(f"G6 HV: B0={m6['B0']['HV']:.3f} -> P0={m6['P0']['HV']:.3f} (p={p6['P0_vs_B0_posthoc_gain']['wilcoxon_p']:.4g}) "
              f"-> P1_evals={m6['P1_evals']['HV']:.3f} (p={p6['P1_evals_vs_P0_baldwinian_gain']['wilcoxon_p']:.4g})")
        print(f"G7 HV diff={e7['mean_diff']:.3f}, d_z={e7['d_z']:.2f}, t_CI95=[{e7['t_ci95'][0]:.3f}, {e7['t_ci95'][1]:.3f}]")
        print(f"G8 RHA: P1_evals={s8['P1 (evals)']['RHA_seed_mean']:.1f}% (pooled={s8['P1 (evals)']['RHA_pooled']:.1f}%), dom={s8['P1 (evals)']['pf5_dominated_by_pooled']}")
    print(f"\nsaved -> {out}")


if __name__ == "__main__":
    main()
