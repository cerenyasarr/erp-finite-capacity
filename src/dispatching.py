"""Finite-capacity baselines: ERP plan as executed, EDD and SPT dispatching.

All three respect real capacity (one operation per machine at a time),
routing precedence and release dates, so every schedule passes
src/validate.py.

ERP plan as executed
    Keep the infinite plan's machine for every operation and its sequence on
    each machine (by planned start). An order is released to the shop at
    max(InDate, MRP planned start), as an MRP system would release it. Each
    operation then starts as soon as its machine and its predecessor allow.
    This is the realistic outcome of trusting the ERP plan.

EDD / SPT dispatching
    Giffler-Thompson style list scheduling for a flexible job shop:
      1. For every order, its next unscheduled operation is a candidate.
         For each eligible machine the candidate could finish at
         max(ready, machine free) + proc_min.
      2. C* = the earliest such finish over all candidates, on machine m*.
      3. Conflict set = candidates eligible on m* that could start there
         before C*.
      4. Pick one by the rule:
           EDD: earliest order due date,
           SPT: shortest processing time on m*.
         Ties: lower order_id.
      5. Put it on the eligible machine where it finishes first (earliest
         completion time), at max(ready, machine free).
    Building around C* (not just the earliest start) keeps a job from
    being put on a very slow free machine when a fast one is about to free
    up.

Run:  python -m src.dispatching
Out:  results/schedule_{erp_executed,edd,spt}.csv, results/dispatching_metrics.csv
"""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from src import config
from src.infinite_plan import SCHEDULE_COLUMNS, backward_plan
from src.load_data import load_processed
from src.metrics import summary
from src.validate import assert_valid


# --------------------------------------------------------------------------
# ERP plan as executed
# --------------------------------------------------------------------------
def erp_plan_as_executed(tables: dict[str, pd.DataFrame], plan: pd.DataFrame | None = None) -> pd.DataFrame:
    plan = backward_plan(tables) if plan is None else plan
    planned_start = plan.groupby("order_id")["start_min"].min()
    release = {r.order_id: max(r.release_min, int(planned_start[r.order_id]))
               for r in tables["orders"].itertuples()}

    machine_free: dict[str, int] = {}
    order_free: dict[int, int] = {}
    rows = []
    # Planned start order respects both machine sequences and precedence,
    # so a single pass is enough (no deadlock possible).
    for op in plan.sort_values(["start_min", "order_id", "op_seq"]).itertuples():
        start = max(machine_free.get(op.machine, 0),
                    order_free.get(op.order_id, release[op.order_id]))
        end = start + op.proc_min
        machine_free[op.machine] = end
        order_free[op.order_id] = end
        rows.append({"op_id": op.op_id, "order_id": op.order_id, "op_seq": op.op_seq,
                     "process": op.process, "machine": op.machine,
                     "start_min": start, "end_min": end, "proc_min": op.proc_min})
    return _as_schedule(rows)


# --------------------------------------------------------------------------
# Dispatching rules
# --------------------------------------------------------------------------
# A rule maps (candidate operation, machine m*) to a sort key; smallest first.
Rule = Callable[[dict, str], tuple]


def edd_rule(op: dict, machine: str) -> tuple:
    return (op["due_min"], op["order_id"])


def spt_rule(op: dict, machine: str) -> tuple:
    return (op["proc"][machine], op["order_id"])


RULES: dict[str, Rule] = {"edd": edd_rule, "spt": spt_rule}


def dispatch(tables: dict[str, pd.DataFrame], rule: Rule) -> pd.DataFrame:
    """Giffler-Thompson list scheduling with machine choice (see module docstring)."""
    ops = tables["operations"].sort_values(["order_id", "op_seq"])
    elig = tables["eligibility"]
    proc = {op_id: dict(zip(g["machine"], g["proc_min"])) for op_id, g in elig.groupby("op_id")}
    orders = tables["orders"].set_index("order_id")

    routes: dict[int, list[dict]] = {}
    for op in ops.itertuples():
        routes.setdefault(op.order_id, []).append({
            "op_id": op.op_id, "order_id": op.order_id, "op_seq": op.op_seq,
            "process": op.process, "proc": proc[op.op_id],
            "due_min": int(orders.at[op.order_id, "due_min"]),
        })
    next_idx = {o: 0 for o in routes}
    ready = {o: int(orders.at[o, "release_min"]) for o in routes}
    machine_free: dict[str, int] = {}
    rows = []

    while True:
        cands = [routes[o][i] for o, i in next_idx.items() if i < len(routes[o])]
        if not cands:
            break

        def est(op: dict, m: str) -> int:
            return max(ready[op["order_id"]], machine_free.get(m, 0))

        # Step 2: earliest possible completion over all candidates and machines.
        c_star, m_star = min(
            ((est(op, m) + p, m) for op in cands for m, p in op["proc"].items()),
            key=lambda x: (x[0], int(x[1][1:])),
        )
        # Step 3: conflict set on m*.
        conflict = [op for op in cands if m_star in op["proc"] and est(op, m_star) < c_star]
        # Step 4: pick by the rule.
        chosen = min(conflict, key=lambda op: rule(op, m_star))
        # Step 5: earliest-completion machine for the chosen operation.
        machine = min(chosen["proc"], key=lambda m: (est(chosen, m) + chosen["proc"][m], int(m[1:])))
        start = est(chosen, machine)
        end = start + chosen["proc"][machine]
        machine_free[machine] = end
        ready[chosen["order_id"]] = end
        next_idx[chosen["order_id"]] += 1
        rows.append({"op_id": chosen["op_id"], "order_id": chosen["order_id"],
                     "op_seq": chosen["op_seq"], "process": chosen["process"], "machine": machine,
                     "start_min": start, "end_min": end, "proc_min": chosen["proc"][machine]})
    return _as_schedule(rows)


def _as_schedule(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows)[SCHEDULE_COLUMNS].sort_values(["order_id", "op_seq"]).reset_index(drop=True)


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------
def run(tables: dict[str, pd.DataFrame] | None = None) -> dict[str, pd.DataFrame]:
    tables = tables or load_processed()
    schedules = {"erp_executed": erp_plan_as_executed(tables)}
    for name, rule in RULES.items():
        schedules[name] = dispatch(tables, rule)
    for name, s in schedules.items():
        assert_valid(s, tables, name)
    return schedules


def main() -> None:
    tables = load_processed()
    schedules = run(tables)
    out = config.RESULTS_DIR
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, s in schedules.items():
        s.to_csv(out / f"schedule_{name}.csv", index=False)
        rows.append(summary(s, tables, name))
    table = pd.DataFrame(rows).drop(columns=["solve_time_s"])
    table.to_csv(out / "dispatching_metrics.csv", index=False, float_format="%.2f")
    print("All schedules passed the feasibility check.\n")
    print(table.to_string(index=False, float_format=lambda x: f"{x:.1f}"))


if __name__ == "__main__":
    main()
