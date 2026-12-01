from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pytest

from m3v.config.params import load_preset, preset_values
from m3v.observed.vocab import Analyte, to_canonical
from m3v.sim.dynamics import lag_filter, simulate
from m3v.sim.schedule import plan_visits
from m3v.views.labs.labs import (
    LabChangeSpec,
    albumin_bcg_bias,
    build_eras,
    format_lab,
    generate_labs,
)

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def v() -> dict[str, float]:
    return preset_values(load_preset(ROOT / "configs" / "patients" / "crohn_ileal_default.yaml"))


def _labs(v: dict[str, float], seed: int, change: LabChangeSpec | None = None):  # type: ignore[no-untyped-def]
    rng = np.random.default_rng(seed)
    tr = simulate(v, rng, "P", date(2022, 1, 3), 1160)
    vis = plan_visits(v, rng, tr)
    return (
        tr,
        vis,
        generate_labs(
            v,
            np.random.default_rng(seed + 1),
            tr,
            vis,
            "P",
            change,
            np.random.default_rng(seed + 2),
        ),
    )


def test_timing_missingness_and_units(v: dict[str, float]) -> None:
    units, n_missing, total = set(), 0, 0
    for seed in range(25):
        tr, vis, out = _labs(v, seed)
        for r in out.results:
            assert r.reported_on >= r.collected_on
            units.add((r.analyte, r.unit))
        have = {(r.visit_id, r.analyte) for r in out.results}
        total += len(vis) * 4
        n_missing += len(vis) * 4 - len(have)
    assert (Analyte.CRP, "mg/dL") in units and (
        Analyte.CRP,
        "mg/L",
    ) in units  # benign unit-format quirk occurs
    assert 0.005 < n_missing / total < 0.15


def test_crp_silent_patients_barely_respond(v: dict[str, float]) -> None:
    rises = {True: [], False: []}
    for seed in range(120):
        tr, vis, out = _labs(v, seed)
        crp = [(r.collected_on, to_canonical(r.analyte, r.value, r.unit)) for r in out.results if r.analyte is Analyte.CRP]
        if len(crp) >= 4:
            rises[tr.traits.crp_silent].append(max(c for _, c in crp) / max(min(c for _, c in crp), 0.5))
    assert np.median(rises[False]) > 3 * np.median(rises[True])


def test_albumin_falls_with_activity(v: dict[str, float]) -> None:
    xs, ys = [], []
    for seed in range(20):
        tr, vis, out = _labs(v, seed, None)
        by = {r.visit_id: r.value for r in out.results if r.analyte is Analyte.ALBUMIN and r.unit == "g/L"}
        m = lag_filter(tr.a, v["views.tau_alb_days"])
        for p in vis:
            vid = f"P-V{p.index:02d}"
            if vid in by:
                xs.append(m[p.day])
                ys.append(by[vid])
    assert np.corrcoef(xs, ys)[0, 1] < -0.4


def test_haemoglobin_is_slow(v: dict[str, float]) -> None:
    assert v["views.tau_hb_days"] > v["views.tau_alb_days"] > v["views.tau_plt_days"] > v["views.tau_crp_days"]
    step = np.concatenate([np.full(50, 0.8), np.full(150, 0.1)])
    t90 = lambda tau: int(np.argmax(lag_filter(step, tau) < 0.1 + 0.1 * 0.7))  # noqa: E731  (time to cover 90% of the drop)
    assert t90(v["views.tau_hb_days"]) > t90(v["views.tau_crp_days"]) + 40


def test_platelets_rise_with_activity(v: dict[str, float]) -> None:
    hi, lo = [], []
    for seed in range(25):
        tr, vis, out = _labs(v, seed)
        for r in out.results:
            if r.analyte is Analyte.PLATELETS:
                day = (r.collected_on - tr.index_date).days
                (hi if tr.a[day] > 0.5 else lo).append(r.value)
    assert np.mean(hi) > np.mean(lo) + 60


def test_lag_ordering(v: dict[str, float]) -> None:
    assert v["views.tau_crp_days"] < v["views.tau_plt_days"] < v["views.tau_alb_days"] < v["views.tau_hb_days"]
    assert v["views.tau_img_days"] > v["views.tau_alb_days"]  # the image lags the blood markers


def test_albumin_assay_bias_depends_on_level_and_crp(v: dict[str, float]) -> None:
    assert albumin_bcg_bias(v, 30.0, 5.0) > albumin_bcg_bias(v, 42.0, 5.0)  # larger at low albumin
    assert albumin_bcg_bias(v, 38.0, 80.0) > albumin_bcg_bias(v, 38.0, 1.0)  # larger with inflammation
    assert albumin_bcg_bias(v, 42.0, 1.0) == pytest.approx(v["views.albumin_bcg_bias_mean_g_per_l"], abs=0.2)


def test_assay_change_shifts_albumin_only_for_a_method_switch(v: dict[str, float]) -> None:
    shifts = {"albumin_assay": [], "benign": []}
    for seed in range(40):
        for variant in shifts:
            tr, vis, out = _labs(v, seed, LabChangeSpec(variant, 4))  # type: ignore[arg-type]
            _, _, base = _labs(v, seed, None)
            a = {r.visit_id: r.value for r in out.results if r.analyte is Analyte.ALBUMIN and r.unit == "g/L"}
            b = {r.visit_id: r.value for r in base.results if r.analyte is Analyte.ALBUMIN and r.unit == "g/L"}
            post = [a[k] - b[k] for k in a if k in b and int(k[-2:]) >= 4]
            if post:
                shifts[variant].append(float(np.mean(post)))
    assert np.mean(np.abs(shifts["albumin_assay"])) > 2.0
    assert np.mean(np.abs(shifts["benign"])) < 0.8


def test_formatting_and_eras(v: dict[str, float]) -> None:
    assert format_lab(v, Analyte.CRP, 0.4, "mg/L") == (1.0, "<")
    assert format_lab(v, Analyte.CRP, 24.6, "mg/L") == (25.0, "=")
    assert format_lab(v, Analyte.CRP, 4.26, "mg/dL") == (0.43, "=")
    eras = build_eras(v, np.random.default_rng(0), LabChangeSpec("crp_unit_slip", 3))
    assert (
        [e.lab_id for _, e in eras] == ["LAB-A", "LAB-B"]
        and eras[1][1].crp_scale == 0.1
        and eras[1][1].units[Analyte.CRP] == "mg/L"
    )
