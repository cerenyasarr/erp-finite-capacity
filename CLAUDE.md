# Project handoff: From infinite to finite capacity (SE 319, Group 1)

This file carries over the context from an earlier Claude conversation. Read it fully before starting.
The user is Ceren Yaşar (4th-year software engineering student, Maltepe University). **Talk to her in Turkish.**
Code, code comments, commit messages and repo documents are in **English** (the course is English-taught).

## Course and assignment
- Course: SE 319 – Special Topics in Software Engineering. Team: Group 1.
- Project: an AI-assisted move from an infinite-capacity ERP/MRP plan (Excel output) to a feasible finite-capacity schedule.
- Week 1 (done, already shared with the instructor): a literature survey, in English, about 8 pages, 42 references.
  It lives in a Claude Docs document: https://claude.ai/artifact/WXzy8ifHfnz71TxEyh5iFs
- Week 2 (now): "each group is expected to share all of its documents, project code, and other materials".
  The instructor asks explicitly for:
  1. bibliography and references,
  2. task distribution (who does what),
  3. where the data came from and whether/how it was cleaned,
  4. which methods were used and why.
- The course ERP system has NOT been opened to students yet, so we work on a public proxy dataset and say so openly.
  When the ERP data arrives, only a data adapter should need to change.

## Dataset (proxy for the ERP export)
- "Data for Flexible Packaging Scheduling", Masmur Tarigan, Mendeley Data, 2025, DOI 10.17632/h66hb89k6z.1, licence CC BY 4.0.
- Copied into `data/raw/` (original download: ~/Downloads/Data for Flexible Packaging Scheduling).
- Files (each has a title row, then a header row → read with `header=1`):
  - `1-Machine.xlsx`: 15 machines M1–M15: Machine Name, Code, Color (max colours, printing only), MinSpeed, Ratio Speed, SetupTime.
    Groups: Printing M1–M3, Dry lamination M4–M6, Extrusion M7–M8, Slitting M9–M13, Bag making M14–M15.
  - `2-Process.xlsx`: P1 Printing, P2 1st dry lamination, P2b 2nd dry lamination, P3 Extrusion, P4 Slitting, P5 Bag making.
  - `3-Routing.xlsx`: 7 routings, e.g. "P1-P2-P3-P4-P5".
  - `4-Width.xlsx`: contains copies of ALL other sheets plus a `4-Width` sheet (width index 1–7 → 1000–1210 mm). Use only its `4-Width` sheet; drop the duplicates.
  - `5-Product Type.xlsx`: 26 types: Lebar Bahan (width index), Jumlah Warna (number of colours), Routing.
  - `6-Data Order.xlsx`: 59 orders: Prioritas (priority 1–5), Tipe Produk, Running Meter, InDate, Deadline, Day, Due Dates.
- Column names are Indonesian: Lebar Bahan = material width, Jumlah Warna = number of colours, Prioritas = priority, Tipe Produk = product type.
- No missing values in orders. `Due Dates` = Day × 1440, i.e. minutes from InDate to Deadline. Only 11 of 26 product types occur in orders.
- The dataset contains NO plan (no planned start/finish per operation). It is master data + order book. We must generate the infinite-capacity plan ourselves.

