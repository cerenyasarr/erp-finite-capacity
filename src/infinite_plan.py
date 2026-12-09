"""Infinite-capacity baseline (MRP logic) and overload analysis (CRP logic).

MRP plan: every order is scheduled backward from its deadline, operation by
operation, on a default machine (the fastest eligible one), as if each machine
could run any number of jobs at the same time. This is what an ERP/MRP system
produces when capacity is not checked.

Overload analysis: the plan's load is summed per machine per day and compared
with the 1440 minutes a machine has in a day. Load above 100 % shows where the
plan cannot be executed.

Run:  python -m src.infinite_plan
Out:  results/infinite_plan.csv, results/infinite_daily_load.csv,
      results/infinite_overload_summary.csv, results/infinite_plan_orders.csv,
      results/process_group_load.csv
"""

from __future__ import annotations

import pandas as pd

from src import config
from src.load_data import load_processed

# Columns shared by every schedule this project produces.
SCHEDULE_COLUMNS = ["op_id", "order_id", "op_seq", "process", "machine",
                    "start_min", "end_min", "proc_min"]


# --------------------------------------------------------------------------
# MRP-like backward plan
# --------------------------------------------------------------------------
def default_machines(eligibility: pd.DataFrame) -> pd.DataFrame:
    """Pick the fastest eligible machine per operation (ties -> lowest machine number)."""
    e = eligibility.copy()
    e["machine_no"] = e["machine"].str[1:].astype(int)
    e = e.sort_values(["op_id", "proc_min", "machine_no"])
    return e.drop_duplicates("op_id")[["op_id", "machine", "proc_min"]]


