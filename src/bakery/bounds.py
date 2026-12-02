"""Analytical makespan lower bounds for an HNFSM instance (M1-M19).

All bounds hold for any feasible schedule (decoder or exact CP-SAT):
- max_group_span: longest single product group duration (including initial WT).
- machine_pool_lbs: for each distinct eligible_k pool of SINGLE machines,
  min_head + ceil(sum_PT / |S|) + min_tail.
- oven_pool_lbs: for each distinct eligible_k pool of OVEN compartments,
  min_head + ceil(sum_g |union(oven_ivs_{g,S})| / |S|) + min_tail
  (different groups may not share a compartment; same-group overlap is allowed).
- employee_shift_lb: earliest time t where cumulative available shift minutes
  across employees reach total employee PT (after min_head), plus min_tail.
"""

from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path

from bakery.decoder import load_hnfsm_instance


def _union_length(intervals: list[tuple[int, int]]) -> int:
    if not intervals:
        return 0
    ivs = sorted(intervals)
    cur_s, cur_e = ivs[0]
    total = 0
    for s_t, e_t in ivs[1:]:
        if s_t <= cur_e:
            if e_t > cur_e:
                cur_e = e_t
        else:
            total += cur_e - cur_s
            cur_s, cur_e = s_t, e_t
    total += cur_e - cur_s
    return total


def compute_makespan_lower_bounds(json_path: str | Path) -> dict:
    """Compute exact analytical makespan lower bounds from an instance JSON."""
    inst = load_hnfsm_instance(json_path)
    ops_by_group = inst["ops_by_group"]
    group_span = inst["group_span"]
    single_set = set(inst["single_k"])

    # 1. Longest single product group
    max_g = max(group_span, key=group_span.get)
    max_group_span = int(group_span[max_g])

    # 2. SINGLE machine pools (by distinct eligible_k tuple)
    mpool_pt: dict[tuple[int, ...], int] = defaultdict(int)
    mpool_head: dict[tuple[int, ...], list[int]] = defaultdict(list)
    mpool_tail: dict[tuple[int, ...], list[int]] = defaultdict(list)
    for g, gops in ops_by_group.items():
        gspan = group_span[g]
        for op, rs, re, _ in gops:
            if op["resource_type"] == "MACHINE":
                ek = tuple(sorted(op["eligible_k"]))
                if ek and set(ek) <= single_set:
                    mpool_pt[ek] += int(op["PT"])
                    mpool_head[ek].append(rs)
                    mpool_tail[ek].append(gspan - re)

    machine_pool_lbs = []
    for ek, pt in sorted(mpool_pt.items()):
        hd = min(mpool_head[ek])
        tl = min(mpool_tail[ek])
        lb = hd + math.ceil(pt / len(ek)) + tl
        names = [inst["machines"][k]["machine_name"] for k in ek]
        machine_pool_lbs.append({
            "pool_k": list(ek), "machine_names": names, "capacity": len(ek),
            "sum_pt": pt, "min_head": hd, "min_tail": tl, "lb": int(lb),
        })

    # 3. OVEN compartment pools (same-group co-baking allowed, cross-group forbidden)
    opool_group_ivs: dict[tuple[int, ...], dict[int, list[tuple[int, int]]]] = defaultdict(lambda: defaultdict(list))
    opool_head: dict[tuple[int, ...], list[int]] = defaultdict(list)
    opool_tail: dict[tuple[int, ...], list[int]] = defaultdict(list)
    for g, gops in ops_by_group.items():
        gspan = group_span[g]
        for op, rs, re, _ in gops:
            if op["resource_type"] == "OVEN":
                ek = tuple(sorted(op["eligible_k"]))
                opool_group_ivs[ek][g].append((rs, re))
                opool_head[ek].append(rs)
                opool_tail[ek].append(gspan - re)

    oven_pool_lbs = []
    for ek, by_g in sorted(opool_group_ivs.items()):
        sum_union = sum(_union_length(ivs) for ivs in by_g.values())
        hd = min(opool_head[ek])
        tl = min(opool_tail[ek])
        lb = hd + math.ceil(sum_union / len(ek)) + tl
        names = [inst["machines"][k]["machine_name"] for k in ek]
        oven_pool_lbs.append({
            "pool_k": list(ek), "machine_names": names, "compartments": len(ek),
            "sum_group_union": int(sum_union), "min_head": hd, "min_tail": tl, "lb": int(lb),
        })

    # 4. Shift-aware employee capacity pools (by distinct eligible_l tuple)
    epool_pt: dict[tuple[int, ...], int] = defaultdict(int)
    epool_head: dict[tuple[int, ...], list[int]] = defaultdict(list)
    epool_tail: dict[tuple[int, ...], list[int]] = defaultdict(list)
    for g, gops in ops_by_group.items():
        gspan = group_span[g]
        for op, rs, re, _ in gops:
            if op["resource_type"] == "EMPLOYEE":
                el = tuple(sorted(op["eligible_l"]))
                epool_pt[el] += int(op["PT"])
                epool_head[el].append(rs)
                epool_tail[el].append(gspan - re)

    employee_pool_lbs = []
    for el, pt in sorted(epool_pt.items()):
        hd = min(epool_head[el])
        tl = min(epool_tail[el])
        emps = [inst["employees"][l] for l in el]
        max_end = max(e["end_l"] for e in emps)
        # Binary search for smallest integer t_finish where cumulative capacity >= pt
        lo_t, hi_t = hd, max_end
        while lo_t < hi_t:
            mid = (lo_t + hi_t) // 2
            cap = sum(max(0, min(mid, e["end_l"]) - max(hd, e["start_l"])) for e in emps)
            if cap >= pt:
                hi_t = mid
            else:
                lo_t = mid + 1
        max_cap = sum(max(0, e["end_l"] - max(hd, e["start_l"])) for e in emps)
        if max_cap < pt:
            lb = None
        else:
            lb = int(lo_t + tl)
        employee_pool_lbs.append({
            "pool_l": list(el), "n_employees": len(el), "sum_pt": pt,
            "min_head": hd, "min_tail": tl, "earliest_finish_lb": int(lo_t) if lb is not None else None,
            "lb": lb,
        })

    candidates = [("max_group_span", max_group_span, f"group {max_g}")]
    if machine_pool_lbs:
        best_m = max(machine_pool_lbs, key=lambda x: x["lb"])
        candidates.append(("machine_pool", best_m["lb"], ", ".join(best_m["machine_names"])))
    if oven_pool_lbs:
        best_o = max(oven_pool_lbs, key=lambda x: x["lb"])
        candidates.append(("oven_pool", best_o["lb"], ", ".join(best_o["machine_names"])))
    valid_emp = [e for e in employee_pool_lbs if e["lb"] is not None]
    if valid_emp:
        best_e = max(valid_emp, key=lambda x: x["lb"])
        candidates.append(("employee_shift", best_e["lb"], f"{best_e['n_employees']} employees"))

    kind, overall_lb, detail = max(candidates, key=lambda x: x[1])
    return {
        "max_group_span": {"group": int(max_g), "lb": max_group_span},
        "machine_pool_lbs": machine_pool_lbs,
        "oven_pool_lbs": oven_pool_lbs,
        "employee_pool_lbs": employee_pool_lbs,
        "overall_lb": int(overall_lb),
        "bottleneck": {"kind": kind, "detail": detail},
    }
