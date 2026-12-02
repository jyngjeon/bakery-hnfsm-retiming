"""Tests for oven interval audit and Gantt plotting (src/bakery/gantt.py)."""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from bakery.checker import verify_schedule
from bakery.decoder import hnfsm_decode, load_hnfsm_instance
from bakery.gantt import oven_interval_details, plot_oven_gantt
from bakery.paths import REPO_ROOT, processed_json


def test_oven_audit_matches_checker_table1_and_bk15():
    for path in (
        REPO_ROOT / "tests" / "data" / "paper-table1-example.json",
        processed_json("BK15"),
    ):
        inst = load_hnfsm_instance(path)
        ms, oi, df = hnfsm_decode(inst, inst["group_ids"], return_schedule=True)
        _, oi_m2, _ = hnfsm_decode(inst, inst["group_ids"], return_schedule=False, oidt="m2")
        rep = verify_schedule(path, df, reported_makespan=ms, reported_oidt=oi)
        audit = oven_interval_details(path, df)

        assert audit["makespan"] == ms
        assert audit["oidt_union"] == oi == rep["oidt"]
        assert audit["oidt_m2"] == oi_m2
        for k, comp in audit["compartments"].items():
            assert sum(e - s for s, e in comp["idle_intervals"]) == comp["idle"]
            assert comp["idle"] == rep["oven_breakdown"][k]["idle"]

        fig, ax = plt.subplots()
        _, plotted_audit = plot_oven_gantt(path, df, title="Test Gantt", ax=ax)
        assert plotted_audit["oidt_union"] == oi
        plt.close(fig)
