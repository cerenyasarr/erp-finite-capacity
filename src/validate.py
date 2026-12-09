"""Schedule feasibility checks.

A schedule is a DataFrame with the columns in SCHEDULE_COLUMNS
(op_id, order_id, op_seq, process, machine, start_min, end_min, proc_min).
It is feasible on real (finite) capacity when:

1. every operation is scheduled exactly once,
2. its machine is eligible and its duration equals the eligible proc_min,
3. operations of an order follow the routing (precedence),
4. no order starts before its release (InDate),
5. a machine runs at most one operation at a time (no overlap).
"""

from __future__ import annotations

import pandas as pd


class InfeasibleScheduleError(AssertionError):
    """Raised by assert_valid when a schedule breaks a constraint."""


def check_schedule(schedule: pd.DataFrame, tables: dict[str, pd.DataFrame]) -> dict[str, list[str]]:
    """Return violations per constraint; an empty list means the constraint holds."""
    v: dict[str, list[str]] = {k: [] for k in
                               ["coverage", "eligibility", "duration", "precedence", "release", "overlap"]}
    ops, elig, orders = tables["operations"], tables["eligibility"], tables["orders"]

    # 1. coverage
    counts = schedule["op_id"].value_counts()
    v["coverage"] += [f"{o} scheduled {n} times" for o, n in counts[counts > 1].items()]
    v["coverage"] += [f"{o} not scheduled" for o in sorted(set(ops["op_id"]) - set(schedule["op_id"]))]
    v["coverage"] += [f"{o} is not an operation" for o in sorted(set(schedule["op_id"]) - set(ops["op_id"]))]

    # 2. eligibility and duration
    s = schedule.merge(elig[["op_id", "machine", "proc_min"]], on=["op_id", "machine"],
                       how="left", suffixes=("", "_elig"))
    v["eligibility"] += [f"{r.op_id} on {r.machine}" for r in s[s["proc_min_elig"].isna()].itertuples()]
    ok = s["proc_min_elig"].notna()
    bad = s[ok & ((s["end_min"] - s["start_min"]) != s["proc_min_elig"])]
    v["duration"] += [f"{r.op_id}: {r.end_min - r.start_min} min, expected {int(r.proc_min_elig)}"
                      for r in bad.itertuples()]

    # 3. precedence
    srt = schedule.sort_values(["order_id", "op_seq"])
    prev_end = srt.groupby("order_id")["end_min"].shift()
    bad = srt[prev_end.notna() & (srt["start_min"] < prev_end)]
    v["precedence"] += [f"{r.op_id} starts {int(p - r.start_min)} min before its predecessor ends"
                        for r, p in zip(bad.itertuples(), prev_end[bad.index])]

    # 4. release
    rel = dict(zip(orders["order_id"], orders["release_min"]))
    first = schedule.loc[schedule.groupby("order_id")["start_min"].idxmin()]
    v["release"] += [f"order {r.order_id} starts {rel[r.order_id] - r.start_min} min before release"
                     for r in first.itertuples() if r.start_min < rel[r.order_id]]

    # 5. overlap
    for m, grp in schedule.sort_values(["machine", "start_min", "end_min"]).groupby("machine"):
        ends = grp["end_min"].cummax().shift()
        clash = grp[ends.notna() & (grp["start_min"] < ends)]
        v["overlap"] += [f"{m}: {r.op_id} starts at {r.start_min} before previous work ends ({int(e)})"
                         for r, e in zip(clash.itertuples(), ends[clash.index])]
    return v


def is_valid(schedule: pd.DataFrame, tables: dict[str, pd.DataFrame]) -> bool:
    return not any(check_schedule(schedule, tables).values())


def assert_valid(schedule: pd.DataFrame, tables: dict[str, pd.DataFrame], name: str = "schedule") -> None:
    violations = {k: x for k, x in check_schedule(schedule, tables).items() if x}
    if violations:
        lines = [f"{k}: {len(x)} (e.g. {x[0]})" for k, x in violations.items()]
        raise InfeasibleScheduleError(f"{name} is infeasible -> " + "; ".join(lines))


def violation_counts(schedule: pd.DataFrame, tables: dict[str, pd.DataFrame]) -> dict[str, int]:
    return {k: len(x) for k, x in check_schedule(schedule, tables).items()}
