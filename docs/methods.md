# Methods

This document describes each method in the pipeline and why we use it.
Citations (author, year) refer to [`references.md`](references.md), which
holds the week-1 survey's references and a table of which reference supports
which method. Assumptions are listed in
[`data_cleaning.md`](data_cleaning.md#4-modelling-assumptions).

Status: sections 1–9 are implemented. `python -m src.run_all` reproduces
every number and chart in this document.

## 1. Data adapter (`src/load_data.py`)

**What.** Reads the raw files, cleans them and writes canonical tables
(machines, processes, routings, products, orders, operations, eligibility).

**Why.** The course ERP export is not available yet. Keeping all
source-specific code in one adapter means that, later, only a new adapter
that writes the same tables is needed; every scheduling method stays the same.
This follows industrial practice, where the ERP stays the system of record
and a separate scheduling layer reads orders and routings from it (Barták et
al., 2010; Fraunhofer ICNAP, 2025).

## 2. Infinite-capacity baseline: MRP backward plan (`src/infinite_plan.py`)

**What.** Each order is scheduled **backward from its deadline**: the last
operation ends on the deadline, and each earlier operation ends when the next
one starts. Every operation runs on a fixed **default machine**, the fastest
eligible one, the way an ERP routing names a primary work centre. Machine load
is ignored, so a machine may run several jobs at the same time.

**Why.** The dataset contains no plan, so we create the plan an MRP system
would produce. This is our "ERP output" to compare against. Backward
scheduling with infinite capacity is standard MRP logic: it releases work as
late as possible and assumes lead times can always be met. Ignored capacity
and fixed lead times are the known weaknesses of MRP (Billington et al., 1983;
Buchmeister et al., 2019), and this baseline makes them visible.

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
checks a plan against capacity; finite-capacity MRP approaches start from the
same check (Wuttipornpun & Yenradee, 2004; Rossi & Pero, 2011). The pooled
load tells two kinds of overload apart:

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
therefore (a) use the idle machines and (b) sequence the M3 queue well. This
is the bottleneck view of the theory of constraints: the constrained resource
sets the output of the whole plant (Duclos & Spencer, 1995; Wuttipornpun &
Yenradee, 2007).

## 4. ERP plan as executed (`src/dispatching.py`)

**What.** Each operation keeps the machine the infinite plan gave it, and each
machine keeps the plan's sequence (by planned start). An order is released to
the shop at the later of its InDate and its MRP planned start, as an MRP system
would release it. Each operation then starts as soon as its machine is free
and its previous operation is done. One job runs on a machine at a time.

**Why.** This shows what really happens if the shop trusts the ERP plan
without a capacity check. It is the "before" picture for every
finite-capacity method.

## 5. Dispatching rules: EDD and SPT (`src/dispatching.py`)

**What.** A dispatching rule decides which waiting job a machine takes next:

- **EDD (Earliest Due Date):** the job whose order is due first.
- **SPT (Shortest Processing Time):** the job with the shortest processing
  time on that machine.

Our machines can be chosen (a flexible job shop), so we use Giffler–Thompson
style list scheduling with a machine choice:

1. Each order's next unscheduled operation is a candidate.
2. Find the earliest possible finish time C\* over all candidates and their
   eligible machines; call that machine m\*.
3. The conflict set is the candidates that could start on m\* before C\*.
4. The rule (EDD or SPT) picks one of them; ties go to the lower order id.
5. The chosen operation goes to the eligible machine where it finishes
   first (earliest completion time).

Step 2 uses the earliest *finish*, not the earliest start. Otherwise a job
could be put on a very slow free machine (for example M13, 10 m/min) while a
fast machine is about to free up.

**Why.** Dispatching rules are the simplest and most widely used way to turn
work into a feasible schedule on the shop floor. They are fast and easy to
explain, which makes them the natural baseline: an optimisation method is
only worth its cost if it beats them (Panwalkar & Iskander, 1977; Blackstone
et al., 1982). EDD targets due dates; SPT clears short jobs quickly. Comparing
both shows the trade-off.

## Results so far

Every schedule below passes the validator. The infinite plan does not: it has
191 overlaps on machines and starts order 7 before its release.

| Method | Total tardiness (days) | Tardy orders | Max tardiness (days) | Mean flow time (days) | Makespan (days) | Machines used |
|---|---|---|---|---|---|---|
| Infinite plan (on paper) | 0 | 0 | 0 | – | 64 | 6 |
| ERP plan as executed | 4,930 | 59 of 59 | 147.0 | 121.1 | 210.0 | 6 |
| EDD | 673 | 29 of 59 | 53.5 | 38.8 | 113.5 | 15 |
| SPT | 507 | 14 of 59 | 87.0 | 27.5 | 122.0 | 14 |
| CP-SAT (120 s) | 346 | 11 of 59 | 73.5 | 33.4 | 114.1 | 15 |
| *Lower bound (CP-SAT)* | *220* | | | | | |

- **Trusting the ERP plan is very costly.** Every order is late, by 84 days
  on average, because 6 machines take all the work while 9 stay idle.
- **Simple rules already reduce total tardiness by 86–90 %**, mainly because
  they use the idle machines.
- **SPT has fewer tardy orders, but larger extreme delays.** It keeps pushing
  long jobs back: order 7, the longest job, is 87 days late under SPT but
  13 days late under EDD.
- **M3 sets a floor.** The 35 jobs only M3 can print need 99.4 days of M3
  time, while the last deadline is day 64. Under every rule M3 is the busiest
  machine (81–88 %), so some tardiness cannot be avoided.
- **CP-SAT cuts total tardiness by another 32 % compared with SPT** (49 %
  compared with EDD, 93 % compared with the ERP plan as executed), with fewer
  tardy orders (11) and a smaller worst case than SPT.
- **The optimum lies between 220 and 346 days.** No schedule can do better
  than 220 days, so CP-SAT's solution is at most 36.5 % above the optimum.
  The gap is probably mostly a weak bound, not a weak solution.

## 6. CP-SAT flexible job shop (`src/cpsat_scheduler.py`)

**What.** A constraint programming model of the full problem, solved with
Google OR-Tools CP-SAT:

- For each operation and each eligible machine there is an *optional*
  interval. Exactly one of them is chosen, which assigns the machine.
- The intervals on one machine may not overlap (finite capacity).
- An order's operations follow its routing (precedence), and the first one
  cannot start before the order's InDate (release).
- Objective: minimise total tardiness, Σ max(0, completion − deadline).

The search is warm-started (hinted) with the best dispatching schedule (SPT).
It runs with a fixed random seed (42), 8 workers and a 120 s time limit
(`src/config.py`). CP-SAT also proves a **lower bound**: no schedule can have
less total tardiness than this. The gap between the solution and the bound
shows how far from optimal the solution can be at most.

**Why.** Dispatching rules make one greedy decision at a time and never
revisit it. CP-SAT considers machine choice and sequence together and keeps
improving the whole schedule. Our problem is a flexible job shop
(Dauzère-Pérès et al., 2024), and constraint programming with optional
intervals is a proven way to solve such problems (Meng et al., 2021; Kovács
et al., 2021; Lan & Berkhout, 2025). Starting from the dispatching schedule
guarantees the result is never worse than the best rule.

**Notes.**
- With a time limit and parallel workers the search is not fully
  deterministic. Two 120 s runs gave 339.2 and 346.1 days, so treat the
  numbers below as ± a few percent. The exact schedule used in the report is
  saved in `results/schedule_cpsat.csv`, and its solver details in
  `results/cpsat_log.json`.
- In OR-Tools 9.15, `objective_value` at the time limit was sometimes a bit
  higher than the returned solution's real value. We therefore compute the
  objective from the returned solution itself.

## 7. Schedule validator (`src/validate.py`)

**What.** Checks that every operation is scheduled once, on an eligible
machine, with the right duration, in routing order, not before its order's
release, and that no machine runs two operations at once.

**Why.** A schedule that looks good but breaks a constraint is worthless.
Every method's output is checked automatically, in the tests and when the
pipeline runs. The same checks also prove that the infinite plan cannot be
executed.

## 8. Metrics (`src/metrics.py`)

Total, mean and maximum tardiness (days), number and percentage of tardy
orders, mean flow time (completion − release), makespan, number of machines
used, mean utilisation of the machines used, and solver time. The main
objective is unweighted total tardiness, because the direction of the
priority field is unknown.

## 9. Charts (`src/plots.py`)

| File | Shows |
|---|---|
| `results/load_heatmap_infinite_plan.png` | Load per machine and day in the ERP plan: red = overload, white = idle |
| `results/load_heatmap_cpsat.png` | The same for CP-SAT: no day above 100 % |
| `results/gantt_erp_executed.png`, `results/gantt_cpsat.png` | Machine timelines; tardy orders in orange |
| `results/tardiness_by_method.png` | Total tardiness per method with the CP-SAT lower bound |

The heatmaps share one colour scale and one day range so they can be placed
side by side. Colours are a blue–grey–red diverging scale centred on 100 %,
and the categorical colours come from a colour-blind-safe palette.

## Not possible with this data

Machine-learning estimates of processing times need realized (actual)
durations, which the dataset does not contain. Studies that do this learn
from recorded operation times or ERP lead times (Müller & Grumbach, 2023;
Krupnik-Worek & Skoczypiec, 2026; Talonpoika, 2026). This is future work for
when the ERP data is available. An LLM interface for planners (Abgaryan et
al., 2024; Grumbach & Görlitz, 2026) is also future work.
