"""Smoke tests: every chart renders to a non-empty PNG."""

import pandas as pd
import pytest

from src import plots
from src.dispatching import RULES, dispatch
from src.infinite_plan import backward_plan
from src.load_data import clean
from src.metrics import summary


@pytest.fixture(scope="module")
def data():
    t = clean()[0]
    return t, backward_plan(t), dispatch(t, RULES["edd"])


def _ok(path):
    assert path.exists() and path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and path.stat().st_size > 5000


def test_heatmap(data, tmp_path):
    t, plan, _ = data
    p = tmp_path / "h.png"
    plots.load_heatmap(plan, t["machines"]["code"].tolist(), "test", p, (0, 120), 64)
    _ok(p)


def test_gantt(data, tmp_path):
    t, _, edd = data
    p = tmp_path / "g.png"
    plots.gantt(edd, t, "test", p)
    _ok(p)


def test_tardiness_chart(data, tmp_path):
    t, _, edd = data
    p = tmp_path / "b.png"
    plots.tardiness_by_method(pd.DataFrame([summary(edd, t, "edd")]), 100.0, p)
    _ok(p)
