"""Tests for the infinite-capacity plan and overload analysis."""

import pandas as pd
import pytest

from src import config
from src.infinite_plan import daily_load, max_concurrency, run
from src.load_data import clean


@pytest.fixture(scope="module")
def res():
    tables, _ = clean()
    return tables, run(tables)


def test_every_operation_planned_once(res):
    tables, r = res
    assert sorted(r["plan"]["op_id"]) == sorted(tables["operations"]["op_id"])


def test_orders_end_on_deadline_and_precedence_holds(res):
    tables, r = res
    plan = r["plan"]
    due = dict(zip(tables["orders"]["order_id"], tables["orders"]["due_min"]))
    for oid, grp in plan.groupby("order_id"):
        grp = grp.sort_values("op_seq")
        assert grp["end_min"].iloc[-1] == due[oid]
        assert (grp["start_min"].iloc[1:].values == grp["end_min"].iloc[:-1].values).all()
        assert ((grp["end_min"] - grp["start_min"]) == grp["proc_min"]).all()


def test_default_machine_is_fastest_eligible(res):
    tables, r = res
    best = tables["eligibility"].groupby("op_id")["proc_min"].min()
    assert (r["plan"].set_index("op_id")["proc_min"] == best.reindex(r["plan"]["op_id"]).values).all()


def test_daily_load_conserves_minutes(res):
    _, r = res
    assert r["daily_load"]["load_min"].sum() == r["plan"]["proc_min"].sum()


def test_daily_load_splits_across_midnight():
    day = config.MINUTES_PER_DAY
    plan = pd.DataFrame({"machine": ["M1"], "start_min": [day - 100], "end_min": [day + 50]})
    load = daily_load(plan, ["M1"]).set_index("day")["load_min"]
    assert load[0] == 100 and load[1] == 50


def test_max_concurrency_touching_intervals_do_not_overlap():
    plan = pd.DataFrame({"machine": ["M1"] * 3, "start_min": [0, 10, 5], "end_min": [10, 20, 15]})
    assert max_concurrency(plan)["M1"] == 2


def test_known_findings(res):
    _, r = res
    o, s, g = r["orders"], r["summary"].set_index("machine"), r["groups"].set_index("processes")
    assert o.loc[o["starts_before_release"], "order_id"].tolist() == [7]
    assert s.loc["M3", "load_pct_of_horizon"] > 150
    assert round(g.loc["P1", "pooled_load_pct"]) == 57
    assert round(g.loc["P4", "pooled_load_pct"]) == 83
