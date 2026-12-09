"""Charts for the report (PNG, light background).

- load_heatmap_<name>.png   machine x day load in % of capacity. Diverging
                            colours: grey = exactly 100 %, blue = spare
                            capacity, red = overload.
- gantt_<name>.png          machine timeline; bars of tardy orders in orange,
                            on-time orders in blue; dashed line = last deadline.
- tardiness_by_method.png   total tardiness per method + CP-SAT lower bound.

Colours come from the validated reference palette of the dataviz guidelines
(categorical slots 1-2, blue <-> red diverging pair with grey midpoint).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from src import config  # noqa: E402
from src.infinite_plan import daily_load  # noqa: E402
from src.metrics import order_results  # noqa: E402

DAY = config.MINUTES_PER_DAY

INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
ON_TIME = "#257de0"   # categorical slot 1 (blue)
TARDY = "#f47230"     # categorical slot 2 (orange)
BOUND = "#666666"

# Diverging: blue (spare) -> grey (100 %) -> red (overload).
# Stop positions put the grey exactly at the norm's centre (0.5 = 100 %).
LOAD_CMAP = LinearSegmentedColormap.from_list(
    "load", [(0.0, "#1757ac"), (0.25, "#6aabf1"), (0.5, "#d9d9d9"),
             (0.62, "#f08a8a"), (0.8, "#dc3c3d"), (1.0, "#8f1d1d")])
LOAD_MAX_PCT = 400  # colour saturates here; the true peak is written in the title

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.size": 9,
    "axes.edgecolor": AXIS,
    "axes.labelcolor": INK_2,
    "axes.titlecolor": INK,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "xtick.color": INK_2,
    "ytick.color": INK_2,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.facecolor": "white",
    "savefig.dpi": 160,
    "savefig.bbox": "tight",
})


def _subtitle(ax, text: str, y: float = 1.02) -> None:
    ax.text(0, y, text, transform=ax.transAxes, color=INK_2, fontsize=9, va="bottom")


def load_heatmap(schedule: pd.DataFrame, machines: list[str], title: str, path: Path,
                 day_range: tuple[int, int] | None = None, last_due_day: float | None = None) -> None:
    load = daily_load(schedule, machines)
    grid = load.pivot(index="machine", columns="day", values="load_pct").reindex(machines)
    if day_range is not None:
        grid = grid.reindex(columns=range(day_range[0], day_range[1] + 1), fill_value=0.0)
    peak = load["load_pct"].max()
    over = int((load["overload_min"] > 0).sum())

    fig, ax = plt.subplots(figsize=(11, 4.2))
    norm = TwoSlopeNorm(vmin=0, vcenter=100, vmax=LOAD_MAX_PCT)
    im = ax.imshow(grid.values.clip(0, LOAD_MAX_PCT), aspect="auto", cmap=LOAD_CMAP, norm=norm,
                   interpolation="nearest",
                   extent=(grid.columns.min() - 0.5, grid.columns.max() + 0.5, len(machines) - 0.5, -0.5))
    # Idle machine-days stay white so they do not read as "some load".
    idle = np.ma.masked_where(grid.values > 0, np.ones_like(grid.values))
    ax.imshow(idle, aspect="auto", cmap=LinearSegmentedColormap.from_list("w", ["white", "white"]),
              interpolation="nearest", extent=im.get_extent())
    ax.set_yticks(range(len(machines)), machines)
    ax.set_xlabel("Day (0 = 2022-09-11)")
    if last_due_day is not None:
        ax.axvline(last_due_day, color=INK, lw=1, ls="--")
        ax.text(last_due_day, 1.005, " last deadline", transform=ax.get_xaxis_transform(),
                color=INK_2, fontsize=8, va="bottom")
    ax.set_title(title, loc="left", pad=30)
    _subtitle(ax, f"Daily load in % of 24 h capacity. {over} overloaded machine-days, peak {peak:.0f} %. "
                  "Grey = fully used, red = overloaded, white = idle.", y=1.06)
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.025, pad=0.01, ticks=[0, 50, 100, 200, 300, 400])
    cb.ax.set_yticklabels(["0 %", "50 %", "100 %", "200 %", "300 %", "≥400 %"])
    cb.outline.set_visible(False)
    cb.ax.tick_params(colors=INK_2, length=0)
    fig.savefig(path)
    plt.close(fig)


def gantt(schedule: pd.DataFrame, tables: dict[str, pd.DataFrame], title: str, path: Path) -> None:
    machines = tables["machines"]["code"].tolist()
    res = order_results(schedule, tables["orders"]).set_index("order_id")
    tardy = res["tardy"]
    last_due = tables["orders"]["due_min"].max() / DAY

    fig, ax = plt.subplots(figsize=(11, 4.8))
    row = {m: i for i, m in enumerate(machines)}
    for op in schedule.itertuples():
        color = TARDY if tardy[op.order_id] else ON_TIME
        ax.barh(row[op.machine], (op.end_min - op.start_min) / DAY, left=op.start_min / DAY,
                height=0.62, color=color, edgecolor="white", linewidth=0.6)
    ax.axvline(last_due, color=INK_2, lw=1, ls="--")
    ax.text(last_due, -0.9, "  last deadline (day 64)", color=INK_2, fontsize=8, va="bottom")
    ax.set_yticks(range(len(machines)), machines)
    ax.set_ylim(len(machines) - 0.4, -1.2)
    ax.set_xlim(left=min(0, schedule["start_min"].min() / DAY))
    ax.set_xlabel("Day (0 = 2022-09-11)")
    ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.set_title(title, loc="left", pad=18)
    n_tardy = int(tardy.sum())
    _subtitle(ax, f"Each bar is one operation. {n_tardy} of {len(tardy)} orders tardy, "
                  f"total tardiness {res['tardiness_min'].sum() / DAY:.0f} days.")
    ax.legend(handles=[Patch(color=ON_TIME, label="order on time"),
                       Patch(color=TARDY, label="order tardy")],
              loc="lower right", bbox_to_anchor=(1.0, 1.0), ncol=2, frameon=False, fontsize=8)
    fig.savefig(path)
    plt.close(fig)


def tardiness_by_method(metrics: pd.DataFrame, lower_bound_d: float | None, path: Path) -> None:
    labels = {"erp_executed": "ERP plan as executed", "edd": "EDD rule",
              "spt": "SPT rule", "cpsat": "CP-SAT"}
    m = metrics.set_index("method").reindex([k for k in labels if k in set(metrics["method"])])
    fig, ax = plt.subplots(figsize=(8, 3.2))
    y = range(len(m))
    ax.barh(list(y), m["total_tardiness_d"], height=0.55, color=ON_TIME)
    for i, (v, n) in enumerate(zip(m["total_tardiness_d"], m["tardy_orders"])):
        ax.text(v, i, f"  {v:,.0f} days · {n} tardy orders", va="center", color=INK, fontsize=9)
    if lower_bound_d is not None:
        ax.axvline(lower_bound_d, color=BOUND, lw=1, ls="--")
        ax.text(lower_bound_d, -0.55, f" lower bound {lower_bound_d:.0f} days",
                color=INK_2, fontsize=8, va="bottom")
    ax.set_yticks(list(y), [labels[k] for k in m.index])
    ax.set_ylim(len(m) - 0.5, -0.85)
    ax.set_xlim(0, m["total_tardiness_d"].max() * 1.35)
    ax.set_xlabel("Total tardiness (days)")
    ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.set_title("Total tardiness by method", loc="left", pad=18)
    _subtitle(ax, "59 orders; lower is better. The infinite plan shows 0 on paper but cannot be executed.")
    fig.savefig(path)
    plt.close(fig)
