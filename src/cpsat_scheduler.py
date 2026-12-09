"""Flexible job shop model solved with OR-Tools CP-SAT.

Model
    For every operation i and every eligible machine m:
        presence x[i,m] (bool) and an optional interval of length p[i,m]
        that starts at the operation's start s[i].
    Constraints
        exactly one x[i,m] per operation             (machine choice)
        e[i] = s[i] + sum_m p[i,m] * x[i,m]          (duration of chosen machine)
        no overlap of the intervals on each machine  (finite capacity)
        identical machines (same eligible operations and times, e.g. M7/M8)
        form one pool: a cumulative constraint with capacity = pool size.
        This removes symmetric solutions without losing any schedule; the
        pool's operations are assigned to its machines afterwards by
        interval colouring (at most `size` overlap, so `size` machines suffice).
        s[next op] >= e[op]                          (routing precedence)
        s[first op] >= release (InDate)              (release dates)
    Objective
        minimise total tardiness  sum_o max(0, C_o - d_o)
    Search
        warm start (hint) from the best dispatching schedule, fixed random
        seed and time limit (src/config.py).
    Lower bound
        max(CP-SAT's own bound, the single-machine relaxation in
        src/lower_bound.py), so the optimality gap is known.

Run:  python -m src.cpsat_scheduler [time_limit_s] [runs]
Out:  results/schedule_cpsat.csv, results/cpsat_log.json
"""

from __future__ import annotations

import json
import sys
import time

import pandas as pd
from ortools.sat.python import cp_model

from src import config
from src.dispatching import run as run_dispatching
from src.infinite_plan import SCHEDULE_COLUMNS
from src.load_data import load_processed
from src.lower_bound import lower_bound as relaxation_bound
from src.metrics import order_results, summary
from src.validate import assert_valid


def identical_machine_pools(eligibility: pd.DataFrame) -> dict[str, list[str]]:
    """Groups of 2+ machines with exactly the same eligible operations and times."""
    sig = {m: tuple(sorted(zip(g["op_id"], g["proc_min"]))) for m, g in eligibility.groupby("machine")}
    groups: dict[tuple, list[str]] = {}
    for m, k in sig.items():
        groups.setdefault(k, []).append(m)
    pools = [sorted(ms, key=lambda m: (len(m), m)) for ms in groups.values() if len(ms) > 1]
    return {"+".join(ms): ms for ms in pools}


def _assign_pool_machines(schedule: pd.DataFrame, pools: dict[str, list[str]]) -> pd.DataFrame:
    """Interval colouring: give each pooled operation a concrete, free machine."""
    s = schedule.copy()
    for pool, machines in pools.items():
        free = {m: -1 for m in machines}
        for idx in s.index[s["machine"] == pool][s.loc[s["machine"] == pool, "start_min"].argsort()]:
            m = next(m for m in machines if free[m] <= s.at[idx, "start_min"])
            s.at[idx, "machine"] = m
            free[m] = s.at[idx, "end_min"]
    return s


def solve(tables: dict[str, pd.DataFrame], hint: pd.DataFrame | None = None,
          time_limit_s: float = config.CPSAT_TIME_LIMIT_S, seed: int = config.SEED,
          workers: int = 8, log: bool = False) -> tuple[pd.DataFrame, dict]:
    """Build and solve the model; return (schedule, solver info)."""
    ops = tables["operations"].sort_values(["order_id", "op_seq"])
    elig = tables["eligibility"]
    orders = tables["orders"].set_index("order_id")
    pools = identical_machine_pools(elig)
    resource = {m: pool for pool, ms in pools.items() for m in ms}
    alts: dict[str, list[tuple[str, int]]] = {}
    for op_id, g in elig.groupby("op_id"):
        seen: dict[str, int] = {}
        for m, p in zip(g["machine"], g["proc_min"]):
            seen.setdefault(resource.get(m, m), int(p))
        alts[op_id] = list(seen.items())

    # Safe horizon: every operation on its slowest machine, one after another.
    horizon = int(orders["release_min"].max()
                  + sum(max(p for _, p in a) for a in alts.values()))

    model = cp_model.CpModel()
    start, end, pres = {}, {}, {}
    per_machine: dict[str, list] = {}
    for op in ops.itertuples():
        i = op.op_id
        start[i] = model.new_int_var(0, horizon, f"s_{i}")
        end[i] = model.new_int_var(0, horizon, f"e_{i}")
        lits = []
        for m, p in alts[i]:
            x = model.new_bool_var(f"x_{i}_{m}")
            iv = model.new_optional_fixed_size_interval_var(start[i], int(p), x, f"iv_{i}_{m}")
            per_machine.setdefault(m, []).append(iv)
            pres[i, m] = x
            lits.append((x, int(p)))
        model.add_exactly_one(x for x, _ in lits)
        model.add(end[i] == start[i] + sum(p * x for x, p in lits))

    for m, ivs in per_machine.items():
        if m in pools:
            model.add_cumulative(ivs, [1] * len(ivs), len(pools[m]))
        else:
            model.add_no_overlap(ivs)

    tardiness = []
    for order_id, grp in ops.groupby("order_id"):
        ids = grp.sort_values("op_seq")["op_id"].tolist()
        model.add(start[ids[0]] >= int(orders.at[order_id, "release_min"]))
        for a, b in zip(ids, ids[1:]):
            model.add(start[b] >= end[a])
        t = model.new_int_var(0, horizon, f"T_{order_id}")
        # Exact equality (not just >=) so the reported objective always equals
        # the real tardiness, also for non-optimal solutions at the time limit.
        model.add_max_equality(t, [0, end[ids[-1]] - int(orders.at[order_id, "due_min"])])
        tardiness.append(t)
    model.minimize(sum(tardiness))

    if hint is not None:
        h = hint.set_index("op_id")
        for (i, m), x in pres.items():
            model.add_hint(x, int(resource.get(h.at[i, "machine"], h.at[i, "machine"]) == m))
        for i in start:
            model.add_hint(start[i], int(h.at[i, "start_min"]))
            model.add_hint(end[i], int(h.at[i, "end_min"]))
        hint_res = order_results(hint, tables["orders"]).set_index("order_id")["tardiness_min"]
        for order_id, t in zip(ops["order_id"].unique(), tardiness):
            model.add_hint(t, int(hint_res[order_id]))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(time_limit_s)
    solver.parameters.random_seed = seed
    solver.parameters.num_workers = workers
    solver.parameters.log_search_progress = log
    t0 = time.perf_counter()
    status = solver.solve(model)
    wall = time.perf_counter() - t0
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"CP-SAT found no schedule: {solver.status_name(status)}")

    rows = []
    for op in ops.itertuples():
        m, p = next((m, p) for m, p in alts[op.op_id] if solver.boolean_value(pres[op.op_id, m]))
        s = solver.value(start[op.op_id])
        rows.append({"op_id": op.op_id, "order_id": op.order_id, "op_seq": op.op_seq,
                     "process": op.process, "machine": m,
                     "start_min": s, "end_min": s + int(p), "proc_min": int(p)})
    schedule = _assign_pool_machines(pd.DataFrame(rows)[SCHEDULE_COLUMNS], pools)

    # Compute the objective from the returned solution itself. With a time
    # limit and several workers, solver.objective_value was observed to be
    # slightly higher than the returned solution's real value (OR-Tools 9.15).
    obj = float(sum(solver.value(t) for t in tardiness))
    relax = relaxation_bound(tables)
    relax_min = relax.bound_min if relax else 0
    bound = max(solver.best_objective_bound, relax_min)
    info = {
        "status": solver.status_name(status),
        "objective_total_tardiness_min": obj,
        "lower_bound_min": bound,
        "solver_bound_min": solver.best_objective_bound,
        "relaxation_bound_min": relax_min,
        "relaxation_machine": relax.machine if relax else None,
        "machine_pools": list(pools),
        "gap_pct": 100 * (obj - bound) / obj if obj else 0.0,
        "wall_time_s": round(wall, 2),
        "time_limit_s": time_limit_s,
        "seed": seed,
        "workers": workers,
        "n_operations": len(ops),
        "n_alternatives": int(len(elig)),
        "warm_start": hint is not None,
    }
    return schedule, info


