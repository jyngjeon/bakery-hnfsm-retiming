"""jMetalPy problem wrapper: real vector -> SPV -> HNFSM decoder -> (makespan, OIDT).

With ``retiming`` set (P1), the decoded schedule is post-processed by one-group
Event-Point Retiming (bakery.retiming) and the retimed objectives are returned
to the optimiser. The solution still encodes only the group order; the retimed
schedule is rebuilt by decode -> retime (both deterministic).

Search-time evaluations call retime(audit=False) by default (direction A,
docs/direction-2026-12-07.md): the same move and objectives without the
checker, invariant and JSON hash checks. ``schedule()`` (used for the final
front) always runs the full audit.

Ported from the original stage-1 notebook (cell 23); the incomplete wrapper of
cell 20 was dropped.
"""

from __future__ import annotations

from pathlib import Path

from jmetal.core.problem import FloatProblem
from jmetal.core.solution import FloatSolution

from bakery.decoder import INFEASIBLE, hnfsm_decode, load_hnfsm_instance, spv_to_group_order
from bakery.retiming import PreparedRetimingInstance


class BakerySchedulingProblem(FloatProblem):
    def __init__(self, json_path: str | Path, retiming: dict | None = None,
                 audit_evaluations: bool = False, **decode_kwargs):
        """decode_kwargs are passed to hnfsm_decode (oven_rule, cobake, oidt).

        retiming: None for B0. For P1, a dict of retime() options
        (boundary_only, preserve_order), e.g. {} for the defaults.
        Retiming computes the union OIDT only, so other OIDT definitions are refused.
        audit_evaluations: run the full Retiming audit in every evaluation as well
        (the behaviour before direction A).
        """
        super().__init__()
        self.inst = load_hnfsm_instance(json_path)
        self.decode_kwargs = decode_kwargs
        self.retiming = None if retiming is None else dict(retiming)
        self.audit_evaluations = audit_evaluations
        self.prepared = None
        if self.retiming is not None:
            if decode_kwargs.get("oidt", "union") != "union":
                raise ValueError("Retiming supports only the union OIDT")
            self.prepared = PreparedRetimingInstance(json_path)
        n = len(self.inst["group_ids"])
        self.lower_bound = [0.0] * n
        self.upper_bound = [1.0] * n
        self.obj_directions = [self.MINIMIZE, self.MINIMIZE]
        self.obj_labels = ["Makespan", "OIDT"]
        self.eval_count = 0

    def number_of_variables(self) -> int:
        return len(self.lower_bound)

    def number_of_objectives(self) -> int:
        return 2

    def number_of_constraints(self) -> int:
        return 0

    def decode(self, variables):
        """Group order for a real vector."""
        return spv_to_group_order(variables, self.inst["group_ids"])

    def schedule(self, order, *, audit: bool = True):
        """(makespan, OIDT, schedule, retime result or None) for a group order.

        B0: the HNFSM schedule. P1: the retimed schedule. Infeasible orders keep
        the decoder penalty and are not retimed.
        """
        ms, oidt, sched = hnfsm_decode(self.inst, order, return_schedule=True, **self.decode_kwargs)
        if self.prepared is None or ms >= INFEASIBLE or sched is None:
            return ms, oidt, sched, None
        res = self.prepared.retime(sched, audit=audit, **self.retiming)
        return res.makespan, res.oidt, res.schedule, res

    def evaluate(self, solution: FloatSolution) -> FloatSolution:
        order = self.decode(solution.variables)
        if self.prepared is None:
            ms, oidt, _ = hnfsm_decode(self.inst, order, **self.decode_kwargs)
        else:
            ms, oidt, _, _ = self.schedule(order, audit=self.audit_evaluations)
        solution.objectives[0] = float(ms)
        solution.objectives[1] = float(oidt)
        self.eval_count += 1
        return solution

    def name(self) -> str:
        return "BakeryHNFSM"
