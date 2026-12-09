"""Tests for the data adapter (src/load_data.py)."""

import math
import shutil

import pandas as pd
import pytest

from src import config
from src.load_data import DataValidationError, clean, load_processed, write_processed


@pytest.fixture(scope="module")
def cleaned():
    tables, log = clean()
    return tables, log


def test_row_counts(cleaned):
    t, _ = cleaned
    assert len(t["machines"]) == 15
    assert len(t["processes"]) == 6
    assert len(t["routings"]) == 7
    assert len(t["widths"]) == 7
    assert len(t["products"]) == 26
    assert len(t["orders"]) == 59


def test_columns_are_english_snake_case(cleaned):
    t, _ = cleaned
    for df in t.values():
        for col in df.columns:
            assert col == col.lower() and " " not in col, col


def test_display_names_fixed_codes_kept(cleaned):
    m = cleaned[0]["machines"]
    assert not m["machine_name"].str.contains("Sliting|Drylaminasi").any()
    assert m["code"].tolist() == [f"M{i}" for i in range(1, 16)]


def test_operations_follow_routing(cleaned):
    t, _ = cleaned
    ops, p, r = t["operations"], t["products"], t["routings"]
    route = dict(zip(r["routing_id"], r["routing"]))
    prod_route = dict(zip(p["product_type"], p["routing_id"]))
    for oid, grp in ops.groupby("order_id"):
        grp = grp.sort_values("op_seq")
        expected = route[prod_route[grp["product_type"].iloc[0]]].split("-")
        assert grp["process"].tolist() == expected
        assert grp["op_seq"].tolist() == list(range(1, len(expected) + 1))


def test_eligibility_respects_groups_and_colours(cleaned):
    t, _ = cleaned
    e = t["eligibility"].merge(t["operations"][["op_id", "process", "product_type"]], on="op_id")
    e = e.merge(t["products"][["product_type", "n_colors"]], on="product_type")
    e = e.merge(t["machines"][["code", "max_colors"]], left_on="machine", right_on="code")
    for _, row in e.iterrows():
        assert row["machine"] in config.PROCESS_MACHINES[row["process"]]
        if row["process"] == "P1":
            assert row["n_colors"] <= row["max_colors"]
    assert set(e["op_id"]) == set(t["operations"]["op_id"])


def test_processing_time_formula(cleaned):
    t, _ = cleaned
    e = t["eligibility"].merge(t["operations"][["op_id", "running_meter"]], on="op_id")
    e = e.merge(t["machines"][["code", "effective_speed", "setup_min"]],
                left_on="machine", right_on="code", suffixes=("", "_m"))
    for _, row in e.iterrows():
        assert row["run_min"] == math.ceil(row["running_meter"] / row["effective_speed"])
        assert row["proc_min"] == row["run_min"] + row["setup_min_m"]


def test_known_findings(cleaned):
    t, _ = cleaned
    o, ops, p = t["orders"], t["operations"], t["products"]
    assert o.loc[o["infeasible_alone"], "order_id"].tolist() == [7]
    printing = ops[ops["process"] == "P1"].merge(p, on="product_type")
    assert int((printing["n_colors"] > 7).sum()) == 35
    assert int((~p["used_in_orders"]).sum()) == 15
    assert o["release_min"].min() == 0
    assert (o["due_min"] - o["release_min"] == o["window_min"]).all()


def test_roundtrip_csv(cleaned, tmp_path):
    tables, log = cleaned
    write_processed(tables, log, tmp_path)
    back = load_processed(tmp_path)
    for name, df in tables.items():
        assert len(back[name]) == len(df)
    assert (tmp_path / "cleaning_log.md").read_text().startswith("# Cleaning log")


def _tampered_raw(tmp_path):
    """Copy raw data and point the first order at a non-existent product type."""
    raw = tmp_path / "raw"
    shutil.copytree(config.RAW_DIR, raw)
    path = raw / config.RAW_FILES["orders"]
    df = pd.read_excel(path, header=None)
    df.iloc[2, 2] = 999
    df.to_excel(path, header=False, index=False)
    return raw


def test_duplicate_sheet_mismatch_fails_loudly(tmp_path):
    raw = _tampered_raw(tmp_path)  # 4-Width.xlsx still holds the original orders copy
    with pytest.raises(DataValidationError, match="differs from"):
        clean(raw)


def test_bad_reference_fails_loudly(tmp_path):
    raw = _tampered_raw(tmp_path)
    width_path = raw / config.RAW_FILES["widths"]
    width = pd.read_excel(width_path, sheet_name=config.WIDTH_SHEET, header=None)
    with pd.ExcelWriter(width_path) as w:  # keep only the width sheet
        width.to_excel(w, sheet_name=config.WIDTH_SHEET, header=False, index=False)
    with pytest.raises(DataValidationError, match="orders.product_type"):
        clean(raw)
