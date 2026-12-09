"""Single-machine relaxation bound (src/lower_bound.py)."""

import itertools
import random

import pytest

from src.load_data import clean
from src.lower_bound import lower_bound, single_machine_jobs, single_machine_total_tardiness


def _tardiness(p, d, seq):
    t = total = 0
    for j in seq:
        t += p[j]
        total += max(0, t - d[j])
    return total


def test_dp_matches_brute_force():
    rng = random.Random(1)
    for _ in range(300):
        n = rng.randint(1, 8)
        p = [rng.randint(1, 10) for _ in range(n)]
        d = [rng.randint(0, sum(p)) for _ in range(n)]
        if n > 1 and rng.random() < 0.3:  # identical jobs
            p[1], d[1] = p[0], d[0]
        brute = min(_tardiness(p, d, s) for s in itertools.permutations(range(n)))
        value, seq, _ = single_machine_total_tardiness(p, d)
        assert value == brute == _tardiness(p, d, seq)
        assert sorted(seq) == list(range(n))


@pytest.fixture(scope="module")
def tables():
    return clean()[0]


def test_only_m3_has_single_machine_jobs(tables):
    jobs = single_machine_jobs(tables)
    assert list(jobs) == ["M3"]
    assert len(jobs["M3"]) == 35


def test_bound_on_real_data(tables):
    b = lower_bound(tables)
    assert b.machine == "M3"
    assert round(b.bound_min / 1440, 1) == 294.3
    assert sorted(b.sequence) == sorted(single_machine_jobs(tables)["M3"]["order_id"])
