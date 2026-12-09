"""Validator, metrics and dispatching schedules."""

import pandas as pd
import pytest

from src.dispatching import RULES, dispatch, erp_plan_as_executed
from src.infinite_plan import backward_plan
from src.load_data import clean
from src.metrics import order_results, summary
from src.validate import InfeasibleScheduleError, assert_valid, check_schedule, violation_counts


@pytest.fixture(scope="module")
def tables():
    return clean()[0]


@pytest.fixture(scope="module")
def schedules(tables):
    s = {"erp_executed": erp_plan_as_executed(tables)}
    s.update({name: dispatch(tables, rule) for name, rule in RULES.items()})
    return s


# ---- validator -----------------------------------------------------------
def test_infinite_plan_is_infeasible(tables):
    v = violation_counts(backward_plan(tables), tables)
    assert v["overlap"] > 0
    assert v["release"] == 1  # order 7
    assert v["coverage"] == v["eligibility"] == v["duration"] == v["precedence"] == 0


@pytest.mark.parametrize("name", ["erp_executed", "edd", "spt"])
def test_every_schedule_is_feasible(schedules, tables, name):
    assert_valid(schedules[name], tables, name)


def _first_op_of_order_1(schedule):
    return schedule[(schedule["order_id"] == 1) & (schedule["op_seq"] == 1)].index[0]


def test_validator_detects_overlap(schedules, tables):
    s = schedules["edd"].copy()
    a, b = s[s["machine"] == "M3"].index[:2]
    s.loc[b, "end_min"] = s.loc[a, "start_min"] + (s.loc[b, "end_min"] - s.loc[b, "start_min"])
    s.loc[b, "start_min"] = s.loc[a, "start_min"]
    assert check_schedule(s, tables)["overlap"]


def test_validator_detects_ineligible_machine(schedules, tables):
    s = schedules["edd"].copy()
    s.loc[_first_op_of_order_1(s), "machine"] = "M14"  # bag maker cannot print
    with pytest.raises(InfeasibleScheduleError, match="eligibility"):
        assert_valid(s, tables)


def test_validator_detects_precedence_and_release(schedules, tables):
    s = schedules["edd"].copy()
    i = _first_op_of_order_1(s)
    s.loc[i, ["start_min", "end_min"]] = s.loc[i, ["start_min", "end_min"]] - 10**6
    v = check_schedule(s, tables)
    assert v["release"]
    s2 = schedules["edd"].copy()
    j = s2[(s2["order_id"] == 1) & (s2["op_seq"] == 2)].index[0]
    shift = 10**6
    s2.loc[j, ["start_min", "end_min"]] = s2.loc[j, ["start_min", "end_min"]] - shift
    assert check_schedule(s2, tables)["precedence"]


def test_validator_detects_missing_operation(schedules, tables):
    s = schedules["edd"].iloc[1:]
    assert check_schedule(s, tables)["coverage"]


# ---- erp plan as executed -----------------------------------------------
def test_erp_executed_keeps_plan_machines_and_sequence(schedules, tables):
    plan = backward_plan(tables).set_index("op_id")
    ex = schedules["erp_executed"].set_index("op_id")
    assert (ex["machine"] == plan.loc[ex.index, "machine"]).all()
    for _, grp in ex.join(plan["start_min"].rename("planned"), how="left").groupby("machine"):
        assert grp.sort_values("start_min")["planned"].is_monotonic_increasing


def test_erp_executed_never_starts_before_mrp_release(schedules, tables):
    plan = backward_plan(tables)
    planned = plan.groupby("order_id")["start_min"].min()
    actual = schedules["erp_executed"].groupby("order_id")["start_min"].min()
    assert (actual >= planned).all()


# ---- dispatching ---------------------------------------------------------
def test_small_edd_spt_example():
    """Three single-operation orders on one machine (example from the docs)."""
    day = 1440
    t = {
        "operations": pd.DataFrame({"op_id": ["1-1", "2-1", "3-1"], "order_id": [1, 2, 3],
                                    "op_seq": [1, 1, 1], "process": ["P1"] * 3}),
        "eligibility": pd.DataFrame({"op_id": ["1-1", "2-1", "3-1"], "machine": ["M1"] * 3,
                                     "proc_min": [6 * day, 1 * day, 2 * day]}),
        "orders": pd.DataFrame({"order_id": [1, 2, 3], "release_min": [0, 0, 0],
                                "due_min": [8 * day, 12 * day, 5 * day], "priority": [1, 1, 1]}),
    }
    edd = dispatch(t, RULES["edd"]).sort_values("start_min")["order_id"].tolist()
    spt = dispatch(t, RULES["spt"]).sort_values("start_min")["order_id"].tolist()
    assert edd == [3, 1, 2]
    assert spt == [2, 3, 1]
    assert order_results(dispatch(t, RULES["edd"]), t["orders"])["tardiness_min"].sum() == 0
    assert order_results(dispatch(t, RULES["spt"]), t["orders"])["tardiness_min"].sum() == day


def test_dispatching_beats_erp_plan_as_executed(schedules, tables):
    erp = summary(schedules["erp_executed"], tables, "erp")["total_tardiness_d"]
    for name in RULES:
        assert summary(schedules[name], tables, name)["total_tardiness_d"] < erp


def test_dispatching_is_deterministic(tables, schedules):
    again = dispatch(tables, RULES["edd"])
    pd.testing.assert_frame_equal(again, schedules["edd"])