def backward_plan(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Schedule each order backward from its deadline, ignoring machine load."""
    ops = tables["operations"].merge(default_machines(tables["eligibility"]), on="op_id")
    due = dict(zip(tables["orders"]["order_id"], tables["orders"]["due_min"]))
    rows = []
    for order_id, grp in ops.groupby("order_id"):
        end = due[order_id]
        for _, op in grp.sort_values("op_seq", ascending=False).iterrows():
            start = end - op["proc_min"]
            rows.append({**op[["op_id", "order_id", "op_seq", "process", "machine", "proc_min"]].to_dict(),
                         "start_min": start, "end_min": end})
            end = start
    plan = pd.DataFrame(rows)[SCHEDULE_COLUMNS]
    return plan.sort_values(["order_id", "op_seq"]).reset_index(drop=True)


def order_view(plan: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    """Per-order summary: planned start vs release (InDate)."""
    first = plan.groupby("order_id")["start_min"].min().rename("planned_start_min")
    last = plan.groupby("order_id")["end_min"].max().rename("planned_end_min")
    o = orders[["order_id", "release_min", "due_min"]].join(first, on="order_id").join(last, on="order_id")
    o["starts_before_release"] = o["planned_start_min"] < o["release_min"]
    o["early_start_days"] = ((o["release_min"] - o["planned_start_min"]).clip(lower=0)
                             / config.MINUTES_PER_DAY)
    return o


# --------------------------------------------------------------------------
# CRP-like overload analysis
# --------------------------------------------------------------------------
def daily_load(plan: pd.DataFrame, machines: list[str]) -> pd.DataFrame:
    """Minutes of work per machine per calendar day (day 0 starts at t0).

    An operation that spans midnight is split across the days it covers.
    Days before t0 get negative numbers (work the plan puts in the past).
    """
    day = config.MINUTES_PER_DAY
    load: dict[tuple[str, int], int] = {}
    for _, op in plan.iterrows():
        s, e = int(op["start_min"]), int(op["end_min"])
        d = s // day
        while d * day < e:
            overlap = min(e, (d + 1) * day) - max(s, d * day)
            if overlap > 0:
                load[(op["machine"], d)] = load.get((op["machine"], d), 0) + overlap
            d += 1
    first_day = min(d for _, d in load) if load else 0
    last_day = max(d for _, d in load) if load else 0
    idx = pd.MultiIndex.from_product([machines, range(first_day, last_day + 1)], names=["machine", "day"])
    df = pd.Series(load, dtype="int64").reindex(idx, fill_value=0).rename("load_min").reset_index()
    df["capacity_min"] = day
    df["load_pct"] = 100 * df["load_min"] / day
    df["overload_min"] = (df["load_min"] - day).clip(lower=0)
    return df


def max_concurrency(plan: pd.DataFrame) -> pd.Series:
    """Largest number of operations the plan runs at once on each machine."""
    out = {}
    for m, grp in plan.groupby("machine"):
        events = [(s, 1) for s in grp["start_min"]] + [(e, -1) for e in grp["end_min"]]
        cur = best = 0
        for _, delta in sorted(events, key=lambda x: (x[0], x[1])):  # ends before starts
            cur += delta
            best = max(best, cur)
        out[m] = best
    return pd.Series(out, name="max_parallel_ops")


def overload_summary(load: pd.DataFrame, plan: pd.DataFrame, machines: pd.DataFrame) -> pd.DataFrame:
    """One row per machine: total load, overloaded days, peak, overload hours."""
    g = load.groupby("machine")
    s = pd.DataFrame({
        "total_load_h": g["load_min"].sum() / 60,
        "days_with_load": g["load_min"].apply(lambda x: int((x > 0).sum())),
        "overloaded_days": g["overload_min"].apply(lambda x: int((x > 0).sum())),
        "peak_load_pct": g["load_pct"].max(),
        "overload_h": g["overload_min"].sum() / 60,
    })
    s = s.join(max_concurrency(plan)).fillna({"max_parallel_ops": 0})
    s["max_parallel_ops"] = s["max_parallel_ops"].astype(int)
    s["n_ops"] = plan.groupby("machine").size().reindex(s.index, fill_value=0)
    order = machines["code"].tolist()
    return s.reindex(order).reset_index(names="machine")


def horizon_utilisation(plan: pd.DataFrame, machines: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    """Load of each machine in the plan vs the time between t0 and the last deadline."""
    horizon = int(orders["due_min"].max())
    load = plan.groupby("machine")["proc_min"].sum().reindex(machines["code"], fill_value=0)
    return pd.DataFrame({"machine": load.index, "load_days": load.values / config.MINUTES_PER_DAY,
                         "horizon_days": horizon / config.MINUTES_PER_DAY,
                         "load_pct_of_horizon": 100 * load.values / horizon})


def process_group_load(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Load per machine group if work could be shared freely by all its machines.

    pooled_load_pct = total running meters / (sum of the group's speeds x horizon),
    without setups. It is a lower bound: a group above 100 % cannot be fixed
    by any schedule; a group below 100 % may still be overloaded on single
    machines (e.g. colour limits force 8-9 colour jobs onto M3).
    """
    ops, m, orders = tables["operations"], tables["machines"].set_index("code"), tables["orders"]
    horizon = int(orders["due_min"].max())
    groups: dict[tuple[str, ...], list[str]] = {}
    for proc, machines in config.PROCESS_MACHINES.items():
        groups.setdefault(tuple(machines), []).append(proc)
    rows = []
    for machines, procs in groups.items():
        meters = int(ops.loc[ops["process"].isin(procs), "running_meter"].sum())
        speed = float(m.loc[list(machines), "effective_speed"].sum())
        rows.append({"processes": "+".join(procs), "machines": " ".join(machines),
                     "running_meter": meters, "group_speed": speed,
                     "pooled_load_pct": 100 * meters / speed / horizon})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------
def run(tables: dict[str, pd.DataFrame] | None = None) -> dict[str, pd.DataFrame]:
    tables = tables or load_processed()
    plan = backward_plan(tables)
    load = daily_load(plan, tables["machines"]["code"].tolist())
    summary = overload_summary(load, plan, tables["machines"])
    summary = summary.merge(horizon_utilisation(plan, tables["machines"], tables["orders"])
                            [["machine", "load_pct_of_horizon"]], on="machine")
    orders = order_view(plan, tables["orders"])
    return {"plan": plan, "daily_load": load, "summary": summary, "orders": orders,
            "groups": process_group_load(tables)}


def main() -> None:
    res = run()
    out = config.RESULTS_DIR
    out.mkdir(parents=True, exist_ok=True)
    res["plan"].to_csv(out / "infinite_plan.csv", index=False)
    res["daily_load"].to_csv(out / "infinite_daily_load.csv", index=False)
    res["summary"].to_csv(out / "infinite_overload_summary.csv", index=False, float_format="%.1f")
    res["orders"].to_csv(out / "infinite_plan_orders.csv", index=False, float_format="%.2f")
    res["groups"].to_csv(out / "process_group_load.csv", index=False, float_format="%.1f")

    s, o, ld = res["summary"], res["orders"], res["daily_load"]
    print("Infinite-capacity plan (MRP backward scheduling, fastest eligible machine)")
    print(f"  operations: {len(res['plan'])}, every order finishes exactly on its deadline (0 tardiness on paper)")
    print(f"  orders that would have to start before their InDate: {int(o['starts_before_release'].sum())} "
          f"{o.loc[o['starts_before_release'], 'order_id'].tolist()}")
    print(f"  overloaded machine-days: {int((ld['overload_min'] > 0).sum())} of "
          f"{int((ld['load_min'] > 0).sum())} machine-days with load")
    print(f"  total overload: {ld['overload_min'].sum() / 60:.0f} h")
    print(s.to_string(index=False, float_format=lambda x: f"{x:.1f}"))
    print("\nPooled load per machine group (work shared by all machines, no setups):")
    print(res["groups"].to_string(index=False, float_format=lambda x: f"{x:.1f}"))


if __name__ == "__main__":
    main()
