"""Proven lower bound on total tardiness from a single-machine relaxation.

Some operations can run on one machine only (here: 8-9 colour printing on M3).
Relax the full problem as follows; each step can only lower the optimum:

1. every other machine has infinite capacity, so after such an operation its
   order needs at least `tail` more minutes (fastest machine for each later
   operation, no waiting);
2. release dates are set to 0;
3. orders without such an operation count as 0 tardiness.

What remains is the classical single-machine total tardiness problem 1||sum T
with due dates d' = due - tail. It is solved exactly by dynamic programming
over the sets of jobs that can come first, pruned with Emmons' dominance rule
(if p_i <= p_j and d_i <= d_j, some optimal sequence has i before j;
Emmons, 1969). Its optimum is a valid lower bound for the full problem.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import pandas as pd

from src import config
from src.load_data import load_processed


@dataclass
class SingleMachineBound:
    machine: str
    n_jobs: int
    bound_min: int
    sequence: list[int]  # order ids in the relaxation's optimal sequence
    states: int


def single_machine_total_tardiness(p: list[int], d: list[int], max_states: int = 2_000_000) -> tuple[int, list[int], int]:
    """Exact 1||sum T by DP over dominance-closed job sets. Returns (value, sequence, states)."""
    n = len(p)
    succ = [0] * n  # succ[i]: jobs that i must precede
    for i in range(n):
        for k in range(n):
            if i != k and p[i] <= p[k] and d[i] <= d[k]:
                strictly = not (p[k] <= p[i] and d[k] <= d[i])
                if strictly or i < k:  # identical jobs: lower index first
                    succ[i] |= 1 << k

    total = {0: 0}

    @lru_cache(maxsize=None)
    def best(S: int) -> tuple[int, tuple[int, ...]]:
        if S == 0:
            return 0, ()
        if best.cache_info().currsize > max_states:
            raise RuntimeError("single-machine DP: too many states")
        tot = sum(p[i] for i in range(n) if S >> i & 1)
        out = None
        for j in range(n):
            if S >> j & 1 and not succ[j] & S:  # j may be last among S
                v, seq = best(S & ~(1 << j))
                v += max(0, tot - d[j])
                if out is None or v < out[0]:
                    out = (v, seq + (j,))
        return out

    value, seq = best((1 << n) - 1)
    states = best.cache_info().currsize
    best.cache_clear()
    return value, list(seq), states


def single_machine_jobs(tables: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Per machine: operations that only that machine can run, with p and d' = due - tail."""
    e, ops = tables["eligibility"], tables["operations"]
    orders = tables["orders"].set_index("order_id")
    fastest = e.groupby("op_id")["proc_min"].min()
    machines = e.groupby("op_id")["machine"].agg(set)
    seq = ops.set_index("op_id")[["order_id", "op_seq"]]
    out: dict[str, list[dict]] = {}
    for op_id, ms in machines.items():
        if len(ms) != 1:
            continue
        m = next(iter(ms))
        oid, s = int(seq.at[op_id, "order_id"]), int(seq.at[op_id, "op_seq"])
        later = ops.loc[(ops["order_id"] == oid) & (ops["op_seq"] > s), "op_id"]
        tail = int(fastest[later].sum())
        out.setdefault(m, []).append({"op_id": op_id, "order_id": oid, "p": int(fastest[op_id]),
                                      "d": int(orders.at[oid, "due_min"]) - tail})
    return {m: pd.DataFrame(rows) for m, rows in out.items()}


def lower_bound(tables: dict[str, pd.DataFrame]) -> SingleMachineBound | None:
    """Best (largest) single-machine bound over all machines that have such jobs."""
    best_bound = None
    for m, jobs in single_machine_jobs(tables).items():
        if jobs["order_id"].duplicated().any():
            continue  # one order with two such operations: the relaxation above does not apply
        try:
            v, seq, states = single_machine_total_tardiness(jobs["p"].tolist(), jobs["d"].tolist())
        except RuntimeError:
            continue
        b = SingleMachineBound(m, len(jobs), v, [int(jobs["order_id"].iat[i]) for i in seq], states)
        if best_bound is None or b.bound_min > best_bound.bound_min:
            best_bound = b
    return best_bound


def main() -> None:
    b = lower_bound(load_processed())
    if b is None:
        print("No machine has operations that only it can run.")
        return
    print(f"Single-machine relaxation on {b.machine}: {b.n_jobs} jobs, {b.states} DP states")
    print(f"Proven lower bound on total tardiness: {b.bound_min / config.MINUTES_PER_DAY:.1f} days")


if __name__ == "__main__":
    main()
