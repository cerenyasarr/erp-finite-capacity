"""CP-SAT flexible job shop model."""

import pandas as pd
import pytest

from src.cpsat_scheduler import best_dispatching, solve
from src.load_data import clean
from src.metrics import order_results, summary
from src.validate import assert_valid

DAY = 1440


def _toy(proc, due, machines=None):
    """Single-operation orders; proc[i] is a dict machine -> minutes."""
    n = len(proc)
    ids = [f"{i + 1}-1" for i in range(n)]
    elig = [{"op_id": ids[i], "machine": m, "proc_min": p}
            for i in range(n) for m, p in proc[i].items()]
    return {
        "operations": pd.DataFrame({"op_id": ids, "order_id": range(1, n + 1),
                                    "op_seq": [1] * n, "process": ["P1"] * n}),
        "eligibility": pd.DataFrame(elig),
        "orders": pd.DataFrame({"order_id": range(1, n + 1), "release_min": [0] * n,
                                "due_min": due, "priority": [1] * n}),
        "machines": pd.DataFrame({"code": machines or ["M1", "M2"]}),
    }


def test_toy_single_machine_is_optimal():
    """The EDD/SPT example from the docs: the optimum has zero tardiness."""
    t = _toy([{"M1": 6 * DAY}, {"M1": DAY}, {"M1": 2 * DAY}], [8 * DAY, 12 * DAY, 5 * DAY])
    s, info = solve(t, time_limit_s=10, workers=1)
    assert info["status"] == "OPTIMAL"
    assert order_results(s, t["orders"])["tardiness_min"].sum() == 0
    assert_valid(s, t)


def test_toy_uses_second_machine():
    """Two jobs that only meet their due dates if they run in parallel."""
    t = _toy([{"M1": 100, "M2": 150}, {"M1": 100, "M2": 150}], [150, 150])
    s, info = solve(t, time_limit_s=10, workers=1)
    assert info["status"] == "OPTIMAL"
    assert sorted(s["machine"]) == ["M1", "M2"]
    assert order_results(s, t["orders"])["tardiness_min"].sum() == 0


def test_identical_machines_are_pooled_and_assigned():
    """Two identical machines: pooled in the model, both used in the schedule."""
    t = _toy([{"M1": 100, "M2": 100}, {"M1": 100, "M2": 100}, {"M1": 100, "M2": 100}], [100, 100, 200])
    s, info = solve(t, time_limit_s=10, workers=1)
    assert info["machine_pools"] == ["M1+M2"]
    assert info["status"] == "OPTIMAL"
    assert set(s["machine"]) == {"M1", "M2"}
    assert order_results(s, t["orders"])["tardiness_min"].sum() == 0
    assert_valid(s, t)


@pytest.fixture(scope="module")
def real():
    tables = clean()[0]
    name, hint = best_dispatching(tables)
    s, info = solve(tables, hint, time_limit_s=5)
    return tables, hint, s, info


def test_real_schedule_is_feasible(real):
    tables, _, s, _ = real
    assert_valid(s, tables, "cpsat")


def test_real_not_worse_than_warm_start(real):
    tables, hint, s, info = real
    assert summary(s, tables, "cpsat")["total_tardiness_d"] <= summary(hint, tables, "hint")["total_tardiness_d"]
    assert info["lower_bound_min"] <= info["objective_total_tardiness_min"]
    assert info["lower_bound_min"] >= info["relaxation_bound_min"] > info["solver_bound_min"]
    assert info["machine_pools"] == ["M10+M11", "M7+M8"]


def test_objective_matches_metrics(real):
    tables, _, s, info = real
    assert order_results(s, tables["orders"])["tardiness_min"].sum() == info["objective_total_tardiness_min"]
