"""Oven interval audit and Gantt chart plotting for HNFSM schedules.

Visualises per-compartment busy intervals, same-group co-baking overlaps,
and exact idle gaps so the Gantt chart can be cross-checked directly
against OIDT (both union and literal M2 definitions).
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import pandas as pd

from bakery.checker import _merge_intervals, _to_optional_int


def _assign_sublanes(ops: list[dict]) -> tuple[list[dict], int]:
    """Greedy lane packing for overlapping same-group ops on one compartment."""
    lane_ends: list[int] = []
    placed = []
    for op in sorted(ops, key=lambda r: (r["ST"], r["CT"], r["g"], r["p"])):
        lane = None
        for idx, end_t in enumerate(lane_ends):
            if op["ST"] >= end_t:
                lane = idx
                lane_ends[idx] = op["CT"]
                break
        if lane is None:
            lane = len(lane_ends)
            lane_ends.append(op["CT"])
        placed.append({**op, "lane": lane})
    return placed, max(1, len(lane_ends))


def oven_interval_details(json_path: str | Path, schedule_df: pd.DataFrame) -> dict:
    """Compute exact busy, co-bake overlap, and idle intervals per oven compartment."""
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    machines = {int(m["k"]): m for m in data["machines"]}
    oven_k = sorted(k for k, m in machines.items() if m["machine_type"] == "OVEN")

    ops_by_k: dict[int, list[dict]] = {k: [] for k in oven_k}
    for _, row in schedule_df.iterrows():
        ak = _to_optional_int(row["assigned_k"])
        if ak is not None and ak in ops_by_k:
            ops_by_k[ak].append({
                "g": int(row["g"]),
                "p": int(row["p"]),
                "s": int(row["s"]),
                "product_name": str(row.get("product_name", f"P{int(row['p'])}")),
                "ST": int(round(float(row["ST"]))),
                "CT": int(round(float(row["CT"]))),
                "PT": int(round(float(row["CT"]))) - int(round(float(row["ST"]))),
            })

    compartments = {}
    total_union = 0
    total_m2 = 0
    total_cobake = 0

    for k in oven_k:
        ops = sorted(ops_by_k[k], key=lambda r: (r["ST"], r["CT"], r["g"], r["p"]))
        ivs = [(op["ST"], op["CT"]) for op in ops]
        merged = _merge_intervals(ivs)
        raw_pt = sum(op["PT"] for op in ops)
        if merged:
            first_st = merged[0][0]
            last_ct = merged[-1][1]
            span = last_ct - first_st
            busy_union = sum(e - s for s, e in merged)
            idle_ivs = [(merged[i][1], merged[i + 1][0]) for i in range(len(merged) - 1)]
            idle = span - busy_union
            m2_val = span - raw_pt
        else:
            first_st = last_ct = None
            span = busy_union = idle = m2_val = 0
            idle_ivs = []

        cobake_overlap = raw_pt - busy_union
        total_union += idle
        total_m2 += m2_val
        total_cobake += cobake_overlap

        compartments[k] = {
            "k": k,
            "machine_name": machines[k]["machine_name"],
            "machine_category": machines[k].get("machine_category", ""),
            "n_ops": len(ops),
            "n_groups": len({op["g"] for op in ops}),
            "first_st": first_st,
            "last_ct": last_ct,
            "span": span,
            "busy_union": busy_union,
            "raw_pt": raw_pt,
            "cobake_overlap": cobake_overlap,
            "idle": idle,
            "m2": m2_val,
            "merged_intervals": merged,
            "idle_intervals": idle_ivs,
            "ops": ops,
        }

    makespan = int(round(float(schedule_df["CT"].max()))) if len(schedule_df) else 0
    return {
        "makespan": makespan,
        "oidt_union": total_union,
        "oidt_m2": total_m2,
        "total_cobake_overlap": total_cobake,
        "compartments": compartments,
    }


def plot_oven_gantt(json_path: str | Path, schedule_df: pd.DataFrame,
                    title: str | None = None, ax=None, annotate_gaps: bool = True):
    """Plot an oven compartment Gantt chart highlighting busy bars and OIDT idle gaps."""
    audit = oven_interval_details(json_path, schedule_df)
    comps = audit["compartments"]
    oven_k = sorted(comps.keys())
    makespan = audit["makespan"]

    if ax is None:
        _, ax = plt.subplots(figsize=(13, max(3.6, 0.72 * len(oven_k) + 1.3)))

    all_groups = sorted({op["g"] for c in comps.values() for op in c["ops"]})
    cmap = plt.get_cmap("tab20")
    g_color = {g: cmap(i % 20) for i, g in enumerate(all_groups)}

    row_h = 0.72
    min_gap_label = max(8.0, 0.024 * max(makespan, 1))
    min_op_label = max(14.0, 0.032 * max(makespan, 1))

    y_positions = list(range(len(oven_k)))
    y_labels = []

    for y_idx, k in enumerate(oven_k):
        c = comps[k]
        y_labels.append(f"{c['machine_name']} (k={k})")
        y_bot = y_idx - row_h / 2

        # Active span [first_st, last_ct] background outline
        if c["first_st"] is not None:
            ax.barh(y_idx, c["span"], left=c["first_st"], height=row_h,
                    color="none", edgecolor="#999999", linewidth=0.7, linestyle=":", zorder=1)

        # Idle gap intervals (the exact minutes summed into OIDT union)
        for gs, ge in c["idle_intervals"]:
            gw = ge - gs
            ax.barh(y_idx, gw, left=gs, height=row_h,
                    color="#ffe3d6", edgecolor="#d95f02", hatch="///", linewidth=0.8, alpha=0.85, zorder=2)
            if annotate_gaps and gw >= min_gap_label:
                ax.text(gs + gw / 2, y_idx, f"{gw}m", ha="center", va="center",
                        fontsize=7.5, fontweight="bold", color="#993404", zorder=5,
                        bbox={"boxstyle": "round,pad=0.12", "facecolor": "white", "edgecolor": "none", "alpha": 0.75})

        # Operation bars stacked into sub-lanes when co-baking overlaps
        placed, n_lanes = _assign_sublanes(c["ops"])
        lane_h = row_h / n_lanes
        for op in placed:
            yb = y_bot + op["lane"] * lane_h
            ax.broken_barh([(op["ST"], op["PT"])], (yb + 0.02, max(0.06, lane_h - 0.04)),
                           facecolors=g_color[op["g"]], edgecolor="#222222", linewidth=0.6, alpha=0.92, zorder=3)
            if op["PT"] >= min_op_label and lane_h >= 0.18:
                ax.text(op["ST"] + op["PT"] / 2, yb + lane_h / 2, f"G{op['g']}",
                        ha="center", va="center", fontsize=7, color="white", fontweight="bold", zorder=4)

        # Right-hand numeric summary per compartment
        if c["first_st"] is not None:
            note = f"idle {c['idle']}m | busy {c['busy_union']}m"
            if c["cobake_overlap"] > 0:
                note += f" (co-bake -{c['cobake_overlap']}m)"
        else:
            note = "unused (idle 0m)"
        ax.text(makespan * 1.015, y_idx, note, va="center", ha="left", fontsize=8.5, color="#333333")

    ax.axvline(makespan, color="#111111", linestyle="--", linewidth=1.1, zorder=4)
    ax.set_yticks(y_positions)
    ax.set_yticklabels(y_labels, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(0, makespan * 1.33 if makespan > 0 else 10)
    ax.set_xlabel("Time [min]")
    ax.grid(axis="x", linestyle=":", alpha=0.45)

    summary_str = (f"makespan={makespan} | OIDT(union)={audit['oidt_union']} | "
                   f"OIDT(M2)={audit['oidt_m2']} (co-bake overlap={audit['total_cobake_overlap']})")
    ax.set_title(f"{title}\n{summary_str}" if title else summary_str, fontsize=10.5, pad=26)

    # Legend patches placed cleanly above the plot area so right-hand annotations never collide
    busy_patch = mpatches.Patch(facecolor="#4c78a8", edgecolor="#222222", label="Baking operation (color = group)")
    idle_patch = mpatches.Patch(facecolor="#ffe3d6", edgecolor="#d95f02", hatch="///", label="Oven idle gap (OIDT union)")
    span_patch = mpatches.Patch(facecolor="none", edgecolor="#999999", linestyle=":", label="Active span [first_ST, last_CT]")
    ax.legend(handles=[busy_patch, idle_patch, span_patch], loc="lower center",
              bbox_to_anchor=(0.5, 1.01), ncol=3, fontsize=8, frameon=False)

    return ax, audit
