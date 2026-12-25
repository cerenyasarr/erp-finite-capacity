"""Full pipeline: raw data -> clean tables -> every method -> metrics and charts.

Run:
    python -m src.run_all                    # everything: 5 CP-SAT runs x 120 s (~10 min)
    python -m src.run_all --cpsat-runs 1     # one CP-SAT run (~2 min)
    python -m src.run_all --reuse-cpsat      # keep results/schedule_cpsat.csv

Out (results/):
    metrics.csv              one row per method, with feasibility
    summary.md               the comparison table as markdown
    schedule_*.csv           every schedule
    *.png                    charts (see src/plots.py)
"""

from __future__ import annotations

import argparse
import json

import pandas as pd

from src import config, infinite_plan, load_data, plots
from src.cpsat_scheduler import solve_best_of
from src.dispatching import run as run_dispatching
from src.metrics import summary
from src.validate import assert_valid, violation_counts

LABELS = {
    "infinite_plan": "Infinite-capacity plan (ERP/MRP output)",
    "erp_executed": "ERP plan as executed",
    "edd": "EDD dispatching",
    "spt": "SPT dispatching",
    "cpsat": "CP-SAT",
}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cpsat-time", type=float, default=config.CPSAT_TIME_LIMIT_S,
                    help="time limit per CP-SAT run in seconds")
    ap.add_argument("--cpsat-runs", type=int, default=config.CPSAT_RUNS,
                    help="independent CP-SAT runs (seeds 42, 43, ...); the best is kept")
    ap.add_argument("--reuse-cpsat", action="store_true",
                    help="use the saved results/schedule_cpsat.csv instead of solving again")
    args = ap.parse_args(argv)
    out = config.RESULTS_DIR
    out.mkdir(parents=True, exist_ok=True)

    print("1/5 Cleaning data")
    tables, log = load_data.clean()
    load_data.write_processed(tables, log)
    tables = load_data.load_processed()

    print("2/5 Infinite-capacity plan and overload analysis")
    inf = infinite_plan.run(tables)
    inf["plan"].to_csv(out / "infinite_plan.csv", index=False)
    inf["daily_load"].to_csv(out / "infinite_daily_load.csv", index=False)
    inf["summary"].to_csv(out / "infinite_overload_summary.csv", index=False, float_format="%.1f")
    inf["orders"].to_csv(out / "infinite_plan_orders.csv", index=False, float_format="%.2f")
    inf["groups"].to_csv(out / "process_group_load.csv", index=False, float_format="%.1f")
    schedules = {"infinite_plan": inf["plan"]}

    print("3/5 Dispatching: ERP plan as executed, EDD, SPT")
    schedules.update(run_dispatching(tables))

    print("4/5 CP-SAT")
    cpsat_path, log_path = out / "schedule_cpsat.csv", out / "cpsat_log.json"
    if args.reuse_cpsat and cpsat_path.exists():
        schedules["cpsat"] = pd.read_csv(cpsat_path)
        info = json.loads(log_path.read_text())
        print("    reusing saved schedule")
    else:
        schedules["cpsat"], info = solve_best_of(tables, time_limit_s=args.cpsat_time, runs=args.cpsat_runs)
        log_path.write_text(json.dumps(info, indent=2) + "\n")
    assert_valid(schedules["cpsat"], tables, "cpsat")

    print("5/5 Metrics and charts")
    rows = []
    for name, s in schedules.items():
        if name != "infinite_plan":
            s.to_csv(out / f"schedule_{name}.csv", index=False)
        v = violation_counts(s, tables)
        row = summary(s, tables, name, info["wall_time_s"] if name == "cpsat" else None)
        row["feasible"] = not any(v.values())
        row["overlaps"], row["release_violations"] = v["overlap"], v["release"]
        rows.append(row)
    metrics = pd.DataFrame(rows)
    metrics.to_csv(out / "metrics.csv", index=False, float_format="%.2f")

    machines = tables["machines"]["code"].tolist()
    day_range = (min(0, int(inf["daily_load"]["day"].min())), int(schedules["erp_executed"]["end_min"].max() // config.MINUTES_PER_DAY))
    last_due = tables["orders"]["due_min"].max() / config.MINUTES_PER_DAY
    plots.load_heatmap(inf["plan"], machines, "Infinite-capacity plan: load per machine and day",
                       out / "load_heatmap_infinite_plan.png", day_range, last_due)
    plots.load_heatmap(schedules["cpsat"], machines, "CP-SAT schedule: load per machine and day",
                       out / "load_heatmap_cpsat.png", day_range, last_due)
    for name in ["erp_executed", "cpsat"]:
        plots.gantt(schedules[name], tables, f"{LABELS[name]}: machine timeline", out / f"gantt_{name}.png")
    lb = info["lower_bound_min"] / config.MINUTES_PER_DAY
    plots.tardiness_by_method(metrics[metrics["method"] != "infinite_plan"], lb,
                              out / "tardiness_by_method.png")

    md = _summary_markdown(metrics, info)
    (out / "summary.md").write_text(md, encoding="utf-8")
    print("\n" + md)


def _summary_markdown(metrics: pd.DataFrame, info: dict) -> str:
    lines = [
        "# Results summary",
        "",
        "Generated by `python -m src.run_all`. Times in days; 59 orders.",
        "",
        "| Method | Feasible | Total tardiness | Tardy orders | Max tardiness | Mean flow time | Makespan | Machines used |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in metrics.itertuples():
        feas = "yes" if r.feasible else f"no ({r.overlaps} overlaps, {r.release_violations} release)"
        lines.append(f"| {LABELS[r.method]} | {feas} | {r.total_tardiness_d:.1f} | {r.tardy_orders} | "
                     f"{r.max_tardiness_d:.1f} | {r.mean_flow_d:.1f} | {r.makespan_d:.1f} | {r.machines_used} |")
    lb = info["lower_bound_min"] / config.MINUTES_PER_DAY
    runs = info.get("runs") or [{"seed": info["seed"],
                                 "total_tardiness_d": info["objective_total_tardiness_min"] / config.MINUTES_PER_DAY}]
    seeds = ", ".join(str(r["seed"]) for r in runs)
    values = ", ".join(f"{r['total_tardiness_d']:.1f}" for r in runs)
    lines += [
        "",
        f"CP-SAT: best of {len(runs)} run(s) of {info['time_limit_s']:.0f} s each "
        f"(seeds {seeds}; total tardiness {values} days), {info['workers']} workers, "
        f"warm start from {str(info.get('hint', '?')).upper()}.",
        "",
        f"Proven lower bound on total tardiness: {lb:.1f} days (single-machine relaxation on "
        f"{info.get('relaxation_machine')}, see src/lower_bound.py). No schedule can improve on "
        f"the best one by more than {info['gap_pct']:.1f} % (optimality gap).",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
