# Using other data: Excel files or an ERP export

The pipeline runs on a public dataset. To use other data, only a new
**data adapter** is needed: a module that reads the Excel files or the ERP
export and writes the same canonical tables to `data/processed/`. Every
scheduling method, the validator, the metrics and the charts read only those
tables, so they do not change.

```
ERP export ──► new adapter ──► data/processed/*.csv ──► infinite plan, dispatching,
proxy xlsx ──► load_data.py ─┘   (same schema)          CP-SAT, metrics, charts
```

## 1. The contract: tables the scheduling code needs

These columns are **required**. Times are integer minutes from t0 (the
earliest release); machine and process codes are strings.

| Table | Column | Meaning |
|---|---|---|
| `orders` | `order_id` | unique order key (int) |
| | `release_min` | earliest start (ERP release / material availability) |
| | `due_min` | due date |
| | `priority` | kept for weighted results; direction must be documented |
| `operations` | `op_id` | unique operation key, e.g. `"<order>-<seq>"` |
| | `order_id`, `op_seq` | order and position in its routing (1, 2, …) |
| | `process` | process / work-centre code |
| `eligibility` | `op_id`, `machine` | one row per machine that can run the operation |
| | `proc_min` | processing time on that machine, setup included (int) |
| `machines` | `code` | every machine code used in `eligibility` |

Rules the adapter must guarantee (the existing checks in `src/load_data.py`
and `src/validate.py` enforce them):

- every operation has at least one row in `eligibility`;
- `op_seq` runs 1, 2, … without gaps inside each order;
- `release_min ≤ due_min`; all `proc_min > 0`;
- keys are unique and all references resolve.

The other columns in today's tables (`running_meter`, `effective_speed`,
`n_colors`, `width_mm`, …) are specific to the packaging dataset. They are
used only for cleaning checks and the pooled-load analysis and are optional
for an ERP adapter.

## 2. Steps

1. **Map the export.** Find in the ERP export: work orders (id, quantity,
   release, due date, priority), routings (operation sequence per item),
   work centres / machines, and standard times (setup + run rate per machine).
   Write the mapping down in a table in this file.
2. **Write `src/adapters/erp_export.py`.** Read the export, rename to the
   canonical columns, and build `operations` and `eligibility`. Reuse the
   helpers in `src/load_data.py` (`CleaningLog`, the duplicate, range and
   referential-integrity checks) so the ERP data gets the same cleaning log.
3. **Write the tables** with `write_processed(tables, log)`.
4. **Run the pipeline** with `python -m src.run_all` (skip the cleaning step
   or point it at the new adapter) and `python -m pytest`. The validator
   tests check every schedule against the new data.
5. **Update the docs**: the data source in `data/README.md`, the cleaning
   steps in `docs/data_cleaning.md`, and the assumptions that the ERP data
   replaces (below).

## 3. Assumptions the ERP data may replace

| Today (proxy data) | With ERP data |
|---|---|
| Process → machine groups inferred from machine names | Work-centre assignment from the routing |
| Processing time = meters / (MinSpeed × Ratio Speed) + setup | ERP standard times |
| Sequence-independent setup | Setup matrix, if the ERP has one (would need an extension of the CP-SAT model, e.g. a circuit constraint per machine) |
| 24/7 operation | Shift calendar → machine availability windows |
| Release = InDate | Planned release or material availability date |
| Unknown priority direction | Documented priority scale |

## 4. What ERP data would add

- **Realized operation times** (actual start/finish from shop-floor
  feedback) make machine-learning estimates of processing times possible,
  which the proxy data cannot support (Müller & Grumbach, 2023;
  Talonpoika, 2026). The plan-vs-actual gap can then be measured.
- **The ERP's own plan** (planned start/finish per operation) can replace
  our MRP-style backward plan in `src/infinite_plan.py` as the
  infinite-capacity baseline. Its overload analysis and "as executed"
  simulation work unchanged on any schedule in the canonical format.
