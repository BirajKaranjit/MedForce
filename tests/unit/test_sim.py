from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pytest

from m3v.config.params import load_preset, preset_values
from m3v.domain.state import TreatmentKind
from m3v.sim.dynamics import lag_filter, simulate

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def v() -> dict[str, float]:
    return preset_values(load_preset(ROOT / "configs" / "patients" / "crohn_ileal_default.yaml"))


def _run(v: dict[str, float], seed: int, n: int = 600, **kw: object):  # type: ignore[no-untyped-def]
    return simulate(v, np.random.default_rng(seed), "P", date(2022, 1, 3), n, **kw)  # type: ignore[arg-type]


def test_calibration_matches_sourced_anchors(v: dict[str, float]) -> None:
    """Median CRP normalisation ~9 weeks and image normalisation ~17 weeks after drug start
    (Srinivasan 2024, Table 1 means), the anchors the dynamics were calibrated to."""
    crp_days, img_days = [], []
    for seed in range(120):
        tr = _run(v, seed, 400)
        s = tr.traits.start_delay
        m_crp, m_img = (
            lag_filter(tr.a, v["views.tau_crp_days"]),
            lag_filter(tr.a, v["views.tau_img_days"]),
        )
        crp = v["views.crp_baseline_mg_per_l"] * np.exp(v["views.crp_gain"] * m_crp)
        wall = v["views.wall_normal_mm"] + v["views.wall_gain_activity_mm"] * m_img + v["views.wall_gain_fibrosis_mm"] * tr.f
        for out, mask in ((crp_days, crp < 5.0), (img_days, wall <= v["views.wall_healed_mm"])):
            idx = np.nonzero(mask[s:])[0]
            out.append(idx[0] if idx.size else np.nan)
    assert abs(np.nanmedian(crp_days) - 63) <= 12
    assert abs(np.nanmedian(img_days) - 119) <= 20
    assert np.nanmedian(img_days) > np.nanmedian(crp_days) + 30  # the image lags CRP, as sourced


def test_drug_exposure_rises_and_activity_falls(v: dict[str, float]) -> None:
    tr = _run(v, 3, 300)
    s = tr.traits.start_delay
    assert tr.e[s + 60] > 0.9 > tr.e[s + 2]
    if s > 0:
        assert tr.e[:s].max() == 0.0
    assert tr.a[s + 120] < tr.a[0] - 0.2


def test_fibrosis_is_monotone_and_bounded(v: dict[str, float]) -> None:
    for seed in range(15):
        tr = _run(v, seed, 800)
        assert np.all(np.diff(tr.f) >= -1e-12)
        assert tr.f.min() >= 0 and tr.f.max() <= 1 and tr.a.min() >= 0 and tr.a.max() <= 1


def test_flares_occur_and_raise_activity(v: dict[str, float]) -> None:
    tr = _run(v, 4, 500, forced_flare_days=(300,))
    assert any(d == 300 for d, _ in tr.flares)
    assert tr.a[301] > tr.a[299] + 0.15
    counts = [len(_run(v, s, 700).flares) for s in range(30)]
    assert sum(c > 0 for c in counts) >= 10


def test_some_patients_switch_to_second_line(v: dict[str, float]) -> None:
    n = sum(any(c.kind is TreatmentKind.SECOND_LINE_START for c in _run(v, s, 1100).changes) for s in range(40))
    assert 5 <= n <= 35


def test_simulation_is_deterministic_per_seed(v: dict[str, float]) -> None:
    a, b, c = _run(v, 9), _run(v, 9), _run(v, 10)
    assert np.array_equal(a.a, b.a) and not np.array_equal(a.a, c.a)