## Data cleaning checklist (implement in `src/load_data.py`, log every step, document in `docs/data_cleaning.md`)
Never modify `data/raw/`. Write cleaned tables to `data/processed/` and a cleaning log (what was checked, counts before/after, what was changed).
1. Read each xlsx with `header=1` (row 0 is a title like "List of Machine").
2. `4-Width.xlsx`: use only its `4-Width` sheet. Assert that its other sheets are identical to the standalone files, then ignore them (report this as "duplicate sheets removed").
3. Rename columns to English snake_case: No→id, Machine Name→machine_name, Code→code, Color→max_colors, MinSpeed→min_speed, Ratio Speed→speed_ratio, SetupTime→setup_min; Lebar Bahan→width_idx, Jumlah Warna→n_colors, Routing→routing_id; Tipe Press Roll→width_idx, Lebar Bahan (width sheet)→width_mm; Prioritas→priority, Tipe Produk→product_type, Running Meter→running_meter, InDate→in_date, Deadline→deadline, Day→window_days, Due Dates→window_min.
4. Strip whitespace in text and codes; keep codes as given (M1…M15, P1, P2, P2b, P3, P4, P5).
5. Fix spelling in display names only and log it: "Sliting" → "Slitting", "Drylaminasi" → "Dry lamination".
6. Types: dates → datetime, numbers → int/float; fail loudly on anything that does not parse.
7. Missing values: report per table. `max_colors` is empty for non-printing machines on purpose → keep as "not applicable", do not impute.
8. Duplicates: order ids and product ids must be unique; report any duplicated rows.
9. Range checks: running_meter > 0, speeds > 0, setup ≥ 0, priority in 1–5, in_date ≤ deadline.
10. Consistency checks: window_days == (deadline − in_date).days and window_min == window_days × 1440; report mismatches.
11. Referential integrity: every order's product_type exists; every product's routing_id exists; every process in a routing exists in the process list; every width_idx exists in the width table.
12. Process → machine-group mapping is NOT in the data; it is an assumption from machine names: P1→M1–M3, P2 and P2b→M4–M6, P3→M7–M8, P4→M9–M13, P5→M14–M15. Put it in `src/config.py` and document it.
13. Derived columns: t0 = earliest in_date; release_min and due_min relative to t0; effective_speed = min_speed × speed_ratio.
14. Explode orders into an operations table (order_id, op_seq, process, running_meter) from the routing string.
15. Eligibility table (operation × machine): machine in the process group, and for printing n_colors ≤ max_colors. Processing time = ceil(running_meter / effective_speed) + setup_min.
16. Flag, do not delete: orders whose minimum possible flow time exceeds their window (order 7 under current assumptions). Report unused product types (15 of 26 unused) as information only.
17. Output: `data/processed/{machines,processes,routings,widths,products,orders,operations,eligibility}.csv` + `data/processed/cleaning_log.md`.

## Modelling assumptions (not documented by the dataset — must be stated in docs/data_cleaning.md and docs/methods.md)
- Time unit: minutes; t = 0 at the earliest InDate (2022-09-11 00:00). Horizon to last deadline: 64 days.
- Effective speed (m/min) = MinSpeed × Ratio Speed. Processing time = Running Meter / effective speed (+ machine SetupTime, sequence-independent).
- The same Running Meter applies to every operation of an order (no scrap / length change).
- Colour eligibility: a printing machine can print a product only if product colours ≤ machine Color (M1, M2: 7; M3: 9).
- 24/7 operation (no shift calendar in the data). Width has no machine limit in the data → not modelled.
- Priority direction (is 1 highest?) is unknown → primary objective is unweighted total tardiness; weighted figures only as a side result with the assumption stated.

## Findings so far (with the assumptions above)
- 35 of 59 orders need 8–9 colours → only M3 can print them, and M3 is the slowest printer (100 m/min).
  M3 load ≈ 99 days of work vs a 64-day window → ≈155 % → printing on M3 is the real bottleneck.
- Order 7 (983,104 m, 15-day window) cannot meet its deadline even if it were alone in the factory.
- Aggregate load per process (all machines in parallel, no setups): printing 57 %, lamination 63 %, extrusion 52 %, slitting 83 %, bag making 53 %.
- So the infinite-capacity plan looks fine on paper but is infeasible — this is the story of the project.

## Planned methods (justification comes from the literature survey)
1. Data adapter (`src/load_data.py`): raw xlsx → canonical tables (machines, products, orders, operations). An ERP export later only needs a new adapter writing the same schema.
2. Infinite-capacity baseline (MRP logic): schedule each order backward from its deadline, operation by operation, on a default (fastest eligible) machine, ignoring machine load.
3. Overload analysis (CRP logic): load per machine per day vs 1440 min/day; overloaded machine-days, peak load %, total overload hours.
4. "ERP plan as executed": follow the infinite plan's sequence on real capacity with its fixed machines → realistic outcome of trusting the ERP plan.
5. Dispatching rules EDD and SPT (non-delay list scheduling with machine choice) → simple finite-capacity baselines.
6. CP-SAT (OR-Tools) flexible job shop: optional interval per eligible machine, NoOverlap per machine, precedence, release dates (InDate), minimize total tardiness; warm start (hint) from the best dispatching schedule; fixed seed and time limit.
7. Schedule validator (no overlaps, precedence, eligibility, release) used by tests and by run_all.
8. Metrics: total/mean/max tardiness (days), number and % of tardy orders, makespan, machine utilization, solver time.
9. ML for processing times: NOT possible — the data has no actual (realized) durations. Document as future work; do not fake it.
- Possible LLM interface is out of scope for week 2; mention as future work only.

