"""Generate one patient end to end: hidden state -> three views -> faults -> letters.

Pipeline (design section 8.4), keyed by patient_id and visit_id::

    simulate state -> visit schedule -> lab view (lab-shift fault applied) -> image view
    (artefact / wrong-region applied) -> visit context (what the clinician holds on the letter
    date) -> letter-number fault planted in the context -> renderer -> observed bundle

Independent random streams are derived per purpose and per index, so changing the fault
profile never changes the underlying patient or measurement noise.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

import numpy as np

from m3v.faults.manifest import FaultEvent, FaultManifest, FaultType, Quirk
from m3v.generate.fault_profile import FaultProfile
from m3v.observed.png import encode_png
from m3v.observed.schema import ImageStudy, LabResult, LetterDoc, ObservedBundle, Visit
from m3v.observed.vocab import Analyte, ViewName, to_canonical
from m3v.sim.dynamics import Trajectory, Values, lag_filter, simulate
from m3v.sim.schedule import VisitPlan, plan_visits
from m3v.views.image.render import ArtefactSpec, ImageSpec, render_image, spec_from_state
from m3v.views.labs.labs import LabChangeSpec, LabOutput, albumin_bcg_bias, generate_labs
from m3v.views.letters.context import (
    CarriedFact,
    ContextTruth,
    FactTruth,
    ImagingFact,
    LabFact,
    RenderContext,
    StyleProfile,
)
from m3v.views.letters.template import RenderedLetter, SentenceTruth, render_template

SURNAMES = ["Hargreaves", "Nowak", "Abara", "Lindgren", "Costa", "Farouk", "Whitlock", "Tanaka",
            "Delgado", "Okonkwo", "Reiter", "Mahmoud", "Sorensen", "Quintero", "Baptiste", "Ivanov"]  # fmt: skip
CLINICIANS = [
    StyleProfile(clinician_id="Aldridge", date_format="dmy_text", abbreviate=True, unit_style="slash"),
    StyleProfile(clinician_id="Bianchi", date_format="dmy_slash", abbreviate=False, unit_style="lower"),
    StyleProfile(clinician_id="Karlsen", date_format="iso", abbreviate=True, unit_style="words"),
    StyleProfile(clinician_id="Mensah", date_format="ordinal", abbreviate=False, unit_style="slash"),
    StyleProfile(clinician_id="Varga", date_format="dmy_short", abbreviate=True, unit_style="lower"),
]
STALE_DAYS = 60


def sub_rng(root: int, index: int, *tag: int) -> np.random.Generator:
    """Independent generator for (root seed, patient index, purpose tags)."""
    return np.random.default_rng(np.random.SeedSequence([root, index, *tag]))


def decimals_for(analyte: Analyte, unit: str, value: float, qualifier: str) -> int:
    if analyte is Analyte.CRP:
        if unit == "mg/dL":
            return 1 if qualifier == "<" else 2
        return 0 if (qualifier == "<" or value >= 10) else 1
    if analyte is Analyte.PLATELETS:
        return 0
    return 1 if unit == "g/dL" else 0


@dataclass
class GeneratedPatient:
    """Everything produced for one patient (observed and hidden parts kept apart)."""

    patient_id: str
    traj: Trajectory
    visits: list[VisitPlan]
    visit_ids: list[str]
    lab: LabOutput
    labs: tuple[LabResult, ...]
    images: tuple[ImageStudy, ...]
    png: dict[str, bytes]
    contexts: list[RenderContext]
    context_truth: list[ContextTruth]
    letters_t: tuple[LetterDoc, ...]
    sentence_truth_t: dict[str, tuple[SentenceTruth, ...]]
    manifest: FaultManifest
    image_specs: dict[str, ImageSpec] = field(default_factory=dict)

    def bundle(self, letters: tuple[LetterDoc, ...] | None = None) -> ObservedBundle:
        """Observed bundle with the given letters (default: template renderings)."""
        return ObservedBundle(
            patient_pseudo_id=self.patient_id,
            visits=tuple(
                Visit(visit_id=vid, visit_date=self.traj.date_of(p.day))
                for vid, p in zip(self.visit_ids, self.visits, strict=True)
            ),
            labs=self.labs,
            images=self.images,
            letters=self.letters_t if letters is None else letters,
        )


def mutate_value(
    rng: np.random.Generator,
    value: float,
    decimals: int,
    kinds: dict[str, float],
    prop_range: tuple[float, float],
) -> tuple[Literal["digit_swap", "decimal_shift", "proportional"], float]:
    """Plant an LLM-style numeric error in ``value`` (digit swap, decimal shift, or proportional)."""
    names = list(kinds)
    probs = np.array([kinds[k] for k in names], dtype=float)
    kind = str(names[int(rng.choice(len(names), p=probs / probs.sum()))])
    for _ in range(3):
        shown = value
        if kind == "digit_swap":
            digits = f"{value:.{decimals}f}".replace(".", "")
            spots = [i for i in range(len(digits) - 1) if digits[i] != digits[i + 1]]
            if spots:
                i = spots[int(rng.integers(0, len(spots)))]
                digits = digits[:i] + digits[i + 1] + digits[i] + digits[i + 2 :]
                text = digits if decimals == 0 else digits[:-decimals] + "." + digits[-decimals:]
                shown = float(text)
            else:
                kind = "decimal_shift"
        if kind == "decimal_shift":
            shown = value * 10.0 if rng.random() < 0.5 else value / 10.0
        elif kind == "proportional":
            u = float(rng.uniform(*prop_range))
            shown = value * (1 + u if rng.random() < 0.5 else 1 - u)
        shown = round(shown, decimals)
        if shown > 0 and abs(shown - value) >= max(0.05 * value, 10**-decimals):
            return kind, shown  # type: ignore[return-value]
        kind = "proportional"
    return "proportional", round(value * 1.4, decimals)


def _imaging_fact(
    v: Values,
    spec: ImageSpec,
    fault: ArtefactSpec | str | None,
    rng: np.random.Generator,
    fact_id: str,
    acquired: date,
) -> ImagingFact:
    wn = v["views.wall_normal_mm"]
    wall, oed = spec.wall_mm + float(rng.normal(0, 0.5)), spec.oedema
    ulcers, stricture, dil = spec.ulcers > 0, spec.lumen_min_mm <= 9.0, spec.upstream_mm >= 16.0
    misread = fault == "wrong_region" or (
        isinstance(fault, ArtefactSpec) and fault.kind == "dropout" and fault.severity >= v["views.imaging_misread_severity"]
    )
    if misread:
        wall, oed, ulcers = wn + float(rng.normal(0, 0.4)), 0.0, False
        if fault == "wrong_region":
            stricture = dil = False
    wall_r = max(1.0, float(round(wall)))
    return ImagingFact(
        fact_id=fact_id,
        acquired_on=acquired,
        wall_mm=wall_r,
        active=bool(oed >= 0.45 and wall_r >= 5),
        oedema="none" if oed < 0.3 else ("mild" if oed < 0.55 else "marked"),
        ulcers=ulcers,
        stricture=stricture,
        dilatation=dil,
    )


def _opinion(
    crp: float | None, alb: float | None, img: ImagingFact | None
) -> Literal["pleased", "concerned", "flare_suspected", "stable", "stricture_concern"]:
    if img is not None and img.stricture and (crp is None or crp < 8):
        return "stricture_concern"
    if crp is not None and crp >= 20:
        return "flare_suspected"
    if crp is not None and crp >= 8:
        return "concerned"
    if crp is not None and crp < 5 and (alb is None or alb >= 36):
        return "pleased"
    return "stable"


def generate_patient(
    v: Values,
    profile: FaultProfile,
    root_seed: int,
    index: int,
    patient_id: str,
    index_date: date | None = None,
) -> GeneratedPatient:
    """Generate one patient deterministically from ``(root_seed, index)`` and a fault profile."""
    n_days = int(v["schedule.follow_up_days"]) + 60
    idx_date = index_date or date(2022, 1, 3) + timedelta(days=int(sub_rng(root_seed, index, 0).integers(0, 300)))
    traj = simulate(v, sub_rng(root_seed, index, 1), patient_id, idx_date, n_days, profile.forced_flare_days)
    visits = plan_visits(v, sub_rng(root_seed, index, 2), traj)
    vids = [f"{patient_id}-V{p.index:02d}" for p in visits]
    frng = sub_rng(root_seed, index, 5)

    # ---- fault plan: laboratory change (one per patient at most) ----
    forced_lab = next((f for f in profile.forced if f.type == "lab_change"), None)
    change: LabChangeSpec | None = None
    cfg = profile.lab_change
    names = list(cfg.weights)
    probs = np.array([cfg.weights[k] for k in names], dtype=float)
    variant = str(names[int(frng.choice(len(names), p=probs / probs.sum()))])
    lo_v, hi_v = cfg.earliest_visit, len(visits) - 1 - cfg.min_visits_after
    pick = int(frng.integers(lo_v, hi_v + 1)) if hi_v >= lo_v else -1
    sign = 1.0 if frng.random() < 0.5 else -1.0
    magnitude = sign * float(frng.uniform(*cfg.hb_offset_range))
    if forced_lab is not None:
        variant, pick, magnitude = (
            forced_lab.variant or "albumin_assay",
            min(forced_lab.visit_index, len(visits) - 2),
            forced_lab.magnitude or magnitude,
        )
    if variant != "none" and pick >= 1:
        change = LabChangeSpec(variant, pick, magnitude)  # type: ignore[arg-type]
    lab = generate_labs(
        v,
        sub_rng(root_seed, index, 3),
        traj,
        visits,
        patient_id,
        change,
        sub_rng(root_seed, index, 4),
    )

    # ---- image view ----
    m_img = lag_filter(traj.a, v["views.tau_img_days"])
    images: list[ImageStudy] = []
    png: dict[str, bytes] = {}
    img_facts: dict[int, ImagingFact] = {}
    img_specs: dict[str, ImageSpec] = {}
    faults: list[FaultEvent] = []
    quirks: list[Quirk] = []
    forced_img = {f.visit_index: f for f in profile.forced if f.type in ("image_artefact", "image_wrong_region")}
    for p in visits:
        if p.mre_day is None:
            continue
        drng = sub_rng(root_seed, index, 6, p.index)
        clean = spec_from_state(v, float(m_img[p.mre_day]), float(traj.f[p.mre_day]))
        fault_kind: ArtefactSpec | str | None = None
        hit = drng.random() < profile.image.per_image_prob
        wrong = drng.random() < profile.image.wrong_region_fraction
        names_a = list(profile.image.artefact_weights)
        pa = np.array([profile.image.artefact_weights[k] for k in names_a], dtype=float)
        akind = str(names_a[int(drng.choice(len(names_a), p=pa / pa.sum()))])
        sev = float(drng.uniform(*profile.image.severity_range))
        if p.index in forced_img:
            hit, wrong = True, forced_img[p.index].type == "image_wrong_region"
        if hit:
            fault_kind = "wrong_region" if wrong else ArtefactSpec(akind, sev)  # type: ignore[arg-type]
        spec = ImageSpec(clean.wall_mm, clean.lumen_min_mm, clean.upstream_mm, clean.oedema, clean.ulcers,
                         "colon" if fault_kind == "wrong_region" else "ileum",
                         fault_kind if isinstance(fault_kind, ArtefactSpec) else None)  # fmt: skip
        fname = f"{vids[p.index]}-mre.png"
        png[fname] = encode_png(render_image(spec, v, sub_rng(root_seed, index, 10, p.index)))
        images.append(
            ImageStudy(
                image_id=f"{vids[p.index]}-mre",
                visit_id=vids[p.index],
                acquired_on=traj.date_of(p.mre_day),
                filename=fname,
                sequence_label="schematic-T2-coronal",
                pixel_spacing_mm=v["views.pixel_spacing_mm"],
                width_px=192,
                height_px=96,
            )
        )
        img_specs[fname] = spec
        img_facts[p.index] = _imaging_fact(v, clean, fault_kind, drng, f"{vids[p.index]}-img", traj.date_of(p.mre_day))
        if fault_kind is not None:
            ftype = FaultType.IMAGE_WRONG_REGION if fault_kind == "wrong_region" else FaultType.IMAGE_ARTEFACT
            faults.append(
                FaultEvent(
                    fault_id=f"{patient_id}-F{len(faults):02d}",
                    fault_type=ftype,
                    patient_id=patient_id,
                    view=ViewName.IMAGE,
                    active_visit_ids=(vids[p.index],),
                    severity=fault_kind.severity if isinstance(fault_kind, ArtefactSpec) else 1.0,
                    parameters={"kind": fault_kind.kind if isinstance(fault_kind, ArtefactSpec) else "wrong_region"},
                )
            )

    # ---- lab fault / quirk records ----
    lab_visits = sorted({r.visit_id for r in lab.results}, key=vids.index)
    if change is not None:
        after = [vid for vid in lab_visits if vids.index(vid) >= change.visit_index]
        if change.variant == "benign":
            quirks.append(Quirk(kind="benign_lab_change", visit_ids=tuple(after)))
        elif after:
            sev = {
                "albumin_assay": albumin_bcg_bias(v, 38.0, 5.0),
                "hb_calibration": abs(change.magnitude),
                "crp_unit_slip": 0.9,
            }[change.variant]
            faults.append(
                FaultEvent(
                    fault_id=f"{patient_id}-F{len(faults):02d}",
                    fault_type=FaultType.LAB_SHIFT,
                    patient_id=patient_id,
                    view=ViewName.LABS,
                    active_visit_ids=tuple(after),
                    severity=float(sev),
                    parameters={"variant": change.variant, "lab_from": "LAB-A", "lab_to": "LAB-B"},
                )
            )
    if traj.traits.crp_silent:
        quirks.append(Quirk(kind="crp_silent_patient", visit_ids=tuple(lab_visits)))
    noncanon = sorted({r.visit_id for r in lab.results if r.unit in ("mg/dL", "g/dL")}, key=vids.index)
    if noncanon:
        quirks.append(Quirk(kind="noncanonical_unit", visit_ids=tuple(noncanon)))

    # ---- contexts and letters ----
    primary = CLINICIANS[int(sub_rng(root_seed, index, 7, 999).integers(0, len(CLINICIANS)))]
    title: Literal["Mr", "Ms"] = "Mr" if traj.traits.sex == "M" else "Ms"
    surname = SURNAMES[int(sub_rng(root_seed, index, 7, 998).integers(0, len(SURNAMES)))]
    cited_labs: set[str] = set()
    cited_img: set[int] = set()
    hist_img: list[ImagingFact] = []
    hist_crp: list[LabFact] = []
    contexts: list[RenderContext] = []
    ctx_truth: list[ContextTruth] = []
    letters: list[LetterDoc] = []
    strut: dict[str, tuple[SentenceTruth, ...]] = {}
    forced_letter = {f.visit_index for f in profile.forced if f.type == "letter_number_error"}
    by_visit_results: dict[str, list[LabResult]] = {}
    for r in lab.results:
        by_visit_results.setdefault(r.visit_id, []).append(r)
    prev_line = "none"
    for p in visits:
        crng = sub_rng(root_seed, index, 7, p.index)
        vdate, vid = traj.date_of(p.day), vids[p.index]
        facts: list[LabFact] = []
        for r in lab.results:
            if r.result_id in cited_labs or vids.index(r.visit_id) > p.index or r.reported_on > vdate:
                continue
            cited_labs.add(r.result_id)
            facts.append(
                LabFact(
                    fact_id=r.result_id,
                    analyte=r.analyte,
                    value=r.value,
                    qualifier=r.qualifier,
                    unit=r.unit,
                    collected_on=r.collected_on,
                    decimals=decimals_for(r.analyte, r.unit, r.value, r.qualifier),
                )
            )
        own = by_visit_results.get(vid, [])
        pending = any(r.reported_on > vdate for r in own)
        present = {r.analyte for r in own}
        missing = tuple(a for a in Analyte if own and a not in present and crng.random() < 0.6)
        new_img = [
            (k, im)
            for k, im in img_facts.items()
            if k <= p.index and k not in cited_img and traj.date_of(visits[k].mre_report_day or 0) <= vdate
        ]
        cur_img: ImagingFact | None = None
        if new_img:
            cited_img.update(k for k, _ in new_img)
            cur_img = new_img[-1][1]
        img_pending = p.mre_day is not None and p.index not in cited_img and (p.mre_report_day or 0) > p.day
        # clinician's reading from TRUE shown facts (before any planted transcription error)
        canon = {f.analyte: to_canonical(f.analyte, f.value, f.unit) for f in facts}
        opinion = _opinion(canon.get(Analyte.CRP), canon.get(Analyte.ALBUMIN), cur_img)
        # carried-forward finding
        carried: list[CarriedFact] = []
        stale: list[str] = []
        if p.index > 0 and crng.random() < v["views.carry_forward_prob"] and (hist_img or hist_crp):
            use_img = bool(hist_img) and (not hist_crp or crng.random() < 0.5)
            undated = crng.random() < v["views.carry_undated_prob"]
            how: Literal["dated", "undated"] = "undated" if undated else "dated"
            if use_img:
                im = hist_img[-1]
                cf = CarriedFact(
                    fact_id=f"{vid}-cf",
                    kind="imaging",
                    imaging=im,
                    original_date=im.acquired_on,
                    present_as=how,
                )
                is_stale = (vdate - im.acquired_on).days > STALE_DAYS
            else:
                lf = hist_crp[-1]
                cf = CarriedFact(
                    fact_id=f"{vid}-cf",
                    kind="lab",
                    lab=lf,
                    original_date=lf.collected_on,
                    present_as=how,
                )
                if Analyte.CRP in canon:
                    base = max(canon[Analyte.CRP], 1.0)
                    is_stale = abs(to_canonical(lf.analyte, lf.value, lf.unit) - canon[Analyte.CRP]) / base > 0.08
                else:
                    is_stale = (vdate - lf.collected_on).days > STALE_DAYS
            carried.append(cf)
            quirks.append(Quirk(kind="copied_forward_" + how, visit_ids=(vid,)))
            if undated and is_stale:
                stale.append(cf.fact_id)
        facts_true = list(facts)
        # planted letter-number error
        injected: list[FactTruth] = []
        cand = [f for f in facts if f.qualifier == "="]
        want = p.index in forced_letter or crng.random() < profile.letter_error.per_letter_prob
        if want and (cand or cur_img is not None):
            use_img_target = cur_img is not None and (not cand or crng.random() < profile.letter_error.imaging_target_prob)
            if use_img_target and cur_img is not None:
                kind, shown = mutate_value(
                    crng,
                    cur_img.wall_mm,
                    0,
                    {str(k): v for k, v in profile.letter_error.kinds.items()},
                    profile.letter_error.proportional_range,
                )
                injected.append(
                    FactTruth(
                        fact_id=cur_img.fact_id,
                        kind=kind,
                        original_value=cur_img.wall_mm,
                        shown_value=shown,
                    )
                )
                cur_img = cur_img.model_copy(update={"wall_mm": shown})
                tgt = "imaging_wall_mm"
            else:
                tf = cand[int(crng.integers(0, len(cand)))]
                kind, shown = mutate_value(
                    crng,
                    tf.value,
                    tf.decimals,
                    {str(k): v for k, v in profile.letter_error.kinds.items()},
                    profile.letter_error.proportional_range,
                )
                injected.append(FactTruth(fact_id=tf.fact_id, kind=kind, original_value=tf.value, shown_value=shown))
                facts = [f.model_copy(update={"value": shown}) if f.fact_id == tf.fact_id else f for f in facts]
                tgt = tf.analyte.value
            ft = injected[0]
            faults.append(
                FaultEvent(
                    fault_id=f"{patient_id}-F{len(faults):02d}",
                    fault_type=FaultType.LETTER_NUMBER_ERROR,
                    patient_id=patient_id,
                    view=ViewName.LETTER,
                    active_visit_ids=(vid,),
                    severity=float(abs(math.log(max(ft.shown_value, 1e-6) / max(ft.original_value, 1e-6)))),
                    parameters={
                        "kind": ft.kind,
                        "target": tgt,
                        "original": ft.original_value,
                        "shown": ft.shown_value,
                    },
                )
            )
        # update history with TRUE facts (what was really measured or reported)
        hist_crp.extend(f for f in facts_true if f.analyte is Analyte.CRP)
        if cur_img is not None:
            hist_img.append(img_facts[new_img[-1][0]])
        if pending:
            quirks.append(Quirk(kind="delayed_result", visit_ids=(vid,)))
        if missing:
            quirks.append(Quirk(kind="missing_result", visit_ids=(vid,)))
        line = traj.current_line(max(p.day, traj.traits.start_delay))
        drug = {"none": "adalimumab", "anti_tnf": "adalimumab", "second_line": "ustekinumab"}[line]
        event: Literal["none", "started_today", "switched_today"] = (
            "started_today" if p.index == 0 else ("switched_today" if line != prev_line and line == "second_line" else "none")
        )
        prev_line = line
        score = float(traj.a[p.day]) + float(crng.normal(0.0, v["views.symptom_noise_sd"]))
        symptoms: Literal["well", "mild", "active"] = (
            "active"
            if score >= v["views.symptom_active_threshold"]
            else ("mild" if score >= v["views.symptom_mild_threshold"] else "well")
        )
        plans = {
            "pleased": ["continue_therapy", "repeat_bloods"],
            "concerned": ["repeat_bloods"],
            "flare_suspected": ["repeat_bloods", "switch_therapy"],
            "stricture_concern": ["repeat_mre", "dietitian"],
            "stable": ["continue_therapy"],
        }[opinion]
        counsel_pool = ["nsaids", "smoking", "adherence", "vaccination"]
        counselling = tuple(counsel_pool[i] for i in sorted(crng.choice(4, size=int(crng.integers(0, 3)), replace=False)))
        style = primary if crng.random() < 0.8 else CLINICIANS[int(crng.integers(0, len(CLINICIANS)))]
        ctx = RenderContext(
            context_id=f"L-{vid}",
            patient_ref=patient_id,
            title=title,
            surname=surname,
            age=traj.traits.age + p.day // 365,
            visit_date=vdate,
            letter_date=vdate,
            treatment=drug if line != "none" else "adalimumab",
            treatment_event=event,
            steroid_taper=traj.steroid_active(p.day) and p.index > 0,
            symptoms=symptoms,
            labs=tuple(facts),
            labs_pending=pending,
            missing_analytes=missing,
            imaging=cur_img,
            imaging_pending=img_pending,
            carried=tuple(carried),
            opinion=opinion,
            opinion_hedged=bool(crng.random() >= v["views.unhedged_opinion_prob"]),
            plans=tuple(plans),
            counselling=counselling,
            style=style,
        )
        truth = ContextTruth(context_id=ctx.context_id, injected=tuple(injected), carried_stale=tuple(stale))
        rendered: RenderedLetter = render_template(ctx, truth, sub_rng(root_seed, index, 8, p.index))
        contexts.append(ctx)
        ctx_truth.append(truth)
        letters.append(LetterDoc(letter_id=ctx.context_id, visit_id=vid, written_on=vdate, text=rendered.text))
        strut[ctx.context_id] = rendered.truth
    manifest = FaultManifest(patient_id=patient_id, faults=tuple(faults), quirks=tuple(quirks))
    return GeneratedPatient(
        patient_id=patient_id,
        traj=traj,
        visits=visits,
        visit_ids=vids,
        lab=lab,
        labs=tuple(lab.results),
        images=tuple(images),
        png=png,
        contexts=contexts,
        context_truth=ctx_truth,
        letters_t=tuple(letters),
        sentence_truth_t=strut,
        manifest=manifest,
        image_specs=img_specs,
    )
