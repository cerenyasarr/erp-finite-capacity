"""Project-wide paths, modelling assumptions and run parameters.

Everything here that is marked ASSUMPTION is not documented by the dataset;
each one is also listed in docs/data_cleaning.md and docs/methods.md.
"""

from pathlib import Path

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
RESULTS_DIR = ROOT / "results"

RAW_FILES = {
    "machines": "1-Machine.xlsx",
    "processes": "2-Process.xlsx",
    "routings": "3-Routing.xlsx",
    "widths": "4-Width.xlsx",
    "products": "5-Product Type.xlsx",
    "orders": "6-Data Order.xlsx",
}

# 4-Width.xlsx also carries copies of all other sheets; only this one is used.
WIDTH_SHEET = "4-Width"

# Row 0 of every sheet is a title ("List of Machine", ...); row 1 is the header.
HEADER_ROW = 1

# --------------------------------------------------------------------------
# Column renames (raw header -> English snake_case), per table
# --------------------------------------------------------------------------
COLUMN_RENAMES = {
    "machines": {
        "No": "id",
        "Machine Name": "machine_name",
        "Code": "code",
        "Color": "max_colors",
        "MinSpeed": "min_speed",
        "Ratio Speed": "speed_ratio",
        "SetupTime": "setup_min",
    },
    "processes": {"Code": "code", "Process": "process_name"},
    "routings": {"No": "routing_id", "Routing": "routing"},
    "widths": {"No": "id", "Tipe Press Roll": "width_idx", "Lebar Bahan": "width_mm"},
    "products": {
        "No": "product_type",
        "Lebar Bahan": "width_idx",
        "Jumlah Warna": "n_colors",
        "Routing": "routing_id",
    },
    "orders": {
        "No": "order_id",
        "Prioritas": "priority",
        "Tipe Produk": "product_type",
        "Running Meter": "running_meter",
        "InDate": "in_date",
        "Deadline": "deadline",
        "Day": "window_days",
        "Due Dates": "window_min",
    },
}

# Spelling fixes applied to display names only (codes are never changed).
DISPLAY_NAME_FIXES = {
    "Sliting": "Slitting",
    "Drylaminasi": "Dry lamination",
}

# --------------------------------------------------------------------------
# Modelling assumptions
# --------------------------------------------------------------------------
# Time unit is minutes; t = 0 is the earliest InDate. 24/7 operation.
MINUTES_PER_DAY = 1440

# ASSUMPTION: the dataset does not say which machines perform which process.
# The mapping below is inferred from the machine names.
PROCESS_MACHINES = {
    "P1": ["M1", "M2", "M3"],     # Printing
    "P2": ["M4", "M5", "M6"],     # 1st dry lamination
    "P2b": ["M4", "M5", "M6"],    # 2nd dry lamination (same machines)
    "P3": ["M7", "M8"],           # Extrusion
    "P4": ["M9", "M10", "M11", "M12", "M13"],  # Slitting
    "P5": ["M14", "M15"],         # Bag making
}

# ASSUMPTION: only printing is limited by colours (product n_colors <= machine max_colors).
COLOR_LIMITED_PROCESSES = {"P1"}

# ASSUMPTION: the "Routing" column in a routing string is separated by "-".
ROUTING_SEPARATOR = "-"

# --------------------------------------------------------------------------
# Run parameters (used by later pipeline steps)
# --------------------------------------------------------------------------
SEED = 42
CPSAT_TIME_LIMIT_S = 120   # per run
CPSAT_RUNS = 5             # independent runs (seeds SEED, SEED+1, ...); best kept