## Planned repository layout
```
README.md               overview, how to run, results summary
requirements.txt        pandas, openpyxl, ortools, matplotlib, pytest (pin versions)
data/raw/               the 6 xlsx files (CC BY 4.0)
data/README.md          source, DOI, licence, file descriptions
data/processed/         generated clean CSVs
src/config.py           assumptions and parameters (seed, time limit)
src/load_data.py        adapter + cleaning
src/infinite_plan.py    MRP-like backward plan + overload analysis
src/dispatching.py      EDD, SPT, ERP-plan-as-executed
src/cpsat_scheduler.py  CP-SAT model
src/validate.py         schedule feasibility checks
src/metrics.py
src/plots.py            Gantt charts, daily load chart
src/run_all.py          full pipeline → results/
results/                CSV schedules, metrics table, PNG charts
tests/                  pytest: validator on every schedule
docs/data_cleaning.md   every cleaning step and assumption
docs/methods.md         each method + why (with literature references)
docs/references.md      the survey's references + dataset + software citations
docs/erp_adapter.md     how to plug in the course ERP export later
docs/team.md            task distribution + meeting notes — WAIT for the user's input, never invent names or tasks
```

## GitHub workflow (important)
- Use the USER's GitHub account via `gh` on her Mac (she installs with `brew install gh` and logs in with `gh auth login` herself).
- An earlier attempt to log in from a sandbox failed because that environment blocked GitHub login; Claude Code on her Mac should not have that problem.
- Do not push or create remote repos without her OK. Commit only when asked; branch first if needed.

## Status
- Literature survey: done (link above).
- Data inspected; assumptions and findings above.
- Local folder is a clone of github.com/cerenyasarr/erp-finite-capacity (branch main). Python 3.12 venv in `.venv` (system python is 3.14).
- Done: `src/config.py`, `src/load_data.py` (+ data/README.md, docs/data_cleaning.md), `src/infinite_plan.py` (MRP backward plan + CRP overload, results/*.csv), docs/methods.md sections 1–3; 17 pytest tests pass.
- Infinite plan result: 152 of 231 loaded machine-days overloaded, ≈7,790 h overload, 9 machines idle (all work on fastest machine); order 7 must start 7.5 days before InDate.
- Done (2nd step): `src/validate.py`, `src/metrics.py`, `src/dispatching.py` (ERP plan as executed, EDD, SPT via Giffler–Thompson with earliest-completion machine choice); 30 tests pass. Total tardiness: ERP-as-executed 4,930 d (59/59 late), EDD 673 d (29 late), SPT 507 d (14 late, but order 7 is 87 d late). M3-only work = 99.4 days vs 64-day horizon.
- Ceren did not know EDD/SPT; explain new methods simply (in Turkish) before or while implementing them.
- Done (3rd step): `src/cpsat_scheduler.py` (optional intervals, AddMaxEquality tardiness, SPT hint, seed 42, 8 workers, 120 s). 120 s runs give ~339–346 d total tardiness, 11–13 tardy, lower bound 219.6 d (gap ~36 %). Objective is recomputed from the solution (objective_value was observed to differ at time limit). 35 tests pass.
- Done (4th step): `src/plots.py` (load heatmaps, Gantt, tardiness bar chart; dataviz reference palette), `src/run_all.py` (`--cpsat-time`, `--reuse-cpsat`) -> results/metrics.csv, summary.md, PNGs. README has results + charts. 38 tests pass.
- Done (5th step): docs/references.md (43 survey references copied from the Claude Docs survey + dataset + software + method→reference table), citations added to docs/methods.md, docs/erp_adapter.md, README "Documents" table mapping the instructor's 4 questions to files.
- Done (6th step, optimality question): proven lower bound 294.3 d via `src/lower_bound.py` (M3 single-machine relaxation, exact DP with Emmons dominance, checked vs brute force); CP-SAT pools identical machines (M7+M8, M10+M11, cumulative cap 2); `solve_best_of` runs 5 seeds x 120 s (CPSAT_RUNS in config). Runs vary a lot (320-357 d); best 323.4 d -> at most 9.0 % above optimum. Exact optimum NOT proven (CP-SAT bound stuck at 219.6). 42 tests.
- Next: docs/team.md — wait for Ceren's task distribution; never invent names or tasks.
- Task distribution: the user will provide it at the end.
