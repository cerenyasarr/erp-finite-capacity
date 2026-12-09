"""Schedule performance measures.

Main objective: unweighted total tardiness (priority direction is unknown,
see docs/data_cleaning.md). Times are reported in days.
"""

from __future__ import annotations

import pandas as pd

from src import config

DAY = config.MINUTES_PER_DAY


def order_results(schedule: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    """Completion time, lateness and tardiness per order (minutes)."""
    done = schedule.groupby("order_id")["end_min"].max().rename("completion_min")
    start = schedule.groupby("order_id")["start_min"].min().rename("start_min")
    o = orders[["order_id", "priority", "release_min", "due_min"]].join(start, on="order_id")
    o = o.join(done, on="order_id")
    o["lateness_min"] = o["completion_min"] - o["due_min"]
    o["tardiness_min"] = o["lateness_min"].clip(lower=0)
    o["tardy"] = o["tardiness_min"] > 0
    o["flow_min"] = o["completion_min"] - o["release_min"]
    return o


def machine_utilisation(schedule: pd.DataFrame, machines: list[str]) -> pd.Series:
    """Busy time / makespan (from t0) per machine, in %."""
    span = schedule["end_min"].max() - min(0, schedule["start_min"].min())
    busy = schedule.groupby("machine")["proc_min"].sum().reindex(machines, fill_value=0)
    return (100 * busy / span).rename("utilisation_pct")


def summary(schedule: pd.DataFrame, tables: dict[str, pd.DataFrame], name: str,
            solve_time_s: float | None = None) -> dict:
    """One row of the comparison table."""
    o = order_results(schedule, tables["orders"])
    util = machine_utilisation(schedule, tables["machines"]["code"].tolist())
    return {
        "method": name,
        "total_tardiness_d": o["tardiness_min"].sum() / DAY,
        "mean_tardiness_d": o["tardiness_min"].mean() / DAY,
        "max_tardiness_d": o["tardiness_min"].max() / DAY,
        "tardy_orders": int(o["tardy"].sum()),
        "tardy_pct": 100 * o["tardy"].mean(),
        "mean_flow_d": o["flow_min"].mean() / DAY,
        "makespan_d": schedule["end_min"].max() / DAY,
        "machines_used": int((util > 0).sum()),
        "mean_util_used_pct": util[util > 0].mean(),
        "solve_time_s": solve_time_s,
    }
