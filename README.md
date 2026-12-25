# From Infinite to Finite Capacity

SE 319 – Special Topics in Software Engineering, Maltepe University, Fall 2026–27.
Group 1 term project. Instructor: Asst. Prof. Önder Tombuş.

An ERP/MRP plan assumes that every machine has infinite capacity. It looks
perfect on paper but cannot be executed, because a real machine runs one job at
a time. This project turns such a plan into a feasible finite-capacity schedule
with constraint programming and measures the difference.

**Final report:** [Word](deliverables/Final_Report.docx) · [PDF](deliverables/Final_Report.pdf)

## Results

59 orders, 237 operations, 15 machines. Tardiness is how late an order finishes
after its deadline; the total is the sum over all orders.

| Method | Feasible | Total tardiness (days) | Tardy orders |
|---|---|---|---|
| Infinite-capacity plan (ERP/MRP output) | **no**: 191 machine overlaps | 0 on paper | 0 on paper |
| ERP plan as executed | yes | 4,930 | 59 |
| EDD rule (earliest due date first) | yes | 673 | 29 |
| SPT rule (shortest job first) | yes | 507 | 14 |
| **CP-SAT (constraint programming)** | yes | **323** | **10** |
| Proven lower bound | | 294 | |

![Total tardiness by method](results/tardiness_by_method.png)

**Before.** The ERP plan overloads 6 machines, up to 890 % of a day's capacity,
while 9 machines stay idle:

![Load of the infinite-capacity plan](results/load_heatmap_infinite_plan.png)

**After.** The CP-SAT schedule uses 14 machines and never exceeds 100 %. Most of
the remaining tardiness comes from M3, the only printer for 8–9 colours:

![CP-SAT machine timeline](results/gantt_cpsat.png)

Full table: [`results/summary.md`](results/summary.md).

## Where the numbers come from

Nothing is typed in by hand. The code reads the dataset, applies the documented
assumptions and calculates the rest.

| Number | Calculation |
|---|---|
| Processing time | running meters ÷ (MinSpeed × Ratio Speed), rounded up, + setup time |
| Tardiness of an order | max(0, completion − deadline) |
| Machine load | planned minutes per day ÷ 1,440 |
| 323.4 days | tardiness of all orders in the best CP-SAT run: 465,766 min ÷ 1,440 |
| 294.3 days | exact optimum of an easier problem (only the 35 jobs that M3 alone can print): 423,794 min ÷ 1,440 |
| 9.0 % optimality gap | (323.4 − 294.3) ÷ 323.4 |

The true optimum lies between 294.3 and 323.4 days, so no schedule can improve
on ours by more than 9.0 %.

![Lower and upper bound](deliverables/figures/bounds.png)

Section 6 of the report follows one order through the whole calculation.

## Constraint programming

In constraint programming we describe what a valid solution looks like, and a
solver searches for the best one. We use CP-SAT from
[Google OR-Tools](https://developers.google.com/optimization).

![Constraint programming in this project](deliverables/figures/constraint_programming.png)

**Why we used it.** The rule missing from the ERP plan, one job at a time on each
machine, is a single built-in constraint in CP-SAT. It also decides machine and
sequence together, while EDD and SPT take one decision at a time and never
change it.

**What it achieved.** 36 % less total tardiness than the best simple rule (SPT)
and 93 % less than the ERP plan as executed. The cost is about ten minutes of
computing and a longer mean flow time than SPT (33.8 against 27.5 days).

Details: [`docs/methods.md`](docs/methods.md) and section 7 of the report.

## Data

*Data for Flexible Packaging Scheduling* by M. Tarigan, Mendeley Data, 2025,
[DOI 10.17632/h66hb89k6z.1](https://doi.org/10.17632/h66hb89k6z.1), CC BY 4.0.
It has the structure of an ERP export: machines, routings, products and orders.
To use other data, such as a company's Excel files or an ERP export, write a new
adapter that produces the same tables; see [`docs/erp_adapter.md`](docs/erp_adapter.md).

## How to run

Requires Python 3.12.

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m src.run_all                 # everything (~10 min: 5 CP-SAT runs x 120 s)
python -m src.run_all --cpsat-runs 1  # quicker: one CP-SAT run (~2 min)
python -m src.run_all --reuse-cpsat   # keep the saved CP-SAT schedule
python -m pytest                      # 42 tests
```

CP-SAT stops at a time limit and searches in parallel, so a new run can give a
different total; our five runs gave 323 to 357 days. The schedule used in the
report is saved in `results/schedule_cpsat.csv`; use `--reuse-cpsat` to keep it.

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
docs/                   data cleaning, methods, references, adapter guide, team
deliverables/           final report and its figures
```

## Documents

| Topic | Where |
|---|---|
| Data source and cleaning | [`data/README.md`](data/README.md), [`docs/data_cleaning.md`](docs/data_cleaning.md), [`cleaning_log.md`](data/processed/cleaning_log.md) |
| Methods and reasoning | [`docs/methods.md`](docs/methods.md) |
| Literature review | section 2 of the report |
| References | [`docs/references.md`](docs/references.md) |
| Task distribution | [`docs/team.md`](docs/team.md) |

## Team and contributions

This is a group project by five students. The repository is hosted on Ceren's
GitHub account and the work was uploaded from there, so the commit history shows
one name. It does not show who did what; the table below does.

| Member | Role | Main contribution |
|---|---|---|
| Ceren Yaşar | Data engineer | Data adapter and cleaning; report sections on data, calculations and constraint programming |
| Abdulalim Aldemir | Planning analyst (MRP/CRP) | Infinite-capacity plan and overload analysis |
| Doğukan Toprak | Scheduling developer | ERP plan as executed, EDD and SPT rules, validator, metrics |
| Muhammed Efe Taycı | Optimisation developer | CP-SAT model and experiments, lower bound |
| Mohamed Abouagwa | Integration and documentation | Pipeline, charts, documentation, report and slide editing |

The literature survey and the choice of methods and assumptions were done by all
members. Files and report sections per member: [`docs/team.md`](docs/team.md).
