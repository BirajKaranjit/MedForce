"""Checker entry points.

The checker receives only observations: an :class:`ObservedBundle` and (optionally) the PNG
bytes of its images, plus configuration. Stages: measure images -> build observation sets ->
leave-one-view-out fits -> laboratory fault detection -> final smoother on cleaned data ->
sentence audit -> per-visit adjudication with agreement scores.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

from m3v.checker.adjudicate import LAB_GROUPS, classify_image, detect_lab_faults
from m3v.checker.audit.splitter import split_sentences
from m3v.checker.config import Thresholds, load_model, load_thresholds, thresholds_digest
from m3v.checker.estimator import A_GRID, F_GRID, GROUPS, Fit, ObsSet, StateEstimator
from m3v.checker.image_features import measure_image
from m3v.checker.letters import (
    ClaimResult,
    ImageInfo,
    claims_for_schema,
    combine,
    extract,
    verify_imaging,
    verify_lab,
    verify_status,
)
from m3v.checker.schemas import (
    Agreement,
    CheckerOutput,
    EvidenceRef,
    SentenceAudit,
    SentenceStatus,
    StateEstimate,
    Verdict,
    ViewFinding,
    VisitAdjudication,
)
from m3v.observed.io import load_observed_dir
from m3v.observed.png import decode_png
from m3v.observed.schema import ObservedBundle
from m3v.observed.vocab import Analyte, ViewName, to_canonical

CHECKER_VERSION = "1.0.0"
_GROUP_OF = {
    Analyte.CRP: "crp",
    Analyte.ALBUMIN: "alb",
    Analyte.HEMOGLOBIN: "hb",
    Analyte.PLATELETS: "plt",
}


def repo_configs() -> Path:
    """Directory holding checker configs (repository ``configs/``)."""
    return Path(__file__).resolve().parents[3] / "configs"


def sentence_id(letter_id: str, index: int) -> str:
    """Stable sentence identifier: ``<letter_id>-S<index:03d>``."""
    return f"{letter_id}-S{index:03d}"


def _measure(bundle: ObservedBundle, images: Mapping[str, bytes] | None, th: Thresholds) -> dict[str, ImageInfo]:
    infos: dict[str, ImageInfo] = {}
    for st in bundle.images:
        raw = None if images is None else images.get(st.filename)
        if raw is None:
            from m3v.checker.image_features import ImageMeasures

            infos[st.image_id] = ImageInfo(st, ImageMeasures(0, 0, 0, 0, 0, 0, 0, 0, 1.0, False), False, "image data missing")
            continue
        try:
            arr = decode_png(raw)
        except (ValueError, OSError) as exc:
            from m3v.checker.image_features import ImageMeasures

            infos[st.image_id] = ImageInfo(
                st,
                ImageMeasures(0, 0, 0, 0, 0, 0, 0, 0, 1.0, False),
                False,
                f"image unreadable ({exc})",
            )
            continue
        if arr.shape[0] < 48 or arr.shape[1] < 64:
            from m3v.checker.image_features import ImageMeasures

            infos[st.image_id] = ImageInfo(
                st,
                ImageMeasures(0, 0, 0, 0, 0, 0, 0, 0, 1.0, False),
                False,
                "image too small to measure",
            )
            continue
        m = measure_image(arr, st.pixel_spacing_mm)
        why = []
        if not m.bowel_found:
            why.append("bowel not identifiable (severe artefact)")
        if m.ghost_corr >= th.ghost_corr:
            why.append("ghosting artefact")
        if m.banding_std >= th.banding_std:
            why.append("banding artefact")
        if m.bowel_found and m.dropout_gap >= th.dropout_gap:
            why.append("signal dropout")
        if m.bowel_found and m.colon_amp_mm >= th.colon_amp_mm and m.mean_lumen_mm >= th.colon_mean_lumen_mm:
            why.append("wrong anatomical region (haustral pattern, not terminal ileum)")
        infos[st.image_id] = ImageInfo(st, m, not why, "; ".join(why))
    return infos


def _obs_sets(
    bundle: ObservedBundle, infos: dict[str, ImageInfo], excluded: set[tuple[int, str]]
) -> tuple[list[ObsSet], list[str | None], dict[tuple[int, str], bool]]:
    first = bundle.visits[0].visit_date
    index = {v.visit_id: k for k, v in enumerate(bundle.visits)}
    vals: list[dict[str, Any]] = [dict() for _ in bundle.visits]
    lab_ids: list[str | None] = [None] * len(bundle.visits)
    censored: dict[tuple[int, str], bool] = {}
    for r in bundle.labs:
        k, g = index[r.visit_id], _GROUP_OF[r.analyte]
        lab_ids[k] = r.lab_id
        if (k, g) in excluded:
            continue
        canon = to_canonical(r.analyte, r.value, r.unit)
        vals[k][g] = (canon, r.qualifier) if g == "crp" else canon
        censored[(k, g)] = r.qualifier == "<"
    for st in bundle.images:
        k = index[st.visit_id]
        info = infos[st.image_id]
        if info.reliable and (k, "img") not in excluded:
            m = info.measures
            vals[k]["img"] = (m.wall_mm, m.oedema, m.lumen_min_mm, m.upstream_mm)
    obs = [
        ObsSet(
            day=(v.visit_date - first).days,
            crp=vals[k].get("crp"),
            alb=vals[k].get("alb"),
            hb=vals[k].get("hb"),
            plt=vals[k].get("plt"),
            img=vals[k].get("img"),
        )
        for k, v in enumerate(bundle.visits)
    ]
    return obs, lab_ids, censored


def run_checker(
    bundle: ObservedBundle,
    images: Mapping[str, bytes] | None = None,
    model: Mapping[str, float] | None = None,
    thresholds: Thresholds | None = None,
) -> CheckerOutput:
    """Check one patient's observations and return a complete :class:`CheckerOutput`."""
    cfg = repo_configs()
    th = thresholds or load_thresholds(cfg / "checker_thresholds.yaml")
    est = StateEstimator(dict(model) if model is not None else load_model(cfg / "checker_model.yaml"))
    infos = _measure(bundle, images, th)
    index = {v.visit_id: k for k, v in enumerate(bundle.visits)}
    obs0, lab_ids, censored = _obs_sets(bundle, infos, set())
    loo = {g: est.fit(obs0, skip=frozenset({g})) for g in GROUPS}
    full0 = est.fit(obs0)

    # ---- laboratory faults ----
    det = detect_lab_faults(est, loo, lab_ids, censored, th)
    excluded = set(det.flagged)
    obs1, _, _ = _obs_sets(bundle, infos, excluded)
    final = est.fit(obs1)

    # ---- image findings ----
    img_find: dict[int, ViewFinding] = {}
    img_z: dict[int, float | None] = {}
    for st in bundle.images:
        k = index[st.visit_id]
        v = classify_image(est, loo["img"], k, infos[st.image_id], float(full0.fhat[k]), th)
        img_find[k], img_z[k] = v.finding, v.z_lag

    # ---- letter audit ----
    audits: list[SentenceAudit] = []
    claim_stats: dict[int, dict[str, list[int]]] = {}
    info_list = list(infos.values())
    for doc in bundle.letters:
        k = index[doc.visit_id]
        p_rem, p_act = (
            final.prob_a_below(k, th.remission_a),
            1.0 - final.prob_a_below(k, th.active_a),
        )
        stats = claim_stats.setdefault(k, {"lab": [0, 0], "img": [0, 0]})
        for i, span in enumerate(split_sentences(doc.text)):
            sid = sentence_id(doc.letter_id, i)
            ex = extract(span.text)
            results: list[ClaimResult] = []
            for lc in ex.labs:
                r = verify_lab(lc, doc, list(bundle.labs), ex.date, th, ex.date_error)
                results.append(r)
                stats["lab"][1] += 1
                stats["lab"][0] += int(r.status in (SentenceStatus.SUPPORTED, SentenceStatus.TEMPORALLY_STALE))
            for ic in ex.imaging:
                r = verify_imaging(ic, doc, info_list, ex.date, th)
                results.append(r)
                stats["img"][1] += 1
                stats["img"][0] += int(r.status in (SentenceStatus.SUPPORTED, SentenceStatus.TEMPORALLY_STALE))
            for sk in ex.status:
                results.append(verify_status(sk, p_rem, p_act, th))
            status, conf, why = combine(results)
            temporal = "none" if not results else next((r.temporal for r in results if r.temporal != "current"), "current")
            audits.append(
                SentenceAudit(
                    sentence_id=sid,
                    letter_id=doc.letter_id,
                    index=i,
                    char_start=span.start,
                    char_end=span.end,
                    text=span.text,
                    status=status,
                    claims=claims_for_schema(ex, sid),
                    evidence=tuple(e for r in results for e in r.evidence),
                    temporal_relevance=temporal,
                    confidence=round(conf, 3),
                    rationale=why,
                )
            )

    # ---- per-visit adjudication ----
    letter_bad: dict[int, list[SentenceAudit]] = {}
    for a in audits:
        if (
            a.status is SentenceStatus.CONTRADICTED
            and a.confidence >= th.letter_min_conf
            and any(c.kind in ("lab_value", "imaging_finding") for c in a.claims)
        ):
            letter_bad.setdefault(index[next(d.visit_id for d in bundle.letters if d.letter_id == a.letter_id)], []).append(a)
    adjud: list[VisitAdjudication] = []
    states: list[StateEstimate] = []
    for k, visit in enumerate(bundle.visits):
        am, alo, ahi = final.a_summary(k)
        fm, flo, fhi = final.f_summary(k)
        states.append(
            StateEstimate(
                visit_id=visit.visit_id,
                a_mean=am,
                a_lo95=alo,
                a_hi95=ahi,
                f_mean=fm,
                f_lo95=flo,
                f_hi95=fhi,
            )
        )
        findings: list[ViewFinding] = []
        has_labs = lab_ids[k] is not None
        if has_labs:
            fl = [(g, det.flagged[(k, g)]) for g in LAB_GROUPS if (k, g) in det.flagged]
            lag = [g for g in LAB_GROUPS if (k, g) in det.lagging]
            ev = tuple(
                EvidenceRef(view=ViewName.LABS, source_id=r.result_id, observed_on=r.collected_on)
                for r in bundle.labs
                if r.visit_id == visit.visit_id and _GROUP_OF[r.analyte] in {g for g, _ in fl}
            )
            if fl:
                conf = max(c for _, (c, _w) in fl)
                findings.append(
                    ViewFinding(
                        view=ViewName.LABS,
                        status="fault",
                        confidence=conf,
                        evidence=ev,
                        rationale="; ".join(w for _, (_c, w) in fl),
                        next_observation="repeat the flagged marker, ideally a paired split sample on the previous method",
                    )
                )
            elif lag:
                findings.append(
                    ViewFinding(
                        view=ViewName.LABS,
                        status="lagging",
                        confidence=0.6,
                        rationale=f"{', '.join(lag)} reflect an earlier state; consistent once observation delay is modelled",
                    )
                )
            else:
                findings.append(
                    ViewFinding(
                        view=ViewName.LABS,
                        status="ok",
                        confidence=0.7,
                        rationale="blood markers consistent with the other views",
                    )
                )
        if k in img_find:
            findings.append(img_find[k])
        bad = letter_bad.get(k, [])
        if bad:
            findings.append(
                ViewFinding(
                    view=ViewName.LETTER,
                    status="fault",
                    confidence=max(a.confidence for a in bad),
                    evidence=tuple(EvidenceRef(view=ViewName.LETTER, source_id=a.sentence_id) for a in bad),
                    rationale="; ".join(f"{a.sentence_id}: {a.rationale}" for a in bad),
                    next_observation="check the letter against the source results",
                )
            )
        elif any(d.visit_id == visit.visit_id for d in bundle.letters):
            findings.append(
                ViewFinding(
                    view=ViewName.LETTER,
                    status="ok",
                    confidence=0.7,
                    rationale="no contradicted sentence",
                )
            )
        faults = [f for f in findings if f.status == "fault"]
        statuses = {f.status for f in findings}
        zi = img_z.get(k)
        cs = claim_stats.get(k, {"lab": [0, 0], "img": [0, 0]})
        ag_li = None if zi is None else math.exp(-0.5 * zi * zi)
        ag_ll = None if not cs["lab"][1] else cs["lab"][0] / cs["lab"][1]
        ag_il = None if not cs["img"][1] else cs["img"][0] / cs["img"][1]
        parts = [x for x in (ag_li, ag_ll, ag_il) if x is not None]
        agreement = Agreement(
            labs_image=ag_li,
            labs_letter=ag_ll,
            image_letter=ag_il,
            overall=sum(parts) / len(parts) if parts else None,
        )
        if faults:
            top = max(faults, key=lambda f: f.confidence)
            verdict, sv, conf, rat, nxt = (
                Verdict.VIEW_FAULT,
                top.view,
                top.confidence,
                top.rationale,
                top.next_observation,
            )
        elif "lagging" in statuses:
            f = next(x for x in findings if x.status == "lagging")
            verdict, sv, conf, rat, nxt = (
                Verdict.LAGGING_CHANGE,
                f.view,
                f.confidence,
                f.rationale,
                f.next_observation,
            )
        elif "different_dimension" in statuses:
            f = next(x for x in findings if x.status == "different_dimension")
            verdict, sv, conf, rat, nxt = (
                Verdict.DIFFERENT_DIMENSION,
                None,
                f.confidence,
                f.rationale,
                None,
            )
        elif "insufficient" in statuses or not findings or (len(findings) == 1 and findings[0].view is ViewName.LETTER):
            verdict, sv, conf, nxt = (
                Verdict.INSUFFICIENT_EVIDENCE,
                None,
                0.3,
                "obtain a blood panel or imaging at this visit",
            )
            rat = (
                "too little independent evidence to judge agreement"
                if not findings or len(findings) == 1
                else "borderline evidence"
            )
            for f in findings:
                if f.status == "insufficient":
                    rat, nxt = f.rationale, f.next_observation or nxt
        else:
            verdict, sv, conf, rat, nxt = (
                Verdict.AGREE,
                None,
                0.7,
                "the available views agree",
                None,
            )
        adjud.append(
            VisitAdjudication(
                visit_id=visit.visit_id,
                verdict=verdict,
                suspected_view=sv,
                confidence=round(float(conf), 3),
                next_observation=nxt,
                rationale=rat,
                findings=tuple(findings),
                agreement=agreement,
            )
        )
    return CheckerOutput(
        checker_version=CHECKER_VERSION,
        patient_pseudo_id=bundle.patient_pseudo_id,
        input_digest=bundle.digest(),
        thresholds_digest="",
        state=tuple(states),
        adjudications=tuple(adjud),
        sentence_audits=tuple(audits),
        notes=tuple(f"{info.study.image_id}: {info.flag}" for info in infos.values() if not info.reliable),
    )


def check_directory(observed_dir: Path, thresholds: Thresholds | None = None) -> CheckerOutput:
    """Load ``observed_dir`` through the leakage guard and run the checker on it.

    Raises:
        LeakageError: if the directory holds anything beyond permitted observations.
    """
    bundle = load_observed_dir(observed_dir)
    images = {i.filename: (observed_dir / "images" / i.filename).read_bytes() for i in bundle.images}
    out = run_checker(bundle, images, thresholds=thresholds)
    digest = thresholds_digest(repo_configs() / "checker_thresholds.yaml")
    return out.model_copy(update={"thresholds_digest": digest})


__all__ = [
    "CHECKER_VERSION",
    "check_directory",
    "run_checker",
    "sentence_id",
    "A_GRID",
    "F_GRID",
    "date",
    "Fit",
]
