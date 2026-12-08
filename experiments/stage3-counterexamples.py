"""G1/G2 counterexamples using unchanged HNFSM, Retiming and Checker.

Reproduce with: uv run --locked python experiments/stage3-counterexamples.py
No MOEA run or large-instance permutation enumeration is performed.
"""
from itertools import permutations
from pathlib import Path
import hashlib
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from bakery.checker import verify_schedule
from bakery.decoder import INFEASIBLE, hnfsm_decode
from bakery.io import save_json
from bakery.paths import REPO_ROOT, RESULTS, processed_json, results_dir
from bakery.retiming import PreparedRetimingInstance, schedule_for_export

CONFIG = {
    "experiment": "Stage 3 G1/G2 first-fit counterexamples",
    "synthetic": "tests/data/retiming-first-fit-counterexample.json",
    "actual_order": "tests/data/retiming-bk50-left-shift-order.json",
    "decoder": {"oven_rule": "first_fit", "cobake": "any", "oidt": "union"},
    "retiming": {"boundary_only": True, "preserve_order": False, "audit": True},
    "scope": "all two permutations only for the synthetic instance; no BK global optimality claim",
}


def first_fit_attempt(instance, baseline, order, group, target):
    """Diagnostic reconstruction of one first-fit attempt against the prefix.

    This is evidence only; production decoding/feasibility is checked separately.
    Default any co-baking allows same-group oven overlaps.
    """
    prefix = set(order[:order.index(group)])
    fixed = []
    for row in baseline[baseline.g.isin(prefix)].itertuples():
        resource = (("l", int(row.assigned_l)) if pd.notna(row.assigned_l)
                    else ("k", int(row.assigned_k)) if pd.notna(row.assigned_k) else None)
        fixed.append({"key": (row.g, row.p, row.s), "resource": resource,
                      "ST": int(row.ST), "CT": int(row.CT)})
    chosen, trace = [], []
    for op, a, b, _ in instance["group_constrained"][group]:
        st, ct = int(target + a), int(target + b)
        kind = "l" if op["resource_type"] == "EMPLOYEE" else "k"
        eligible = op["eligible_l"] if kind == "l" else op["eligible_k"]
        options, picked = [], None
        for index in eligible:
            resource, blockers = (kind, index), []
            if kind == "l":
                employee = instance["employees"][index]
                if st < employee["start_l"] or ct > employee["end_l"]:
                    blockers.append("outside shift")
            finite = kind == "l" or instance["machines"][index]["machine_type"] != "UNLIMITED"
            oven = kind == "k" and instance["machines"][index]["machine_type"] == "OVEN"
            if finite:
                for other in fixed + ([] if oven else chosen):
                    if other["resource"] == resource and st < other["CT"] and other["ST"] < ct:
                        blockers.append({"key": list(other["key"]), "ST": other["ST"], "CT": other["CT"]})
            options.append({"resource": list(resource), "blockers": blockers})
            if not blockers:
                picked = resource
                break
        key = (group, op["p"], op["s"])
        trace.append({"key": list(key), "ST": st, "CT": ct, "tried": options,
                      "selected": list(picked) if picked else None})
        if picked is None:
            return {"success": False, "failed_key": list(key), "trace": trace}
        chosen.append({"key": key, "resource": picked, "ST": st, "CT": ct})
    return {"success": True, "trace": trace}


