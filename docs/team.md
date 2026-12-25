# Team and task distribution

SE 319 – Group 1. Five members; each owns one part of the pipeline, its tests,
its sections of the report and its part of the presentation.

| Member | Role | Code and documents | Report sections | Presentation |
|---|---|---|---|---|
| Ceren | Data engineer | `src/load_data.py`, `src/config.py`, `data/README.md`, `docs/data_cleaning.md`, `tests/test_load_data.py` | 3. Data, 6. Where the numbers come from, 7. Constraint programming | Opening, dataset, cleaning (slides 1–5) |
| Abdulalim | Planning analyst (MRP/CRP) | `src/infinite_plan.py`, overload analysis, `tests/test_infinite_plan.py` | 4.1 Infinite-capacity baseline, 4.2 Overload analysis, 5.1 | MRP plan, overload, ERP plan as executed (slides 6–7) |
| Doğukan | Scheduling developer (rules and validation) | `src/dispatching.py`, `src/validate.py`, `src/metrics.py`, `tests/test_schedules.py` | 4.3 ERP plan as executed, 4.4 Dispatching rules, 4.6 Validation, 5.4 | Dispatching rules, validator, tests (slides 8, 11) |
| Efe | Optimisation developer | `src/cpsat_scheduler.py`, `src/lower_bound.py`, CP-SAT experiments, `tests/test_cpsat.py`, `tests/test_lower_bound.py` | 4.5 CP-SAT, 4.6 Lower bound, 5.2, 5.3 | CP-SAT, lower bound, results table (slides 9, 10, 12) |
| Mohamed | Integration, documentation and presentation lead | `src/run_all.py`, `src/plots.py`, `README.md`, `docs/methods.md`, `docs/references.md`, `docs/erp_adapter.md`, report and slide editing | 1. Introduction, 8. Discussion, 9. Future work, 11. Reproducibility, References | Results charts, conclusion, future work, references (slides 13–19) |

## Shared work

| Task | Who |
|---|---|
| Week 1 literature survey (report section 2) | All members |
| Choosing the methods and assumptions | All members (group meeting) |
| Reviewing each other's code (pull-request style) | Ceren ↔ Abdulalim, Doğukan ↔ Efe, Mohamed reviews integration |
| Presentation | Each member presented their own part |

