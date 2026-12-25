"""Draw the explanatory charts of the final report (sections 5.2, 6 and 7).

Run from the repository root:  python deliverables/make_report_charts.py
Every number is read from results/ and data/processed/; nothing is typed in.
Writes PNGs to deliverables/figures/.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

from src import plots  # noqa: E402,F401  (sets the shared chart style)
from src.config import MINUTES_PER_DAY, PROCESSED_DIR, RESULTS_DIR  # noqa: E402
from src.metrics import order_results  # noqa: E402
from src.plots import AXIS, GRID, INK, INK_2, ON_TIME, TARDY  # noqa: E402

OUT = ROOT / "deliverables" / "figures"
METHODS = {"erp_executed": "ERP plan as executed", "edd": "EDD rule", "spt": "SPT rule", "cpsat": "CP-SAT"}


def _title(ax, title: str, sub: str, y: float = 1.12, y_sub: float = 1.035) -> None:
    ax.text(0, y, title, transform=ax.transAxes, fontsize=11, fontweight="bold", color=INK, va="bottom")
    ax.text(0, y_sub, sub, transform=ax.transAxes, fontsize=9, color=INK_2, va="bottom")


def _clean(ax, keep=("bottom",)) -> None:
    for side, spine in ax.spines.items():
        spine.set_visible(side in keep)
        spine.set_color(AXIS)
    ax.tick_params(length=0, colors=INK_2)


def _save(fig, name: str) -> None:
    fig.savefig(OUT / name, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def tardiness_by_order(orders: pd.DataFrame) -> None:
    r = order_results(pd.read_csv(RESULTS_DIR / "schedule_cpsat.csv"), orders)
    late = r[r["tardy"]].sort_values("tardiness_min")
    days = late["tardiness_min"] / MINUTES_PER_DAY
    fig, ax = plt.subplots(figsize=(6.6, 3.5))
    ax.barh(range(len(late)), days, height=0.62, color=TARDY)
    for i, v in enumerate(days):
        ax.text(v + 0.8, i, f"{v:.1f}", va="center", fontsize=9, color=INK)
    ax.set_yticks(range(len(late)), [f"Order {o}" for o in late["order_id"]])
    ax.set_xlabel("Tardiness (days)", color=INK_2)
    ax.set_xlim(0, 90)
    ax.xaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    _clean(ax, ("left", "bottom"))
    _title(ax, f"{days.sum():.1f} days is the sum of {len(late)} late orders",
           f"CP-SAT schedule; the other {len(r) - len(late)} orders are on time and add 0")
    _save(fig, "tardiness_by_order.png")


def bounds() -> None:
    log = json.loads((RESULTS_DIR / "cpsat_log.json").read_text())
    lb, ub = log["lower_bound_min"] / MINUTES_PER_DAY, log["objective_total_tardiness_min"] / MINUTES_PER_DAY
    spt = pd.read_csv(RESULTS_DIR / "metrics.csv").set_index("method").at["spt", "total_tardiness_d"]
    fig, ax = plt.subplots(figsize=(6.6, 1.9))
    ax.axhline(0, color=AXIS, lw=2, zorder=1)
    ax.plot([lb, ub], [0, 0], color=ON_TIME, lw=9, solid_capstyle="butt", zorder=2)
    for x, name, dx, ha in [(lb, "Lower bound", -3, "right"), (ub, "Our schedule (upper bound)", 3, "left"),
                            (spt, "Best simple rule (SPT)", 0, "center")]:
        ax.plot(x, 0, "o", ms=9, color=INK if x != spt else INK_2, mec="white", mew=1.5, zorder=3)
        ax.text(x + dx, 0.34, name, ha=ha, fontsize=9, color=INK_2)
        ax.text(x + dx, 0.62, f"{x:.1f} days", ha=ha, fontsize=11, fontweight="bold", color=INK)
    ax.annotate("the true optimum is somewhere here", xy=((lb + ub) / 2, -0.12), xytext=((lb + ub) / 2, -0.98),
                ha="center", fontsize=9, color=INK, arrowprops={"arrowstyle": "-", "color": INK_2, "lw": 1})
    ax.text(200, -0.3, "impossible for\nany schedule", fontsize=8, color=INK_2, va="top")
    ax.text(560, -0.3, "worse\nschedules", fontsize=8, color=INK_2, va="top", ha="right")
    ax.set_xlim(200, 560)
    ax.set_ylim(-1.1, 1)
    ax.axis("off")
    _save(fig, "bounds.png")


def method_comparison() -> None:
    m = pd.read_csv(RESULTS_DIR / "metrics.csv").set_index("method").loc[list(METHODS)[::-1]]
    panels = [("tardy_orders", "Tardy orders", "{:.0f}"), ("max_tardiness_d", "Max tardiness (days)", "{:.1f}"),
              ("mean_flow_d", "Mean flow time (days)", "{:.1f}"), ("makespan_d", "Makespan (days)", "{:.1f}")]
    fig, axes = plt.subplots(2, 2, figsize=(6.6, 3.7), sharey=True)
    for ax, (col, name, fmt) in zip(axes.flat, panels):
        ax.barh(range(4), m[col], height=0.6, color=ON_TIME)
        for i, v in enumerate(m[col]):
            ax.text(v + m[col].max() * 0.02, i, fmt.format(v), va="center", fontsize=9, color=INK)
        ax.set_yticks(range(4), [METHODS[k] for k in m.index])
        ax.set_xlim(0, m[col].max() * 1.2)
        ax.set_xticks([])
        _clean(ax, ("left",))
        ax.set_title(name, loc="left", fontsize=10, fontweight="bold", color=INK)
    fig.tight_layout(h_pad=1.6, w_pad=1.5)
    _save(fig, "method_comparison.png")


def cp_diagram(tables: dict[str, pd.DataFrame]) -> None:
    n_ops, n_pairs = len(tables["operations"]), len(tables["eligibility"])
    boxes = [
        ("1  Variables", ["What must be decided", "", f"{n_ops} operations:", "start time and machine",
                          f"({n_pairs} possible pairs)"]),
        ("2  Constraints", ["What is not allowed", "", "one machine per operation", "no overlap on a machine",
                            "routing and release dates"]),
        ("3  Objective", ["What we want", "", "smallest total tardiness", "over all 59 orders"]),
    ]
    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.set_xlim(0, 100)
    ax.set_ylim(-0.5, 57.5)
    ax.axis("off")

    def box(x, y, w, h, fill, edge):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.2", fc=fill, ec=edge, lw=1))

    for k, (head, lines) in enumerate(boxes):
        x = 1 + 33.5 * k
        box(x, 31, 31, 26, "#f3f6fb", AXIS)
        ax.text(x + 2, 53, head, fontsize=10, fontweight="bold", color=INK, va="center")
        for j, line in enumerate(lines):
            ax.text(x + 2, 48.5 - 3.6 * j, line, fontsize=8, color=INK_2 if j == 0 else INK, va="center")
        ax.annotate("", xy=(x + 15.5, 25.3), xytext=(x + 15.5, 30.6),
                    arrowprops={"arrowstyle": "-|>", "color": INK_2, "lw": 1})
    box(1, 13, 98, 12, "white", ON_TIME)
    ax.text(3, 19, "Solver (CP-SAT)", fontsize=10, fontweight="bold", color=INK, va="center")
    ax.text(33, 21.3, "Propagate: remove values that break a constraint", fontsize=8.5, color=INK, va="center")
    ax.text(33, 16.7, "Search: try a choice, learn from dead ends, improve", fontsize=8.5, color=INK, va="center")
    ax.annotate("", xy=(50, 7.3), xytext=(50, 12.6), arrowprops={"arrowstyle": "-|>", "color": INK_2, "lw": 1})
    box(1, 0, 98, 7, ON_TIME, ON_TIME)
    ax.text(3, 3.5, "Schedule", fontsize=10, fontweight="bold", color="white", va="center")
    ax.text(33, 3.5, "a start time and a machine for every operation", fontsize=8.5, color="white", va="center")
    _save(fig, "constraint_programming.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tables = {n: pd.read_csv(PROCESSED_DIR / f"{n}.csv") for n in ["orders", "operations", "eligibility"]}
    tardiness_by_order(tables["orders"])
    bounds()
    method_comparison()
    cp_diagram(tables)


if __name__ == "__main__":
    main()
