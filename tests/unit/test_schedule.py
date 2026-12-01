from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pytest

from m3v.config.params import load_preset, preset_values
from m3v.sim.dynamics import simulate
from m3v.sim.schedule import plan_visits

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def v() -> dict[str, float]:
    return preset_values(load_preset(ROOT / "configs" / "patients" / "crohn_ileal_default.yaml"))


def _plan(v: dict[str, float], seed: int):  # type: ignore[no-untyped-def]
    rng = np.random.default_rng(seed)
    tr = simulate(v, rng, "P", date(2022, 1, 3), int(v["schedule.follow_up_days"]) + 60)
    return tr, plan_visits(v, rng, tr)


def test_visits_are_irregular_and_ordered(v: dict[str, float]) -> None:
    gaps_all, counts = [], []
    for seed in range(30):
        _, plans = _plan(v, seed)
        days = [p.day for p in plans]
        assert days[0] == 0 and days == sorted(set(days))
        assert days[-1] <= v["schedule.follow_up_days"]
        gaps_all += list(np.diff(days))
        counts.append(len(days))
    assert np.std(gaps_all) > 20  # irregular
    assert 8 <= np.mean(counts) <= 13  # about 10-11 visits per patient (ADR-006)


def test_imaging_schedule(v: dict[str, float]) -> None:
    n_scans = []
    for seed in range(30):
        _, plans = _plan(v, seed)
        assert plans[0].has_mre
        for p in plans:
            if p.has_mre:
                assert p.mre_day is not None and p.mre_report_day is not None
                assert 0 <= p.mre_day <= p.day and p.mre_report_day > p.mre_day
        n_scans.append(sum(p.has_mre for p in plans))
    assert 3 <= np.mean(n_scans) <= 7
