"""Delay-aware grid Bayes smoother over inflammatory activity A and fibrosis F (ADR-003).

Why a grid: bounds on [0, 1], log-scale labs, censoring and a CRP-silent mixture break
linear-Gaussian assumptions; a 41-point grid is deterministic and explainable.

Observation delay (explicit): each view sees a first-order-lagged activity. Over the gap since
the previous visit, ``m_v = w_v * A_now + (1 - w_v) * A_prev`` with ``w_v = 1 - exp(-gap/tau_v)``,
so the hidden state of the smoother is the PAIR (A_prev, A_now). The checker's own model
parameters (configs/checker_model.yaml) are deliberately coarser than the generator's.

Leave-one-view-out: ``fit(skip=...)`` drops observation groups; ``predictive`` then gives the
distribution of a dropped observation implied by everything else, with and without the lag.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

GA, GF = 41, 21
A_GRID = np.linspace(0.0, 1.0, GA)
F_GRID = np.linspace(0.0, 1.0, GF)
Arr = NDArray[np.float64]
_ERF = np.vectorize(math.erf)
GROUPS = ("crp", "alb", "hb", "plt", "img")


def _norm_cdf(z: Arr) -> Arr:
    return np.asarray(0.5 * (1.0 + _ERF(z / math.sqrt(2.0))), dtype=np.float64)


def _norm_logpdf(x: float, mean: Arr, sd: float) -> Arr:
    return -0.5 * ((x - mean) / sd) ** 2 - math.log(sd * math.sqrt(2 * math.pi))


@dataclass(frozen=True)
class ObsSet:
    """Observations usable by the smoother at one visit (canonical units)."""

    day: int
    crp: tuple[float, str] | None = None
    alb: float | None = None
    hb: float | None = None
    plt: float | None = None
    img: tuple[float, float, float, float] | None = None  # wall, oedema, lumen_min, upstream


@dataclass(frozen=True)
class Pred:
    """Predictive for one dropped observation: observed value, mean/sd (lagged), mean (unlagged)."""

    x: float
    mean: float
    sd: float
    mean_nolag: float
    sd_nolag: float

    @property
    def z(self) -> float:
        return (self.x - self.mean) / self.sd

    @property
    def z_nolag(self) -> float:
        return (self.x - self.mean_nolag) / self.sd_nolag


@dataclass
class Fit:
    """Result of one smoother run."""

    obs: list[ObsSet]
    gamma: list[Arr]  # pair posteriors (A_prev x A_now) per visit
    marg_a: Arr  # (K, GA)
    f_marg: Arr  # (K, GF)
    fhat: Arr  # (K,)

    def a_summary(self, k: int) -> tuple[float, float, float]:
        return _summ(self.marg_a[k], A_GRID)

    def f_summary(self, k: int) -> tuple[float, float, float]:
        return _summ(self.f_marg[k], F_GRID)

    def prob_a_below(self, k: int, thr: float) -> float:
        return float(self.marg_a[k][A_GRID < thr].sum())


def _summ(p: Arr, grid: Arr) -> tuple[float, float, float]:
    p = p / p.sum()
    cdf = np.cumsum(p)
    lo = float(grid[int(np.searchsorted(cdf, 0.025))])
    hi = float(grid[min(len(grid) - 1, int(np.searchsorted(cdf, 0.975)))])
    mean = float((p * grid).sum())
    return mean, min(lo, mean), max(hi, mean)


class StateEstimator:
    """Grid smoother configured by a flat ``{name: value}`` checker model."""

    def __init__(self, model: dict[str, float]) -> None:
        self.m = {k.split(".", 1)[-1]: v for k, v in model.items()}

    # ---- model pieces -------------------------------------------------------------------
    def _w(self, dt: float | None, tau: float) -> float:
        return 1.0 if dt is None else 1.0 - math.exp(-dt / tau)

    def _m_grid(self, dt: float | None, tau: float, lagged: bool = True) -> Arr:
        w = self._w(dt, tau) if lagged else 1.0
        return w * A_GRID[None, :] + (1.0 - w) * A_GRID[:, None]

    def _transition(self, dt: float) -> Arr:
        m = self.m
        rel = 1.0 - math.exp(-dt / m["trans_tau"])
        mean = A_GRID + (m["trans_mu"] - A_GRID) * rel
        sd = min(m["trans_sd_max"], m["trans_sd_base"] + m["trans_sd_rate"] * math.sqrt(dt / 30.0))
        dens = np.exp(-0.5 * ((A_GRID[None, :] - mean[:, None]) / sd) ** 2)
        dens /= dens.sum(axis=1, keepdims=True)
        return (1 - m["trans_jump_w"]) * dens + m["trans_jump_w"] / GA

    def _mean_sd(self, group: str, mg: Arr, fhat: float) -> tuple[Arr, float]:
        m = self.m
        if group == "alb":
            return m["alb_base"] - m["alb_gain"] * mg, m["alb_sd"]
        if group == "hb":
            return m["hb_base"] - m["hb_gain"] * mg, m["hb_sd"]
        if group == "plt":
            return m["plt_base"] + m["plt_gain"] * mg, m["plt_sd"]
        if group == "wall":
            return m["wall_base"] + m["wall_gain_a"] * mg + m["wall_gain_f"] * fhat, m["wall_sd"]
        if group == "oedema":
            return mg, m["oed_sd"]
        raise KeyError(group)

    def _crp_mean(self, mg: Arr) -> tuple[Arr, Arr]:
        return m_c0(self.m) + self.m["crp_gain"] * mg, m_c0(self.m) + self.m["crp_silent_gain"] * mg

    def _lin_ll(self, x: float, mean: Arr, sd: float) -> Arr:
        e, s = self.m["outlier_eps"], self.m["outlier_scale"]
        return np.log((1 - e) * np.exp(_norm_logpdf(x, mean, sd)) + e * np.exp(_norm_logpdf(x, mean, sd * s)) + 1e-300)

    def _crp_ll(self, value: float, qual: str, mg: Arr) -> Arr:
        m = self.m
        mu1, mus = self._crp_mean(mg)
        ws, sd = m["crp_silent_w"], m["crp_sd"]
        if qual == "<":
            c = math.log(max(value, 1e-3))
            p = (1 - ws) * _norm_cdf((c - mu1) / sd) + ws * _norm_cdf((c - mus) / sd)
            return np.log(p + 1e-12)
        x = math.log(max(value, 0.1))
        main = (1 - ws) * np.exp(_norm_logpdf(x, mu1, sd)) + ws * np.exp(_norm_logpdf(x, mus, sd))
        wide = np.exp(_norm_logpdf(x, mu1, sd * m["outlier_scale"]))
        return np.log((1 - m["outlier_eps"]) * main + m["outlier_eps"] * wide + 1e-300)

    def _obs_ll(self, o: ObsSet, dt: float | None, fhat: float, skip: frozenset[str]) -> Arr:
        m, ll = self.m, np.zeros((GA, GA))
        if o.crp is not None and "crp" not in skip:
            ll += self._crp_ll(o.crp[0], o.crp[1], self._m_grid(dt, m["tau_crp"]))
        for g, val, tau in (
            ("alb", o.alb, m["tau_alb"]),
            ("hb", o.hb, m["tau_hb"]),
            ("plt", o.plt, m["tau_plt"]),
        ):
            if val is not None and g not in skip:
                mean, sd = self._mean_sd(g, self._m_grid(dt, tau), fhat)
                ll += self._lin_ll(val, mean, sd)
        if o.img is not None and "img" not in skip:
            mg = self._m_grid(dt, m["tau_img"])
            for g, val in (("wall", o.img[0]), ("oedema", o.img[1])):
                mean, sd = self._mean_sd(g, mg, fhat)
                ll += self._lin_ll(val, mean, sd)
        return ll

    # ---- chains -------------------------------------------------------------------------
    def _a_chain(self, obs: list[ObsSet], fhat: Arr, skip: frozenset[str]) -> tuple[list[Arr], Arr]:
        k_n = len(obs)
        dts: list[float | None] = [None] + [float(max(1, obs[k].day - obs[k - 1].day)) for k in range(1, k_n)]
        liks = [np.exp(self._obs_ll(obs[k], dts[k], float(fhat[k]), skip) - 0.0) for k in range(k_n)]
        trans: list[Arr] = [np.eye(GA)] + [self._transition(float(max(1, obs[k].day - obs[k - 1].day))) for k in range(1, k_n)]
        alpha: list[Arr] = []
        a0 = liks[0] / (GA * GA)
        alpha.append(a0 / a0.sum())
        for k in range(1, k_n):
            prev = alpha[-1].sum(axis=0)  # distribution of A_{k-1}
            a = prev[:, None] * trans[k] * liks[k]
            alpha.append(a / a.sum())
        beta = [np.ones(GA)] * k_n
        for k in range(k_n - 2, -1, -1):
            b = (trans[k + 1] * liks[k + 1]) @ beta[k + 1]
            beta[k] = b / b.sum()
        gamma = [alpha[k] * beta[k][None, :] for k in range(k_n)]
        gamma = [g / g.sum() for g in gamma]
        marg = np.array([g.sum(axis=0) for g in gamma])
        return gamma, marg

    def _f_chain(self, obs: list[ObsSet], ahat: Arr, skip: frozenset[str]) -> Arr:
        m, k_n = self.m, len(obs)
        prior = np.exp(-F_GRID / m["f_prior_mean"])
        prior /= prior.sum()
        liks = []
        sig = 1.0 / (1.0 + np.exp(-m["up_k"] * (F_GRID - m["up_f0"])))
        for k, o in enumerate(obs):
            ll = np.zeros(GF)
            if o.img is not None and "img" not in skip:
                ll += _norm_logpdf(
                    o.img[2],
                    m["lumen_base"] - m["lumen_gain_f"] * F_GRID - m["lumen_gain_a"] * float(ahat[k]),
                    m["lumen_sd"],
                )
                ll += _norm_logpdf(o.img[3], m["up_base"] + m["up_gain"] * sig, m["up_sd"])
            liks.append(np.exp(ll - ll.max()))
        trans: list[Arr] = [np.eye(GF)]
        for k in range(1, k_n):
            dt = float(max(1, obs[k].day - obs[k - 1].day))
            lam = m["f_inc_per_120d"] * dt / 120.0 + 0.01
            diff = F_GRID[None, :] - F_GRID[:, None]
            t = np.where(diff >= 0, np.exp(-np.clip(diff, 0, None) / lam), 0.0)
            trans.append(t / t.sum(axis=1, keepdims=True))
        alpha = [prior * liks[0]]
        alpha[0] /= alpha[0].sum()
        for k in range(1, k_n):
            a = (alpha[-1] @ trans[k]) * liks[k]
            alpha.append(a / a.sum())
        beta = [np.ones(GF)] * k_n
        for k in range(k_n - 2, -1, -1):
            b = trans[k + 1] @ (liks[k + 1] * beta[k + 1])
            beta[k] = b / b.sum()
        post = np.array([alpha[k] * beta[k] for k in range(k_n)])
        return np.asarray(post / post.sum(axis=1, keepdims=True), dtype=np.float64)

    def fit(self, obs: list[ObsSet], skip: frozenset[str] = frozenset()) -> Fit:
        """Run the smoother (two A/F passes) with the given observation groups dropped."""
        k_n = len(obs)
        fhat, ahat = np.full(k_n, self.m["f_prior_mean"]), np.full(k_n, 0.3)
        gamma: list[Arr] = []
        marg = np.zeros((k_n, GA))
        f_marg = np.zeros((k_n, GF))
        for _ in range(2):
            gamma, marg = self._a_chain(obs, fhat, skip)
            ahat = marg @ A_GRID
            f_marg = self._f_chain(obs, ahat, skip)
            fhat = f_marg @ F_GRID
        return Fit(obs, gamma, marg, f_marg, fhat)

    def predictive(self, fit: Fit, k: int, group: str, fhat_override: float | None = None) -> Pred | None:
        """Predictive of observation ``group`` at visit ``k`` under ``fit`` (which excluded it).

        Groups: crp (log scale), alb, hb, plt, wall, oedema. ``None`` if not observed/censored.
        """
        o, m = fit.obs[k], self.m
        dt = None if k == 0 else float(max(1, o.day - fit.obs[k - 1].day))
        fh = float(fit.fhat[k]) if fhat_override is None else fhat_override
        gamma = fit.gamma[k]
        if group == "crp":
            if o.crp is None:
                return None  # censored values are returned too; callers treat them as upper bounds
            x = math.log(max(o.crp[0], 0.1))
            ws, sd = m["crp_silent_w"], m["crp_sd"]
            out = []
            for lagged in (True, False):
                mu1, mus = self._crp_mean(self._m_grid(dt, m["tau_crp"], lagged))
                mu = (1 - ws) * mu1 + ws * mus
                e = float((gamma * mu).sum())
                var = float((gamma * (sd**2 + (1 - ws) * mu1**2 + ws * mus**2)).sum()) - e**2
                out.append((e, math.sqrt(max(var, 1e-6))))
            return Pred(x, out[0][0], out[0][1], out[1][0], out[1][1])
        val, tau = {
            "alb": (o.alb, m["tau_alb"]), "hb": (o.hb, m["tau_hb"]), "plt": (o.plt, m["tau_plt"]),
            "wall": (None if o.img is None else o.img[0], m["tau_img"]),
            "oedema": (None if o.img is None else o.img[1], m["tau_img"]),
        }[group]  # fmt: skip
        if val is None:
            return None
        out = []
        for lagged in (True, False):
            mean, sd = self._mean_sd(group, self._m_grid(dt, tau, lagged), fh)
            e = float((gamma * mean).sum())
            var = float((gamma * (sd**2 + mean**2)).sum()) - e**2
            out.append((e, math.sqrt(max(var, 1e-6))))
        return Pred(float(val), out[0][0], out[0][1], out[1][0], out[1][1])


def m_c0(m: dict[str, float]) -> float:
    """Natural log of the CRP baseline."""
    return math.log(m["crp_baseline"])
