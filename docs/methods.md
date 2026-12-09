# Methods

This document describes each method in the pipeline and why we use it.
Literature references will be linked to the week-1 survey in
`docs/references.md`. Assumptions are listed in
[`data_cleaning.md`](data_cleaning.md#4-modelling-assumptions).

Status: sections 1–3 are implemented; sections 4–8 are planned.

## 1. Data adapter (`src/load_data.py`)

**What.** Reads the raw files, cleans them and writes canonical tables
(machines, processes, routings, products, orders, operations, eligibility).

**Why.** The course ERP export is not available yet. Keeping all
source-specific code in one adapter means that, later, only a new adapter
that writes the same tables is needed; every scheduling method stays the same.

## 2. Infinite-capacity baseline: MRP backward plan (`src/infinite_plan.py`)

**What.** Each order is scheduled **backward from its deadline**: the last
operation ends on the deadline, and each earlier operation ends when the next
one starts. Every operation runs on a fixed **default machine**, the fastest
eligible one, the way an ERP routing names a primary work centre. Machine load
is ignored, so a machine may run several jobs at the same time.

**Why.** The dataset contains no plan, so we create the plan an MRP system
would produce. This is our "ERP output" to compare against. Backward
scheduling with infinite capacity is standard MRP logic: it releases work as
late as possible and assumes lead times can always be met.

**Result.** On paper the plan is perfect: every order finishes exactly on its
deadline. The only warning MRP would give is that order 7 must start
7.5 days before it is released (its InDate).

## 3. Overload analysis: CRP logic (`src/infinite_plan.py`)

**What.** The planned work is summed per machine per calendar day (operations
that cross midnight are split) and compared with 1440 available minutes per
day. We report overloaded machine-days, peak daily load, total overload hours
and the largest number of jobs the plan runs at once on a machine. We also
compute a **pooled** load per machine group: the group's total work divided by
the combined speed of all its machines over the horizon, without setups.

**Why.** Capacity requirements planning (CRP) is the step after MRP that
checks a plan against capacity. The pooled load tells two kinds of overload
apart:

- **Unavoidable:** above 100 % even if the work is shared perfectly. No
  schedule can fix this.
- **Caused by the plan:** the group has enough capacity in total, but the plan
  puts too much on one machine.

**Results** (files in `results/`):

| | Value |
|---|---|
| Machine-days with load | 231 |
| Overloaded machine-days (> 100 %) | 152 |
| Total overload | ≈ 7,790 h |
| Highest daily peak | M9 (slitting): 890 %, up to 10 jobs at once |
| Machines left idle by the plan | 9 of 15 (M2, M5, M6, M8, M10–M13, M15) |

| Machine group | Pooled load (no setups) |
|---|---|
| Printing (M1–M3) | 57 % |
| Dry lamination (M4–M6) | 63 % |
| Extrusion (M7–M8) | 52 % |
| Slitting (M9–M13) | 83 % |
| Bag making (M14–M15) | 53 % |

Every machine group has enough capacity in total. Most of the overload comes
from the plan itself: all work goes to the fastest machine. The exception is
**M3**. 35 orders need 8–9 colours and only M3 can print them, which loads M3
to about 155 % of the horizon. Rebalancing cannot remove that bottleneck, so
some tardiness is unavoidable. The finite-capacity methods below must
therefore (a) use the idle machines and (b) sequence the M3 queue well.

## 4. ERP plan as executed (planned)

Follow the infinite plan's sequence and fixed machines on real capacity (one
job at a time per machine). This shows what happens if the shop simply trusts
the ERP plan.

## 5. Dispatching rules: EDD and SPT (planned)

Non-delay list scheduling with machine choice. These are simple, widely used
finite-capacity baselines.

## 6. CP-SAT flexible job shop (planned)

OR-Tools CP-SAT model: one optional interval per eligible machine, no overlap
per machine, precedence within each order, release dates, and minimum total
tardiness as the objective. It is warm-started from the best dispatching
schedule, with a fixed seed and time limit.

## 7. Schedule validator (planned)

Checks every schedule for overlaps, precedence, eligibility and release dates.
It is used by the tests and by `run_all`.

## 8. Metrics (planned)

Total, mean and maximum tardiness (days), number and percentage of tardy
orders, makespan, machine utilisation and solver time.

## Not possible with this data

Machine-learning estimates of processing times need realized (actual)
durations, which the dataset does not contain. This is future work for when
the ERP data is available.