def reproduce_case(name, path, order, out):
    prep = PreparedRetimingInstance(path)
    instance = prep.instance
    ms, oi, baseline = hnfsm_decode(instance, order, return_schedule=True)
    result = prep.retime(baseline, **CONFIG["retiming"])
    before_check = verify_schedule(path, baseline, ms, oi)
    after_check = verify_schedule(path, result.schedule, result.makespan, result.oidt)
    assert before_check["is_valid"] and after_check["is_valid"] and result.invariants["is_valid"]
    prefix = order[:order.index(result.moved_group) + 1]
    _, _, prefix_df = hnfsm_decode(instance, prefix, return_schedule=True)
    op0 = next(op for op, *_ in instance["ops_by_group"][result.moved_group]
               if op["p"] == 1 and op["s"] == 1)
    first = prefix_df[(prefix_df.g == result.moved_group) & (prefix_df.p == 1) & (prefix_df.s == 1)].iloc[0]
    prefix_tg = int(first.ST - op0["WT"])
    assert prefix_tg == result.old_tg
    diagnostic = first_fit_attempt(instance, baseline, order, result.moved_group, result.new_tg)
    assert not diagnostic["success"]
    schedule_for_export(baseline).to_csv(out / f"{name}-before.csv", index=False)
    schedule_for_export(result.schedule).to_csv(out / f"{name}-after.csv", index=False)
    record = {
        "case": name, "input": path.relative_to(REPO_ROOT).as_posix(),
        "input_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "order": order,
        "before": [int(ms), int(oi)], "after": [result.makespan, result.oidt],
        "moved_group": result.moved_group, "old_tg": result.old_tg,
        "new_tg": result.new_tg, "delta": result.delta, "prefix_decode_tg": prefix_tg,
        "checker_violations_before": before_check["total_violations"],
        "checker_violations_after": after_check["total_violations"],
        "invariants_valid": result.invariants["is_valid"], "first_fit_attempt": diagnostic,
    }
    if name == "synthetic":
        assert (ms, oi, result.makespan, result.oidt, result.delta) == (9, 0, 8, 0, -1)
        decoded = []
        for permutation in permutations(instance["group_ids"]):
            a, b, df = hnfsm_decode(instance, permutation, return_schedule=True)
            if a < INFEASIBLE:
                assert verify_schedule(path, df, a, b)["is_valid"]
            decoded.append({"order": list(permutation), "makespan": int(a), "oidt": int(b),
                            "decoder_feasible": a < INFEASIBLE})
        assert [(r["makespan"], r["oidt"]) for r in decoded if r["decoder_feasible"]] == [(9, 0)]
        assert instance["group_span"][2] == 8
        record.update({"all_permutations": decoded,
                       "pareto_proof": {"makespan_lower_bound": 8, "oidt_lower_bound": 0,
                                        "reason": "T_2 >= 0 and group 2 span = 8; union OIDT >= 0; valid (8,0) attains both.",
                                        "scope": "this synthetic instance only"}})
    else:
        assert (ms, oi, result.makespan, result.oidt, result.delta) == (1088, 1630, 1088, 1625, -5)
        source = pd.read_csv(RESULTS / "stage3-b0-p1/fronts.csv")
        match = source[(source.instance == "BK50") & (source.variant == "B0")
                       & (source.seed == 6) & (source.iteration.astype(str) == "50")]
        assert " ".join(map(str, order)) in set(match.order)
    return record


def _make_figure(out):
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.1), sharey=True)
    for ax, suffix, title, makespan in zip(axes, ("before", "after"),
                                         ("First-fit decode [1,2]: (9,0)", "Fixed-assignment Retiming: (8,0)"), (9, 8)):
        df = pd.read_csv(out / f"synthetic-{suffix}.csv")
        for row in df[df.assigned_k.notna()].itertuples():
            y = int(row.assigned_k)
            color = "#6c757d" if row.g == 1 else "#1f56d1"
            ax.barh(y, row.CT - row.ST, left=row.ST, height=0.48, color=color,
                    alpha=0.88, edgecolor="white")
            ax.text((row.ST + row.CT) / 2, y, f"G{row.g} P{row.p}", color="white",
                    ha="center", va="center", fontsize=9)
        ax.axvline(makespan, color="#d6283c", linestyle="--", label=f"makespan={makespan}")
        ax.set(title=title, xlabel="Time [min]", xlim=(-0.2, 10))
        ax.set_yticks([1, 2, 3], ["M1", "M2", "Oven"])
        ax.grid(axis="x", linestyle=":", alpha=0.5)
        ax.legend(loc="upper left", fontsize=9)
    fig.suptitle("G1/G2: First-fit Can Miss an Earlier Feasible Assignment", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(out / "first-fit-counterexample.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


def main():
    out = results_dir("stage3-counterexamples")
    actual = json.loads((REPO_ROOT / CONFIG["actual_order"]).read_text(encoding="utf-8"))
    cases = [reproduce_case("synthetic", REPO_ROOT / CONFIG["synthetic"], [1, 2], out),
             reproduce_case("bk50", processed_json("BK50"), actual["order"], out)]
    save_json(out / "summary.json", {"config": CONFIG, "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "cases": cases})
    _make_figure(out)
    print([(c["case"], c["before"], c["after"], c["delta"]) for c in cases])


if __name__ == "__main__":
    main()
