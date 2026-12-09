# erp-finite-capacity

SE 319 – Special Topics in Software Engineering, Group 1.

An ERP/MRP plan assumes infinite capacity: it looks fine on paper but cannot be
executed on the real machines. This project turns such a plan into a feasible
finite-capacity schedule and measures the difference.

> Status: week 2. The full pipeline is in place: data adapter and cleaning,
> the infinite-capacity (MRP) plan with overload analysis, a schedule
> validator, "ERP plan as executed", EDD and SPT dispatching, CP-SAT, metrics
> and charts, references and an ERP adapter guide. Still open: team page.

## Results

| Method | Feasible | Total tardiness (days) | Tardy orders |
|---|---|---|---|
| Infinite-capacity plan (ERP/MRP output) | **no**: 191 machine overlaps | 0 on paper | 0 on paper |
| ERP plan as executed | yes | 4,930 | 59 of 59 |
| EDD dispatching | yes | 673 | 29 |
| SPT dispatching | yes | 507 | 14 |
| CP-SAT (best of 5 runs × 120 s) | yes | 323 | 10 |
| Proven lower bound | | 294 | |

![Total tardiness by method](results/tardiness_by_method.png)

The ERP plan overloads 6 machines (up to 890 % of a day's capacity) while
9 machines stay idle:

![Load of the infinite-capacity plan](results/load_heatmap_infinite_plan.png)

CP-SAT uses every machine and never exceeds 100 %. Tardiness that remains
comes mainly from printer M3, the only machine that can print 8–9 colours.
A relaxation around M3 proves that no schedule can have less than 294 days of
total tardiness, so the CP-SAT schedule is at most 9 % above the optimum:

![CP-SAT machine timeline](results/gantt_cpsat.png)

Full table: [`results/summary.md`](results/summary.md). Methods and
reasoning: [`docs/methods.md`](docs/methods.md).

## Data

The course ERP system is not open to students yet, so we use a public proxy
dataset (*Data for Flexible Packaging Scheduling*, Mendeley Data, CC BY 4.0).
See [`data/README.md`](data/README.md) and
[`docs/data_cleaning.md`](docs/data_cleaning.md).

## How to run

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m src.run_all                 # everything (~10 min: 5 CP-SAT runs x 120 s)
python -m src.run_all --cpsat-runs 1  # quicker: one CP-SAT run (~2 min)
python -m src.run_all --reuse-cpsat   # keep the saved CP-SAT schedule
python -m pytest
```

Each step can also run on its own: `python -m src.load_data`,
`src.infinite_plan`, `src.dispatching`, `src.cpsat_scheduler`, `src.lower_bound`.

## Layout

```
data/raw/               original dataset (unchanged)
data/processed/         cleaned tables + cleaning log (generated)
src/config.py           paths, assumptions, parameters
src/load_data.py        data adapter and cleaning
src/infinite_plan.py    MRP backward plan + CRP overload analysis
src/dispatching.py      ERP plan as executed, EDD and SPT dispatching
src/cpsat_scheduler.py  CP-SAT flexible job shop (min total tardiness)
src/lower_bound.py      proven lower bound (single-machine relaxation on M3)
src/validate.py         schedule feasibility checks
src/metrics.py          tardiness, flow time, makespan, utilisation
src/plots.py            heatmaps, Gantt charts, comparison chart
src/run_all.py          full pipeline -> results/
results/                schedules, metrics, charts (generated)
tests/                  pytest (42 tests)
docs/                   data cleaning, methods, references, ERP adapter guide
```

## Documents

| Instructor's question | Where |
|---|---|
| Bibliography and references | [`docs/references.md`](docs/references.md) |
| Where the data came from and how it was cleaned | [`data/README.md`](data/README.md), [`docs/data_cleaning.md`](docs/data_cleaning.md), [`data/processed/cleaning_log.md`](data/processed/cleaning_log.md) |
| Which methods were used and why | [`docs/methods.md`](docs/methods.md) |
| How the course ERP data will be plugged in | [`docs/erp_adapter.md`](docs/erp_adapter.md) |
| Task distribution | `docs/team.md` (to be added) |
