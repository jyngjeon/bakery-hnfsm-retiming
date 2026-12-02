"""Stage 2 Gantt audit & BK50 min-OIDT (1208 vs paper 1243) root-cause check.

Decodes key schedules, verifies them with bakery.checker.verify_schedule,
cross-checks per-compartment idle intervals against OIDT (union and M2),
renders oven Gantt charts, and quantifies the BK50 9-vs-10 compartment and
OIDT-definition effects.

Usage: uv run python experiments/stage2-gantt-audit.py
Output: results/stage2-gantt-audit/{summary.json, schedules/*.csv, figures/*.png}
"""

from __future__ import annotations

import copy
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from bakery.checker import verify_schedule
from bakery.decoder import hnfsm_decode, load_hnfsm_instance
from bakery.gantt import oven_interval_details, plot_oven_gantt
from bakery.io import save_csv, save_json
from bakery.paths import REPO_ROOT, RESULTS, processed_json, results_dir

CONFIG = {
    "experiment": "Gantt chart oven-idle audit & BK50 OIDT 1208 root-cause analysis",
    "nsga2_source": "results/stage2-nsga2/fronts.csv",
    "decoder": {"oidt": "union", "oven_rule": "first_fit", "cobake": "any", "batch": "expanded"},
}


def _make_bk50_10comp(inst9: dict, insert_before_oven8: bool = True) -> dict:
    """Restore missing Oven 7 (orig_machine_id=20) into Oven B (k=17..20) -> 10 compartments."""
    inst10 = copy.deepcopy(inst9)
    k_new = 24
    inst10["machines"][k_new] = {
        "k": k_new, "orig_machine_id": 20, "machine_name": "Oven 7 (restored)",
        "machine_category": "Oven B", "machine_type": "OVEN",
    }
    inst10["oven_k"] = sorted(inst10["oven_k"] + [k_new])
    for gops in inst10["ops_by_group"].values():
        for op, _, _, _ in gops:
            if op["resource_type"] == "OVEN" and 17 in op["eligible_k"]:
                ek = list(op["eligible_k"])
                if insert_before_oven8 and 20 in ek:
                    ek.insert(ek.index(20), k_new)
                else:
                    ek.append(k_new)
                op["eligible_k"] = ek
    return inst10


def _audit_case(case_id: str, title: str, json_path: Path, inst: dict, order: list[int],
                sched_dir: Path, fig_dir: Path) -> dict:
    ms, oi_union, df = hnfsm_decode(inst, order, return_schedule=True, oidt="union")
    _, oi_m2, _ = hnfsm_decode(inst, order, return_schedule=False, oidt="m2")
    rep = verify_schedule(json_path, df, reported_makespan=ms, reported_oidt=oi_union)
    audit = oven_interval_details(json_path, df)

    assert rep["is_valid"], f"{case_id} failed verify_schedule: {rep['violations_by_rule']}"
    assert audit["oidt_union"] == oi_union == rep["oidt"]
    assert audit["oidt_m2"] == oi_m2
    for k, comp in audit["compartments"].items():
        gap_sum = sum(e - s for s, e in comp["idle_intervals"])
        assert gap_sum == comp["idle"] == rep["oven_breakdown"][k]["idle"]

    csv_path = sched_dir / f"{case_id}.csv"
    save_csv(csv_path, df)

    fig_path = fig_dir / f"{case_id}.png"
    fig, ax = plt.subplots(figsize=(13, max(3.6, 0.72 * len(audit["compartments"]) + 1.4)))
    plot_oven_gantt(json_path, df, title=title, ax=ax)
    fig.tight_layout()
    fig.savefig(fig_path, dpi=160, bbox_inches="tight")
    plt.close(fig)

    comp_rows = [
        {
            "k": c["k"], "machine_name": c["machine_name"], "machine_category": c["machine_category"],
            "n_ops": c["n_ops"], "n_groups": c["n_groups"],
            "first_st": c["first_st"], "last_ct": c["last_ct"], "span": c["span"],
            "busy_union": c["busy_union"], "raw_pt": c["raw_pt"],
            "cobake_overlap": c["cobake_overlap"], "idle": c["idle"], "m2": c["m2"],
            "idle_intervals": c["idle_intervals"],
        }
        for c in audit["compartments"].values()
    ]
    return {
        "case_id": case_id,
        "title": title,
        "json_path": str(json_path.relative_to(REPO_ROOT)),
        "schedule_csv": str(csv_path.relative_to(REPO_ROOT)),
        "figure_png": str(fig_path.relative_to(REPO_ROOT)),
        "makespan": int(ms),
        "oidt_union": int(oi_union),
        "oidt_m2": int(oi_m2),
        "total_cobake_overlap": int(audit["total_cobake_overlap"]),
        "checker_valid": bool(rep["is_valid"]),
        "order": list(map(int, order)),
        "compartments": comp_rows,
    }


