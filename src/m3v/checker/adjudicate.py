"""Fault-versus-change adjudication (design section 7.1, item 3).

Signatures, all from leave-one-view-out predictives (the dropped view is predicted from the
others, the dynamics and its own observation delay):

* lag      -- the observation is materially better explained when its delay is modelled (the lagged
              and unlagged predictions differ and the observation sits nearer the lagged one): a genuine
              change that this view has not caught up with.
* lab fault -- a step in one analyte's residual at a change of laboratory, others unchanged; or a
              gross single-visit outlier. Patient offsets cancel in the before/after difference.
* image fault -- artefact or wrong-region scores, or measurements inconsistent with everything
              else even after allowing for fibrosis.
* different dimension -- the image departs from an activity-only prediction but agrees once the
              fibrosis its own lumen and dilatation features imply is allowed for.
Otherwise the verdict is ``agree`` or, where evidence is borderline, ``insufficient``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from m3v.checker.config import Thresholds
from m3v.checker.estimator import Fit, Pred, StateEstimator
from m3v.checker.letters import ImageInfo
from m3v.checker.schemas import EvidenceRef, ViewFinding
from m3v.observed.vocab import ViewName

LAB_GROUPS = ("crp", "alb", "hb", "plt")


@dataclass
class LabDetection:
    """Flagged (visit index, group) pairs with their evidence."""

    flagged: dict[tuple[int, str], tuple[float, str]] = field(default_factory=dict)  # -> (confidence, why)
    lagging: dict[tuple[int, str], float] = field(default_factory=dict)  # -> z_nolag
    zs: dict[tuple[int, str], float] = field(default_factory=dict)


def _use(p: Pred | None, censored: bool) -> Pred | None:
    if p is None:
        return None
    return p if not censored or p.x - p.mean < 0 else None  # censored values are upper bounds


def detect_lab_faults(
    est: StateEstimator,
    loo: dict[str, Fit],
    lab_ids: list[str | None],
    censored: dict[tuple[int, str], bool],
    th: Thresholds,
) -> LabDetection:
    """Find laboratory shifts at lab changes and gross outliers."""
    det = LabDetection()
    k_n = len(lab_ids)
    known = [(k, lid) for k, lid in enumerate(lab_ids) if lid is not None]
    changes = [known[i][0] for i in range(1, len(known)) if known[i][1] != known[i - 1][1]]
    for g in LAB_GROUPS:
        preds = {k: _use(est.predictive(loo[g], k, g), censored.get((k, g), False)) for k in range(k_n)}
        for k, p in preds.items():
            if p is not None:
                det.zs[(k, g)] = p.z
        for c in changes:
            end = next((c2 for c2 in changes if c2 > c), k_n)
            before = [p for k, p in preds.items() if k < c and p is not None]
            after = [(k, p) for k, p in preds.items() if c <= k < end and p is not None]
            if not before or not after:
                continue
            rb = [p.x - p.mean for p in before]
            ra = [p.x - p.mean for _, p in after]
            s_pred = math.sqrt(sum(p.sd**2 for p in before) / len(before) / 2 + sum(p.sd**2 for _, p in after) / len(after) / 2)
            mb, ma = sum(rb) / len(rb), sum(ra) / len(ra)
            dof = len(rb) + len(ra) - 2
            s_emp = math.sqrt((sum((x - mb) ** 2 for x in rb) + sum((x - ma) ** 2 for x in ra)) / dof) if dof >= 3 else s_pred
            s_eff = min(s_pred, max(s_emp, th.step_sd_floor * s_pred))  # patient offsets cancel; use own residual spread
            se = s_eff * math.sqrt(1 / len(ra) + 1 / len(rb))
            d = sum(ra) / len(ra) - sum(rb) / len(rb)
            z = d / se
            if abs(z) >= th.z_step_lab:
                conf = min(0.95, 0.6 + 0.1 * (abs(z) - th.z_step_lab))
                for k, _ in after:
                    det.flagged[(k, g)] = (
                        conf,
                        f"{g} residual steps by {d:+.2f} (z={z:+.1f}) at the change of laboratory; before: {len(rb)} visits, after: {len(ra)}",
                    )
        for k, p in preds.items():
            if p is None or (k, g) in det.flagged:
                continue
            if abs(p.z) >= th.z_outlier_lab and abs(p.z_nolag) >= th.z_outlier_lab:
                det.flagged[(k, g)] = (
                    0.6,
                    f"{g} is a gross outlier (z={p.z:+.1f}) against the other views",
                )
            elif abs(p.z_nolag) >= th.z_lag and abs(p.z) < th.z_lag:
                det.lagging[(k, g)] = p.z_nolag
    return det


@dataclass(frozen=True)
class ImageVerdict:
    finding: ViewFinding
    z_lag: float | None
    kind: str  # ok | fault | lagging | different_dimension | insufficient


def classify_image(est: StateEstimator, loo_img: Fit, k: int, info: ImageInfo, fhat_full: float, th: Thresholds) -> ImageVerdict:
    """Classify one image against the other views (see module docstring)."""
    sid = info.study.image_id
    ev = EvidenceRef(view=ViewName.IMAGE, source_id=sid, observed_on=info.study.acquired_on)
    if not info.reliable:
        return ImageVerdict(
            ViewFinding(
                view=ViewName.IMAGE,
                status="fault",
                confidence=0.85,
                evidence=(ev,),
                rationale=f"image quality check failed: {info.flag}",
                next_observation="repeat the scan or confirm the anatomical region",
            ),
            None,
            "fault",
        )
    pw = est.predictive(loo_img, k, "wall", fhat_override=fhat_full)
    po = est.predictive(loo_img, k, "oedema", fhat_override=fhat_full)
    pw0 = est.predictive(loo_img, k, "wall", fhat_override=0.0)
    if pw is None or po is None or pw0 is None:
        return ImageVerdict(
            ViewFinding(
                view=ViewName.IMAGE,
                status="insufficient",
                confidence=0.3,
                evidence=(ev,),
                rationale="no image measurements",
            ),
            None,
            "insufficient",
        )
    z_lag = max(abs(pw.z), abs(po.z))
    z_nolag = max(abs(pw.z_nolag), abs(po.z_nolag))
    z_f0 = max(abs(pw0.z), abs(po.z))
    note = f"z_lag={z_lag:.1f}, z_nolag={z_nolag:.1f}, z_if_no_fibrosis={z_f0:.1f}, fibrosis estimate={fhat_full:.2f}"
    if z_lag >= th.z_image:
        conf = min(0.95, 0.6 + 0.1 * (z_lag - th.z_image))
        return ImageVerdict(
            ViewFinding(
                view=ViewName.IMAGE,
                status="fault",
                confidence=conf,
                evidence=(ev,),
                rationale=f"image disagrees with the other views even allowing for observation delay and fibrosis ({note})",
                next_observation="repeat or re-read the scan",
            ),
            z_lag,
            "fault",
        )
    if fhat_full >= th.f_dimension and z_f0 >= th.z_image:
        return ImageVerdict(
            ViewFinding(
                view=ViewName.IMAGE,
                status="different_dimension",
                confidence=0.7,
                evidence=(ev,),
                rationale=f"image shows structural change (fibrosis) that the blood markers cannot see; consistent once fibrosis is allowed for ({note})",
            ),
            z_lag,
            "different_dimension",
        )

    def lag_explains(pr: Pred) -> bool:
        separation = abs(pr.mean - pr.mean_nolag) / pr.sd
        gain = abs(pr.x - pr.mean_nolag) - abs(pr.x - pr.mean)
        return separation >= th.lag_sep and gain >= th.lag_gain * pr.sd

    if lag_explains(pw) or lag_explains(po):
        return ImageVerdict(
            ViewFinding(
                view=ViewName.IMAGE,
                status="lagging",
                confidence=0.7,
                evidence=(ev,),
                rationale=f"image reflects an earlier disease state; consistent once observation delay is modelled ({note})",
                next_observation="repeat the scan in about 3 months to confirm it has caught up",
            ),
            z_lag,
            "lagging",
        )
    if z_lag >= th.z_low:
        return ImageVerdict(
            ViewFinding(
                view=ViewName.IMAGE,
                status="insufficient",
                confidence=0.4,
                evidence=(ev,),
                rationale=f"borderline disagreement, not enough evidence to call a fault ({note})",
                next_observation="repeat blood markers or re-read the scan",
            ),
            z_lag,
            "insufficient",
        )
    return ImageVerdict(
        ViewFinding(
            view=ViewName.IMAGE,
            status="ok",
            confidence=0.8,
            evidence=(ev,),
            rationale=f"image consistent with the other views ({note})",
        ),
        z_lag,
        "ok",
    )
