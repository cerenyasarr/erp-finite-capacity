# erp-finite-capacity

SE 319 – Special Topics in Software Engineering, Group 1.

An ERP/MRP plan assumes infinite capacity: it looks fine on paper but cannot be
executed on the real machines. This project turns such a plan into a feasible
finite-capacity schedule and measures the difference.

> Status: week 2, work in progress. Done: data adapter and cleaning, the
> infinite-capacity (MRP) plan and overload analysis, schedule validator,
> "ERP plan as executed", EDD and SPT dispatching, CP-SAT. Next: plots, run_all.

## Data

The course ERP system is not open to students yet, so we use a public proxy
dataset (*Data for Flexible Packaging Scheduling*, Mendeley Data, CC BY 4.0).
See [`data/README.md`](data/README.md) and
[`docs/data_cleaning.md`](docs/data_cleaning.md).

## How to run

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m src.load_data       # raw xlsx -> data/processed/*.csv + cleaning_log.md
python -m src.infinite_plan   # MRP plan + overload analysis -> results/
python -m src.dispatching     # ERP plan as executed, EDD, SPT -> results/
python -m src.cpsat_scheduler # CP-SAT (120 s; pass seconds as argument) -> results/
python -m pytest
```

## Layout

```
data/raw/            original dataset (unchanged)
data/processed/      cleaned tables (generated)
src/config.py        paths, assumptions, parameters
src/load_data.py     data adapter and cleaning
src/infinite_plan.py MRP backward plan + CRP overload analysis
src/dispatching.py   ERP plan as executed, EDD and SPT dispatching
src/cpsat_scheduler.py CP-SAT flexible job shop (min total tardiness)
src/validate.py      schedule feasibility checks
src/metrics.py       tardiness, flow time, makespan, utilisation
results/             schedules and analysis output (generated)
tests/               pytest
docs/                data cleaning, methods, references
```
