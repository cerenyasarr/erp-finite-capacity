# Data cleaning and preparation

This document explains where the data comes from, what was checked, what was
changed, and which modelling assumptions we had to add. The step-by-step
numbers produced by the code are in
[`data/processed/cleaning_log.md`](../data/processed/cleaning_log.md).

## 1. Data source

The course ERP system is not available to students yet, so we use a public
proxy dataset: *Data for Flexible Packaging Scheduling* (M. Tarigan, Mendeley
Data, 2025, DOI 10.17632/h66hb89k6z.1, CC BY 4.0). It describes a flexible
packaging plant with 15 machines in 5 machine groups, 6 processes, 7 routings,
26 product types and 59 customer orders. Details are in
[`data/README.md`](../data/README.md).

The raw files are kept unchanged in `data/raw/`. All cleaning happens in code
(`src/load_data.py`), so it can be repeated and reviewed.

## 2. How to reproduce

```bash
python -m src.load_data     # writes data/processed/*.csv and cleaning_log.md
python -m pytest            # checks the cleaned data
```

## 3. Cleaning steps

| # | Step | Result on this dataset |
|---|---|---|
| 1 | Read each xlsx with `header=1` (row 0 is a title such as "List of Machine"). | 6 tables read. |
| 2 | `4-Width.xlsx` also contains copies of all other sheets. Check that each copy equals its standalone file, then use only the `4-Width` sheet. | 5 duplicate sheets, all identical, removed. |
| 3 | Rename columns to English snake_case (e.g. *Lebar Bahan* → `width_idx`, *Prioritas* → `priority`). Unexpected or missing columns stop the run. | All columns mapped. |
| 4 | Strip whitespace in text and codes. Codes are kept as given (M1…M15, P1, P2, P2b, P3–P5). | No whitespace found. |
| 5 | Fix spelling in display names only: "Sliting" → "Slitting", "Drylaminasi" → "Dry lamination". | 8 machine names fixed. |
| 6 | Convert types: dates → datetime, numbers → int/float. Anything that does not parse stops the run. | All values parsed. |
| 7 | Report missing values per table. | Only `max_colors` is empty, for the 12 non-printing machines. This is on purpose (no colour limit applies), so it is kept as missing and not imputed. |
| 8 | Check duplicates; ids must be unique. | No duplicate rows or ids. The width table's `No` column equals `width_idx` in every row and was dropped. |
| 9 | Range checks: running meters > 0, speeds > 0, setup ≥ 0, priority 1–5, InDate ≤ Deadline. | No violations. |
| 10 | Consistency: `Day` = Deadline − InDate in days, and `Due Dates` = `Day` × 1440. | No mismatches. So `Due Dates` is the window length in minutes, not a date. |
| 11 | Referential integrity: order → product type, product → routing, product → width, routing step → process. | No broken references. |
| 12 | Add the process → machine mapping (assumption, see below). | Stored in `src/config.py`. |
| 13 | Derived columns: t0 = earliest InDate; `release_min`, `due_min` relative to t0; `effective_speed` = MinSpeed × Ratio Speed. | t0 = 2022-09-11 00:00, horizon 64 days. |
| 14 | Explode each order into operations using its routing string. | 59 orders → 237 operations. |
| 15 | Build the eligibility table (operation × machine) with processing times. | 667 pairs; every operation has at least one machine. |
| 16 | Flag, do not delete: orders that cannot meet their deadline even alone; unused product types. | Order 7 flagged; 15 of 26 product types unused (information only). |

Nothing was deleted from the order book. The only rows removed are the
duplicate sheets in `4-Width.xlsx`.

## 4. Modelling assumptions

The dataset does not document these points, so we had to decide them. Each one
lives in `src/config.py` and can be changed there.

1. **Time unit and calendar.** Minutes; t = 0 at the earliest InDate
   (2022-09-11 00:00). The plant runs 24/7 because the data has no shift
   calendar.
2. **Process → machine groups.** Not in the data; inferred from the machine
   names: P1 → M1–M3 (printing), P2 and P2b → M4–M6 (dry lamination),
   P3 → M7–M8 (extrusion), P4 → M9–M13 (slitting), P5 → M14–M15 (bag making).
3. **Speed.** Effective speed (m/min) = MinSpeed × Ratio Speed.
4. **Processing time.** `ceil(running_meter / effective_speed) + setup_min`.
   Setup is the machine's SetupTime and does not depend on the sequence.
5. **Same length for every operation.** The order's running meters apply to
   every operation (no scrap or length change between steps).
6. **Colour eligibility.** A printing machine can print a product only if the
   product's colours ≤ the machine's `Color` (M1, M2: 7; M3: 9). Other
   processes have no colour limit.
7. **Width.** The data gives no machine width limits, so width is not modelled.
8. **Priority.** It is unknown whether 1 or 5 is the highest priority. The
   main objective is therefore unweighted total tardiness. Weighted results are
   reported only as a side result, with the direction stated.

## 5. What the cleaned data already shows

- 35 of the 59 orders need 8–9 colours, so only M3 can print them, and M3 is
  the slowest printer (100 m/min). Printing on M3 is the bottleneck.
- Order 7 (983,104 m, 15-day window) needs at least 22.5 days even if it were
  alone in the plant. It will be late in every schedule.
- The data has no realized durations, so machine-learning estimates of
  processing times are not possible with this dataset (future work).