if __name__ == "__main__":
    out = results_dir("stage2-gantt-audit")
    sched_dir = out / "schedules"
    fig_dir = out / "figures"
    sched_dir.mkdir(parents=True, exist_ok=True)
    fig_dir.mkdir(parents=True, exist_ok=True)

    fronts = pd.read_csv(RESULTS / "stage2-nsga2" / "fronts.csv")

    t1_path = REPO_ROOT / "tests" / "data" / "paper-table1-example.json"
    bk15_path = processed_json("BK15")
    bk50_path = processed_json("BK50")

    inst_t1 = load_hnfsm_instance(t1_path)
    inst15 = load_hnfsm_instance(bk15_path)
    inst50 = load_hnfsm_instance(bk50_path)

    f15 = fronts[(fronts.instance == "BK15") & (fronts.iteration == 300)]
    r15_e1 = f15.sort_values(["makespan", "oidt"]).iloc[0]
    r15_e2 = f15.sort_values(["oidt", "makespan"]).iloc[0]

    f50 = fronts[(fronts.instance == "BK50") & (fronts.iteration == 300)]
    r50_s1_e2 = f50[f50.seed == 1].sort_values(["oidt", "makespan"]).iloc[0]
    r50_min_oi = f50.sort_values(["oidt", "makespan"]).iloc[0]
    r50_min_ms = f50.sort_values(["makespan", "oidt"]).iloc[0]

    cases_spec = [
        ("table1-example", "Paper Table 1 Example", t1_path, inst_t1, inst_t1["group_ids"]),
        ("bk15-natural", "BK15 Natural Order (1..16)", bk15_path, inst15, inst15["group_ids"]),
        ("bk15-nsga2-e1", f"BK15 NSGA-II E1 (seed {int(r15_e1['seed'])})", bk15_path, inst15,
         [int(x) for x in r15_e1["order"].split()]),
        ("bk15-nsga2-e2", f"BK15 NSGA-II E2 (seed {int(r15_e2['seed'])})", bk15_path, inst15,
         [int(x) for x in r15_e2["order"].split()]),
        ("bk50-natural", "BK50 Natural Order (1..62)", bk50_path, inst50, inst50["group_ids"]),
        ("bk50-nsga2-min-ms", f"BK50 NSGA-II Min Makespan (seed {int(r50_min_ms['seed'])})", bk50_path, inst50,
         [int(x) for x in r50_min_ms["order"].split()]),
        ("bk50-nsga2-seed1-e2", "BK50 NSGA-II Seed 1 Min OIDT (R1 protocol = 1243)", bk50_path, inst50,
         [int(x) for x in r50_s1_e2["order"].split()]),
        ("bk50-nsga2-min-oidt", f"BK50 NSGA-II Min OIDT = 1208 (seed {int(r50_min_oi['seed'])})", bk50_path, inst50,
         [int(x) for x in r50_min_oi["order"].split()]),
    ]

    cases = {}
    for cid, title, jpath, inst, order in cases_spec:
        res = _audit_case(cid, title, jpath, inst, order, sched_dir, fig_dir)
        cases[cid] = res
        print(f"[{cid}] ms={res['makespan']}, OIDT(union)={res['oidt_union']}, "
              f"OIDT(M2)={res['oidt_m2']}, overlap={res['total_cobake_overlap']}, valid={res['checker_valid']}")

    # BK50 9-vs-10 compartment sensitivity over all iter=300 NSGA-II front orders
    inst50_10_mid = _make_bk50_10comp(inst50, insert_before_oven8=True)
    inst50_10_end = _make_bk50_10comp(inst50, insert_before_oven8=False)

    comp_rows = []
    for _, row in f50.iterrows():
        order = [int(x) for x in row["order"].split()]
        ms9, oi9, _ = hnfsm_decode(inst50, order)
        ms10m, oi10m, _ = hnfsm_decode(inst50_10_mid, order)
        ms10e, oi10e, _ = hnfsm_decode(inst50_10_end, order)
        comp_rows.append({
            "seed": int(row["seed"]),
            "ms_9": int(ms9), "oidt_9": int(oi9), "oidt_m2_9": int(row["oidt_m2"]),
            "ms_10_mid": int(ms10m), "oidt_10_mid": int(oi10m),
            "ms_10_end": int(ms10e), "oidt_10_end": int(oi10e),
            "changed_mid": (ms9, oi9) != (ms10m, oi10m),
            "changed_end": (ms9, oi9) != (ms10e, oi10e),
        })
    comp_df = pd.DataFrame(comp_rows)
    save_csv(out / "bk50-9vs10-compartments.csv", comp_df)

    # Summary of 1208 vs 1243 cause
    c1208 = cases["bk50-nsga2-min-oidt"]
    c1243 = cases["bk50-nsga2-seed1-e2"]
    row_1208_10 = comp_df[(comp_df.seed == int(r50_min_oi["seed"])) & (comp_df.oidt_9 == 1208)].iloc[0].to_dict()
    row_1243_10 = comp_df[(comp_df.seed == 1) & (comp_df.oidt_9 == 1243)].iloc[0].to_dict()

    bk50_root_cause = {
        "paper_e2": {"makespan": 995, "oidt": 1243, "compartments": 10},
        "repro_seed1_r1_min_oidt": {"makespan": c1243["makespan"], "oidt_union": c1243["oidt_union"], "oidt_m2": c1243["oidt_m2"]},
        "repro_overall_min_oidt": {"seed": int(r50_min_oi["seed"]), "makespan": c1208["makespan"],
                                   "oidt_union": c1208["oidt_union"], "oidt_m2": c1208["oidt_m2"],
                                   "cobake_overlap": c1208["total_cobake_overlap"]},
        "seed_distribution_min_oidt_iter300": {
            "seeds_reaching_below_1243": [int(s) for s in f50[f50.oidt < 1243].seed.unique()],
            "min": int(f50.groupby("seed").oidt.min().min()),
            "median": float(f50.groupby("seed").oidt.min().median()),
            "max": int(f50.groupby("seed").oidt.min().max()),
        },
        "compartments_9_vs_10_on_iter300_fronts": {
            "total_front_orders": int(len(comp_df)),
            "unchanged_when_oven7_inserted_before_oven8": int((~comp_df.changed_mid).sum()),
            "unchanged_when_oven7_appended_last": int((~comp_df.changed_end).sum()),
            "order_1208_9vs10": row_1208_10,
            "order_1243_9vs10": row_1243_10,
        },
        "findings": [
            "OIDT definition: 1208 is union OIDT; literal M2 on the same schedule is 149 (1059 min co-bake overlap), "
            "showing paper E2 (1243) aligns with the union scale rather than raw M2 with unrestricted overlap.",
            "9 vs 10 compartments: Under first_fit on the 1208 order, restoring missing Oven 7 in Oven B produces the "
            "exact same (1022, 1208) schedule because Oven 6 (2 ops) and Oven 8 (3 ops) are lightly loaded and never spill into a 5th compartment.",
            "On orders where groups DO spill into a 5th Oven B compartment (e.g., seed 1 1243 -> 2503), greedy first_fit "
            "places a group earlier onto the extra compartment, creating long idle spans and cascading downstream.",
            "Seed pool & makespan tradeoff: Under the paper's 1-run protocol (seed 1), min OIDT is 1243 (makespan 1056). "
            "1208 comes from 1 of 10 seeds (seed 8) and trades +27 min makespan (1022 vs paper E2 995) for -35 min OIDT.",
        ],
    }

    save_json(out / "summary.json", {"config": CONFIG, "cases": cases, "bk50_oidt_1208_analysis": bk50_root_cause})
    print(f"saved -> {out}")
