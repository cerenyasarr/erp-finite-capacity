# Data

## Why a proxy dataset

The course ERP system has not been opened to students yet. Until it is, we use a
public dataset with the same structure as an ERP/MRP export (machines, routings,
products, orders with release and due dates). When the ERP export becomes
available, only the data adapter (`src/load_data.py`) has to change; see
`docs/erp_adapter.md`.

## Source

- **Title:** Data for Flexible Packaging Scheduling
- **Author:** Masmur Tarigan
- **Publisher:** Mendeley Data, 2025
- **DOI:** [10.17632/h66hb89k6z.1](https://doi.org/10.17632/h66hb89k6z.1)
- **Licence:** CC BY 4.0. Redistributed here unchanged, with attribution.

## Files in `raw/` (never modified)

Every sheet has a title row (row 0) and then the header row (row 1).

| File | Rows | Content |
|---|---|---|
| `1-Machine.xlsx` | 15 | Machines M1–M15: name, code, max colours (printing only), MinSpeed, Ratio Speed, SetupTime |
| `2-Process.xlsx` | 6 | Processes P1 Printing, P2/P2b 1st/2nd dry lamination, P3 Extrusion, P4 Slitting, P5 Bag making |
| `3-Routing.xlsx` | 7 | Routings as process sequences, e.g. `P1-P2-P3-P4-P5` |
| `4-Width.xlsx` | 7 | Width index 1–7 → 1000–1210 mm (sheet `4-Width`). The file also holds copies of all other sheets; they are verified identical and ignored. |
| `5-Product Type.xlsx` | 26 | Product types: width index, number of colours, routing |
| `6-Data Order.xlsx` | 59 | Orders: priority, product type, running meters, InDate, Deadline, window in days and minutes |

Column names are partly Indonesian: *Lebar Bahan* = material width,
*Jumlah Warna* = number of colours, *Prioritas* = priority,
*Tipe Produk* = product type, *Tipe Press Roll* = width index.

The dataset contains master data and an order book only. It has **no plan**
(no planned start/finish per operation) and **no realized durations**.

## Files in `processed/` (generated)

Created by `python -m src.load_data`. See `processed/cleaning_log.md` for the
full log and `docs/data_cleaning.md` for the rules and assumptions.

| File | Key | Content |
|---|---|---|
| `machines.csv` | `code` | Machines + `effective_speed` (m/min) |
| `processes.csv` | `code` | Processes + assumed machine group |
| `routings.csv` | `routing_id` | Routing strings |
| `widths.csv` | `width_idx` | Width in mm |
| `products.csv` | `product_type` | Width, colours, routing, `used_in_orders` |
| `orders.csv` | `order_id` | Orders + `release_min`, `due_min` (minutes from t0), `min_flow_min`, `infeasible_alone` |
| `operations.csv` | `op_id` | One row per (order, routing step) |
| `eligibility.csv` | (`op_id`, `machine`) | Eligible machines per operation with `run_min`, `setup_min`, `proc_min` |
