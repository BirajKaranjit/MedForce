"""Irregular visit schedule and imaging schedule (ledger R-SCH-VISITS, R-SCH-IMAGING)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from m3v.sim.dynamics import Trajectory, Values


@dataclass(frozen=True)
class VisitPlan:
    """One clinic visit. ``mre_day``/``mre_report_day`` are set when a scan accompanies it."""

    index: int
    day: int
    kind: str
    mre_day: int | None = None
    mre_report_day: int | None = None

    @property
    def has_mre(self) -> bool:
        return self.mre_day is not None


def plan_visits(v: Values, rng: np.random.Generator, traj: Trajectory) -> list[VisitPlan]:
    """Gamma-distributed visit gaps, extra follow-up after flares, and the imaging schedule."""
    horizon = min(int(v["schedule.follow_up_days"]), traj.n_days - 1)
    days: dict[int, str] = {0: "baseline"}
    t = 0.0
    shape, mean = v["schedule.gamma_shape"], v["schedule.mean_gap_days"]
    while True:
        t += max(v["schedule.min_gap_days"], float(rng.gamma(shape, mean / shape)))
        if t > horizon:
            break
        days[int(round(t))] = "scheduled"
    for fday, size in traj.flares:
        if size >= v["schedule.followup_min_flare_size"] and rng.random() < v["schedule.followup_after_flare_prob"]:
            d = fday + int(rng.uniform(v["schedule.followup_delay_min_days"], v["schedule.followup_delay_max_days"]))
            if d <= horizon and all(abs(d - x) >= 14 for x in days):
                days[d] = "flare_followup"
    ordered = sorted(days)
    response_due = traj.traits.start_delay + int(v["schedule.mre_response_check_days"])
    last_mre, response_done = 0, False
    plans: list[VisitPlan] = []
    for i, day in enumerate(ordered):
        scan = i == 0
        if i > 0:
            since = day - last_mre
            if days[day] == "flare_followup" and since >= 30 and rng.random() < v["schedule.mre_after_flare_prob"]:
                scan = True
            elif not response_done and day >= response_due:
                scan, response_done = True, True
            elif since >= v["schedule.mre_long_interval_days"]:
                scan = bool(rng.random() < v["schedule.mre_prob_after_long"])
            elif since >= v["schedule.mre_min_interval_days"]:
                scan = bool(rng.random() < v["schedule.mre_prob_after_min"])
        mre_day = mre_report = None
        if scan:
            mre_day = max(0, day - int(rng.integers(0, int(v["schedule.mre_lead_days_max"]) + 1)))
            mre_report = mre_day + int(rng.integers(1, int(v["schedule.mre_report_delay_days_max"]) + 1))
            last_mre = day
        plans.append(VisitPlan(i, day, days[day], mre_day, mre_report))
    return plans
