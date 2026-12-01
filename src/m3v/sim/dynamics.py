"""Mechanistic simulator of one patient's hidden state (ADR-002, ledger R-DYN-*).

Daily Euler-Maruyama on irregular clinical history::

    dA = [gamma*(A_max - A) - kappa*eta(t)*E(t)*A - kappa_s*S(t)*A] dt + sigma*dW + flare jumps
    dF = phi*A*(1 - F) dt                      (F never decreases)
    dE = (target - E)/tau dt                   (tau_e rising on drug, tau_w falling)

All randomness comes from an explicit ``numpy.random.Generator``; no global state.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np
from numpy.typing import NDArray

from m3v.domain.state import TreatmentKind

Values = dict[str, float]
FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class Traits:
    """Per-patient hidden traits sampled once."""

    sex: str
    age: int
    kappa: float
    eta0: float
    a_max: float
    a0: float
    f0: float
    crp_silent: bool
    alb_offset: float
    hb_offset: float
    start_delay: int
    loss_onset_day: float


@dataclass(frozen=True)
class TreatmentChange:
    """A dated treatment event (day index since the index date)."""

    day: int
    kind: TreatmentKind


@dataclass
class Trajectory:
    """Daily hidden trajectory plus the clinical history that produced it."""

    patient_key: str
    index_date: date
    traits: Traits
    a: FloatArray
    f: FloatArray
    e: FloatArray
    steroid: FloatArray
    changes: list[TreatmentChange]
    flares: list[tuple[int, float]] = field(default_factory=list)

    @property
    def n_days(self) -> int:
        return int(self.a.shape[0])

    def date_of(self, day: int) -> date:
        return self.index_date + timedelta(days=int(day))

    def current_line(self, day: int) -> str:
        """Treatment line in force on ``day``: none, anti_tnf, or second_line."""
        line = "none"
        for ch in self.changes:
            if ch.day <= day:
                if ch.kind is TreatmentKind.ANTI_TNF_START:
                    line = "anti_tnf"
                elif ch.kind is TreatmentKind.SECOND_LINE_START:
                    line = "second_line"
        return line

    def steroid_active(self, day: int) -> bool:
        return bool(self.steroid[min(day, self.n_days - 1)] > 0.5)


def sample_traits(v: Values, rng: np.random.Generator) -> Traits:
    """Sample inter-patient variation around the preset (ledger R-DYN-ACTIVITY)."""
    kappa = v["dynamics.kappa_per_day"] * math.exp(rng.normal(0.0, v["dynamics.kappa_cv"]))
    eta0 = float(np.clip(rng.normal(v["dynamics.eta_efficacy"], v["dynamics.eta_sd"]), 0.35, 0.95))
    a_max = float(np.clip(rng.normal(v["dynamics.a_max"], v["dynamics.a_max_sd"]), 0.6, 1.0))
    a0 = float(np.clip(rng.normal(v["dynamics.a0_mean"], v["dynamics.a0_sd"]), 0.45, 0.95))
    delay = int(rng.integers(0, int(v["dynamics.start_delay_days_max"]) + 1))
    loss = float(rng.exponential(1.0 / v["dynamics.loss_onset_hazard_per_day"]))
    return Traits(
        sex="F" if rng.random() < 0.5 else "M",
        age=int(rng.integers(19, 59)),
        kappa=kappa,
        eta0=eta0,
        a_max=a_max,
        a0=a0,
        f0=float(rng.uniform(0.0, v["dynamics.f0_max"])),
        crp_silent=bool(rng.random() < v["views.crp_silent_fraction"]),
        alb_offset=float(rng.normal(0.0, v["views.alb_patient_sd"])),
        hb_offset=float(rng.normal(0.0, v["views.hb_patient_sd"])),
        start_delay=delay,
        loss_onset_day=delay + loss,
    )


def simulate(
    v: Values,
    rng: np.random.Generator,
    patient_key: str,
    index_date: date,
    n_days: int,
    forced_flare_days: tuple[int, ...] = (),
    traits: Traits | None = None,
) -> Trajectory:
    """Simulate ``n_days`` of hidden state with treatment, flares and loss of response."""
    tr = traits or sample_traits(v, rng)
    gamma, sigma = v["dynamics.gamma_per_day"], v["dynamics.sigma_a_per_sqrt_day"]
    kappa_s, bridge = v["dynamics.kappa_steroid_per_day"], int(v["dynamics.steroid_bridge_days"])
    tau_e, tau_w, phi = (
        v["dynamics.tau_e_days"],
        v["dynamics.tau_w_days"],
        v["dynamics.phi_fibrosis_per_day"],
    )
    lam0, lam1 = v["dynamics.flare_lambda0_per_day"], v["dynamics.flare_lambda1_per_day"]
    conc, fmean = v["dynamics.flare_size_concentration"], v["dynamics.flare_size_mean"]
    eta_inf, loss_tau = v["dynamics.eta_inf"], v["dynamics.loss_decay_tau_days"]
    thr, persist, min_day = (
        v["dynamics.switch_a_threshold"],
        int(v["dynamics.switch_persist_days"]),
        int(v["dynamics.switch_min_day"]),
    )
    noise = rng.normal(size=n_days)
    flare_u = rng.random(n_days)
    flare_sz = rng.beta(conc * fmean, conc * (1 - fmean), size=n_days)

    a_arr, f_arr, e_arr, s_arr = (np.zeros(n_days) for _ in range(4))
    a, f, e = tr.a0, tr.f0, 0.0
    start = tr.start_delay
    changes = [TreatmentChange(start, TreatmentKind.ANTI_TNF_START),
               TreatmentChange(start, TreatmentKind.STEROID_BRIDGE_START)]  # fmt: skip
    changes.append(TreatmentChange(start + bridge, TreatmentKind.STEROID_BRIDGE_END))
    flares: list[tuple[int, float]] = []
    on_drug, second_line, loss_onset = False, False, tr.loss_onset_day
    eta_base, high_run = tr.eta0, 0
    forced = set(forced_flare_days)
    for t in range(n_days):
        if t == start:
            on_drug = True
        s = 1.0 if on_drug and start <= t < start + bridge else 0.0
        if on_drug:
            e += (1.0 - e) / tau_e
        else:
            e += (0.0 - e) / tau_w
        eta = eta_base
        if t > loss_onset:
            eta = eta_inf + (eta_base - eta_inf) * math.exp(-(t - loss_onset) / loss_tau)
        protect = e * eta / tr.eta0
        lam = lam0 + lam1 * (1.0 - min(1.0, protect))
        if t in forced or flare_u[t] < lam:
            size = fmean if t in forced else float(flare_sz[t])
            a += size * (1.0 - a)
            flares.append((t, size))
        da = gamma * (tr.a_max - a) - tr.kappa * eta * e * a - kappa_s * s * a
        a = min(1.0, max(0.0, a + da + sigma * noise[t]))
        f += phi * a * (1.0 - f)
        a_arr[t], f_arr[t], e_arr[t], s_arr[t] = a, f, e, s
        if on_drug and not second_line and t >= min_day:
            high_run = high_run + 1 if a > thr else 0
            if high_run >= persist:
                second_line = True
                changes.append(TreatmentChange(t, TreatmentKind.ANTI_TNF_STOP))
                changes.append(TreatmentChange(t, TreatmentKind.SECOND_LINE_START))
                eta_base, loss_onset = min(0.95, tr.eta0 * 0.95), math.inf
    changes.sort(key=lambda c: c.day)
    return Trajectory(patient_key, index_date, tr, a_arr, f_arr, e_arr, s_arr, changes, flares)


def lag_filter(series: FloatArray, tau: float) -> FloatArray:
    """First-order lag ``dm/dt = (x - m)/tau`` with ``m(0) = x(0)`` (daily steps)."""
    out = np.empty_like(series)
    m = float(series[0])
    for i, x in enumerate(series):
        m += (float(x) - m) / tau
        out[i] = m
    return out