def best_dispatching(tables: dict[str, pd.DataFrame]) -> tuple[str, pd.DataFrame]:
    """Dispatching schedule with the lowest total tardiness (used as the hint)."""
    scheds = {k: v for k, v in run_dispatching(tables).items() if k != "erp_executed"}
    name = min(scheds, key=lambda k: summary(scheds[k], tables, k)["total_tardiness_d"])
    return name, scheds[name]


def solve_best_of(tables: dict[str, pd.DataFrame], time_limit_s: float = config.CPSAT_TIME_LIMIT_S,
                  runs: int = config.CPSAT_RUNS, seed: int = config.SEED,
                  workers: int = 8) -> tuple[pd.DataFrame, dict]:
    """Independent runs with seeds seed, seed+1, ...; keep the best schedule.

    A single CP-SAT run with a time limit and parallel workers is not
    reproducible: in our tests 120 s runs ranged from 329 to 357 days. Several
    runs show this spread, and the report uses the best one. Every run starts
    from the best dispatching schedule, so the runs are independent.
    """
    hint_name, hint = best_dispatching(tables)
    results = []
    for k in range(runs):
        sched, info = solve(tables, hint, time_limit_s=time_limit_s, seed=seed + k, workers=workers)
        results.append((sched, info))
        print(f"    run {k + 1}/{runs} (seed {seed + k}): "
              f"{info['objective_total_tardiness_min'] / config.MINUTES_PER_DAY:.1f} days")
    sched, info = min(results, key=lambda r: r[1]["objective_total_tardiness_min"])
    info = dict(info, hint=hint_name, runs=[
        {"seed": i["seed"], "total_tardiness_d": round(i["objective_total_tardiness_min"] / config.MINUTES_PER_DAY, 2)}
        for _, i in results])
    return sched, info


def main() -> None:
    time_limit = float(sys.argv[1]) if len(sys.argv) > 1 else config.CPSAT_TIME_LIMIT_S
    tables = load_processed()
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else config.CPSAT_RUNS
    schedule, info = solve_best_of(tables, time_limit_s=time_limit, runs=runs)
    assert_valid(schedule, tables, "cpsat")

    out = config.RESULTS_DIR
    out.mkdir(parents=True, exist_ok=True)
    schedule.to_csv(out / "schedule_cpsat.csv", index=False)
    (out / "cpsat_log.json").write_text(json.dumps(info, indent=2) + "\n")
    s = summary(schedule, tables, "cpsat", info["wall_time_s"])
    print(f"Status {info['status']} after {info['wall_time_s']} s; schedule passed the feasibility check.")
    print(f"Total tardiness {s['total_tardiness_d']:.1f} days "
          f"(lower bound {info['lower_bound_min'] / config.MINUTES_PER_DAY:.1f} days, "
          f"gap {info['gap_pct']:.1f} %), tardy orders {s['tardy_orders']}, "
          f"max tardiness {s['max_tardiness_d']:.1f} days")


if __name__ == "__main__":
    main()
