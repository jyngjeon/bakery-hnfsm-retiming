"""Can the HNFSM decoder reproduce a retimed schedule from some group order?

The decoder places each group at the earliest feasible T_g given the groups
placed before it. A Retiming move delays one group g (Delta > 0) while every
other group stays put, so g's old slot is still feasible given all other
groups, hence given any subset of them. Under any order the decoder therefore
puts g at or before its old T_g, never at the retimed one (up to the greedy
first-fit resource choice). This script checks the argument on the stored
stage3 P1 fronts: for every retimed front schedule it sorts the groups by
their retimed start, decodes that order and compares.

Usage: uv run python experiments/stage3-reachability.py
Output: results/stage3-reachability/{summary.json, reachability.csv}
"""

from __future__ import annotations

import pandas as pd

from bakery.decoder import hnfsm_decode, load_hnfsm_instance
from bakery.io import save_csv, save_json
from bakery.paths import RESULTS, processed_json, results_dir
from bakery.retiming import PreparedRetimingInstance

CONFIG = {
    "experiment": "Reachability of retimed schedules by the HNFSM decoder",
    "source": "results/stage3-b0-p1/fronts.csv (P1 variants, last snapshot per run)",
    "redecode_order": "groups sorted by retimed start time (min ST over the group's operations), stable",
    "decoder": {"oidt": "union", "oven_rule": "first_fit", "cobake": "any"},
}

POLICY = {  # stage3 variant -> retime() options
    "P1": {"boundary_only": True, "preserve_order": False},
    "P1-all": {"boundary_only": False, "preserve_order": False},
    "P1-fixed": {"boundary_only": True, "preserve_order": True},
    "P1-all-fixed": {"boundary_only": False, "preserve_order": True},
}


def main() -> None:
    out = results_dir("stage3-reachability")
    fr = pd.read_csv(RESULTS / "stage3-b0-p1" / "fronts.csv")
    fr = fr[fr.variant.isin(POLICY)]
    last = fr.groupby(["instance", "variant", "budget", "seed"]).iteration.transform("max")
    fr = fr[fr.iteration == last].drop_duplicates(["instance", "variant", "order"])

    rows = []
    for inst_name in ("BK15", "BK50"):
        path = processed_json(inst_name)
        inst = load_hnfsm_instance(path)
        prep = PreparedRetimingInstance(path)
        for _, r in fr[fr.instance == inst_name].iterrows():
            order = [int(x) for x in r.order.split()]
            _, _, sched = hnfsm_decode(inst, order, return_schedule=True)
            res = prep.retime(sched, **POLICY[r.variant])
            row = {"instance": inst_name, "variant": r.variant, "budget": r.budget, "seed": int(r.seed),
                   "moved": bool(res.moved), "makespan": res.makespan, "oidt": res.oidt}
            if res.moved:
                st = res.schedule.groupby("g")["ST"].min()
                new_order = [int(g) for g in st.sort_values(kind="stable").index]
                ms2, oi2, s2 = hnfsm_decode(inst, new_order, return_schedule=True)
                g = res.moved_group
                g_redecoded = int(s2[s2.g == g]["ST"].min())
                row.update({
                    "moved_group": g, "old_tg": res.old_tg, "new_tg": res.new_tg,
                    "redecode_makespan": ms2, "redecode_oidt": oi2,
                    "same_objectives": (ms2, oi2) == (res.makespan, res.oidt),
                    "redecode_weakly_dominates": ms2 <= res.makespan and oi2 <= res.oidt,
                    "moved_group_start_retimed": int(st[g]),
                    "moved_group_start_redecoded": g_redecoded,
                    "moved_group_placed_earlier": g_redecoded < int(st[g]),
                })
            rows.append(row)

    df = pd.DataFrame(rows)
    save_csv(out / "reachability.csv", df)
    summary = {}
    for inst_name, d in df.groupby("instance"):
        m = d[d.moved]
        summary[inst_name] = {
            "front_schedules": int(len(d)),
            "moved": int(len(m)),
            "redecode_same_objectives": int(m.same_objectives.sum()),
            "redecode_weakly_dominates_retimed": int(m.redecode_weakly_dominates.sum()),
            "moved_group_placed_earlier": int(m.moved_group_placed_earlier.sum()),
        }
        print(inst_name, summary[inst_name])
    save_json(out / "summary.json", {"config": CONFIG, "instances": summary})
    print(f"saved -> {out}")


if __name__ == "__main__":
    main()
