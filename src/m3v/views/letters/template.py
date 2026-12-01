"""Deterministic template renderer with a paraphrase bank (ADR-005).

Fast, offline default. It records, for every sentence it writes, the character span, the
sentence kind and the status a correct checker should assign (when that is unambiguous), so the
evaluator can score sentence-level behaviour exactly. Style varies by clinician profile
(date format, abbreviations, unit wording) so the checker cannot rely on one fixed pattern.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np

from m3v.checker.schemas import SentenceStatus
from m3v.observed.vocab import Analyte
from m3v.views.letters.context import (
    CarriedFact,
    ContextTruth,
    ImagingFact,
    LabFact,
    RenderContext,
    StyleProfile,
)

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]  # fmt: skip
GP_NAMES = ["Patel", "Okafor", "Brandt", "Haddad", "Lindqvist", "Moreno", "Chen", "Walsh"]


@dataclass(frozen=True)
class SentenceTruth:
    """What the template meant by one sentence (evaluator-side)."""

    start: int
    end: int
    kind: str
    expected: SentenceStatus | None
    fact_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class RenderedLetter:
    """Letter text plus (for the template renderer) per-sentence truth."""

    text: str
    truth: tuple[SentenceTruth, ...] = ()


def fmt_date(d: date, style: StyleProfile) -> str:
    f = style.date_format
    if f == "iso":
        return d.isoformat()
    if f == "dmy_slash":
        return f"{d.day:02d}/{d.month:02d}/{d.year}"
    month = MONTHS[d.month - 1]
    if f == "dmy_short":
        return f"{d.day} {month[:3]} {d.year}"
    if f == "ordinal":
        suffix = "th" if 10 <= d.day % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(d.day % 10, "th")
        return f"{d.day}{suffix} {month} {d.year}"
    return f"{d.day} {month} {d.year}"


_UNIT_TEXT = {
    "slash": {"mg/L": "mg/L", "g/L": "g/L", "mg/dL": "mg/dL", "g/dL": "g/dL", "10^9/L": "x10^9/L"},
    "lower": {"mg/L": "mg/l", "g/L": "g/l", "mg/dL": "mg/dl", "g/dL": "g/dl", "10^9/L": "x 10^9/L"},
    "words": {"mg/L": "mg per litre", "g/L": "g per litre", "mg/dL": "mg/dL", "g/dL": "g/dL",
              "10^9/L": "\u00d710\u2079/L"},
}  # fmt: skip


def fmt_lab(f: LabFact, style: StyleProfile) -> str:
    num = f"{f.value:.{f.decimals}f}"
    if f.qualifier == "<":
        num = ("<" if style.unit_style != "words" else "less than ") + num
    elif f.qualifier == ">":
        num = ">" + num
    return f"{num} {_UNIT_TEXT[style.unit_style][f.unit]}"


def analyte_name(a: Analyte, style: StyleProfile) -> str:
    if style.abbreviate:
        return {Analyte.CRP: "CRP", Analyte.ALBUMIN: "albumin", Analyte.HEMOGLOBIN: "Hb",
                Analyte.PLATELETS: "platelets"}[a]  # fmt: skip
    return {Analyte.CRP: "C-reactive protein", Analyte.ALBUMIN: "albumin",
            Analyte.HEMOGLOBIN: "haemoglobin", Analyte.PLATELETS: "platelet count"}[a]  # fmt: skip


class _Builder:
    def __init__(self) -> None:
        self.paragraphs: list[list[tuple[str, str, SentenceStatus | None, tuple[str, ...]]]] = [[]]

    def add(
        self,
        kind: str,
        text: str,
        expected: SentenceStatus | None = None,
        ids: tuple[str, ...] = (),
    ) -> None:
        self.paragraphs[-1].append((kind, text, expected, ids))

    def para(self) -> None:
        if self.paragraphs[-1]:
            self.paragraphs.append([])

    def build(self) -> RenderedLetter:
        text, truth = "", []
        for para in self.paragraphs:
            if not para:
                continue
            if text:
                text += "\n"
            for si, (kind, sent, expected, ids) in enumerate(para):
                if si:
                    text += " "
                truth.append(SentenceTruth(len(text), len(text) + len(sent), kind, expected, ids))
                text += sent
        return RenderedLetter(text, tuple(truth))


def _list_join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _lab_sentences(
    ctx: RenderContext,
    truth: ContextTruth,
    rng: np.random.Generator,
    b: _Builder,
    pron: dict[str, str],
) -> None:
    st = ctx.style
    bad = {t.fact_id for t in truth.injected}
    labs = list(ctx.labs)
    if not labs:
        return
    by_date: dict[date, list[LabFact]] = {}
    for lab in labs:
        by_date.setdefault(lab.collected_on, []).append(lab)
    for d, group in sorted(by_date.items()):
        exp = SentenceStatus.CONTRADICTED if any(g.fact_id in bad for g in group) else SentenceStatus.SUPPORTED
        ids = tuple(g.fact_id for g in group)
        if len(group) >= 3 and rng.random() < 0.5:
            parts = [f"{analyte_name(g.analyte, st)} {fmt_lab(g, st)}" for g in group]
            opener = rng.choice(
                [
                    f"{pron['Poss']} blood tests on {fmt_date(d, st)} showed",
                    f"Bloods from {fmt_date(d, st)} showed",
                    f"On {fmt_date(d, st)} the blood results were:",
                ]
            )
            b.add("lab_current", f"{opener} {_list_join(parts)}.", exp, ids)
            continue
        for g in group:
            ge = SentenceStatus.CONTRADICTED if g.fact_id in bad else SentenceStatus.SUPPORTED
            name, val = analyte_name(g.analyte, st), fmt_lab(g, st)
            variant = int(rng.integers(0, 4))
            if variant == 2 and abs((ctx.visit_date - g.collected_on).days) > 3:
                variant = 0  # results from an earlier visit are quoted with their date
            if variant == 0:
                text = f"{name[0].upper() + name[1:]} was {val} on {fmt_date(d, st)}."
            elif variant == 1:
                text = f"{name[0].upper() + name[1:]}: {val} ({fmt_date(d, st)})."
            elif variant == 2:
                text = f"{pron['Poss']} {name} was {val}."
            else:
                text = f"On {fmt_date(d, st)} the {name} measured {val}."
            b.add("lab_current", text, ge, (g.fact_id,))


def _imaging_text(im: ImagingFact, st: StyleProfile, rng: np.random.Generator, prefix: str | None = None) -> str:
    desc = "active inflammation" if im.active else "no active inflammation"
    extra = ""
    if im.stricture and im.dilatation:
        extra = ", with a stricture and pre-stenotic dilatation"
    elif im.stricture:
        extra = ", with a stricture"
    oed = {
        "none": "without mural oedema",
        "mild": "with mild mural oedema",
        "marked": "with marked mural oedema",
    }[im.oedema]
    d = fmt_date(im.acquired_on, st)
    variant = int(rng.integers(0, 3))
    if prefix is not None:
        d = prefix
    if variant == 0:
        return f"MR enterography on {d} showed terminal ileal wall thickness of {im.wall_mm:.0f} mm, {oed}{extra}, in keeping with {desc}."
    if variant == 1:
        return f"MRE ({d}): wall thickness {im.wall_mm:.0f} mm, {desc}{extra}."
    return f"The MRE on {d} demonstrated {desc} with ileal wall thickness {im.wall_mm:.0f} mm{extra}."


def _carried_sentence(c: CarriedFact, st: StyleProfile, rng: np.random.Generator) -> tuple[str, str]:
    d = fmt_date(c.original_date, st)
    if c.kind == "lab" and c.lab is not None:
        name, val = analyte_name(c.lab.analyte, st), fmt_lab(c.lab, st)
        if c.present_as == "dated":
            return "carried_dated", f"Previously, {name} was {val} on {d}."
        return "carried_undated", f"{name[0].upper() + name[1:]} is {val}."
    assert c.imaging is not None
    if c.present_as == "dated":
        t = _imaging_text(c.imaging, st, rng)
        return "carried_dated", "Previously, " + (t[0].lower() + t[1:] if t[1].islower() else t)
    desc = "active inflammation" if c.imaging.active else "no active inflammation"
    return "carried_undated", f"MRE shows {desc}, with wall thickness {c.imaging.wall_mm:.0f} mm."


def render_template(ctx: RenderContext, truth: ContextTruth, rng: np.random.Generator) -> RenderedLetter:
    """Render ``ctx`` with the paraphrase bank; ``truth`` supplies planted-error and staleness flags."""
    st = ctx.style
    male = ctx.title == "Mr"
    pron = {
        "he": "he" if male else "she",
        "He": "He" if male else "She",
        "his": "his" if male else "her",
        "Poss": "His" if male else "Her",
        "him": "him" if male else "her",
    }
    b = _Builder()
    gp = GP_NAMES[int(rng.integers(0, len(GP_NAMES)))]
    b.add("salutation", f"Dear Dr {gp},", SentenceStatus.UNVERIFIABLE)
    b.para()
    b.add(
        "header",
        f"Re: {ctx.title} {ctx.surname} (ref {ctx.patient_ref}), clinic review {fmt_date(ctx.visit_date, st)}",
        SentenceStatus.UNVERIFIABLE,
    )
    b.para()
    b.add(
        "opening",
        str(
            rng.choice(
                [
                    f"Thank you for asking me to see {ctx.title} {ctx.surname}, a {ctx.age}-year-old with ileal Crohn's disease, in clinic.",
                    f"I reviewed {ctx.title} {ctx.surname}, who has terminal ileal Crohn's disease, in clinic today.",
                    f"I saw {ctx.title} {ctx.surname} for routine follow-up of {pron['his']} Crohn's disease.",
                ]
            )
        ),
        SentenceStatus.UNVERIFIABLE,
    )
    symptom = {
        "well": [
            f"{pron['He']} feels well with no abdominal pain and normal bowel habit.",
            f"{pron['He']} reports no symptoms.",
        ],
        "mild": [
            f"{pron['He']} reports occasional abdominal cramps.",
            f"{pron['He']} has mild intermittent abdominal discomfort.",
        ],
        "active": [
            f"{pron['He']} has ongoing abdominal pain and loose stools.",
            f"{pron['He']} describes frequent loose stools and cramping pain.",
        ],
    }[ctx.symptoms]
    b.add("symptoms", str(rng.choice(symptom)))
    drug = {
        "adalimumab": "adalimumab 40 mg fortnightly",
        "ustekinumab": "ustekinumab 90 mg every eight weeks",
        "none": "",
    }[ctx.treatment]
    if ctx.treatment_event == "started_today":
        b.add("treatment", f"We started {drug} today.", SentenceStatus.UNVERIFIABLE)
    elif ctx.treatment_event == "switched_today":
        b.add("treatment", f"We have switched {pron['him']} to {drug}.", SentenceStatus.UNVERIFIABLE)
    elif drug:
        b.add(
            "treatment",
            str(
                rng.choice(
                    [
                        f"{pron['He']} remains on {drug}.",
                        f"{pron['Poss']} current treatment is {drug}.",
                    ]
                )
            ),
            SentenceStatus.UNVERIFIABLE,
        )
    if ctx.steroid_taper:
        b.add(
            "treatment",
            "Prednisolone is being tapered over eight weeks.",
            SentenceStatus.UNVERIFIABLE,
        )
    b.para()
    _lab_sentences(ctx, truth, rng, b, pron)
    stale = set(truth.carried_stale)
    for c in ctx.carried:
        kind, text = _carried_sentence(c, st, rng)
        if kind == "carried_dated":
            exp = SentenceStatus.SUPPORTED if c.kind == "lab" else None
        else:
            exp = (
                (SentenceStatus.TEMPORALLY_STALE if c.fact_id in stale else SentenceStatus.SUPPORTED) if c.kind == "lab" else None
            )
        b.add(kind, text, exp, (c.fact_id,))
    if ctx.labs_pending:
        b.add(
            "lab_pending",
            str(
                rng.choice(
                    [
                        "Some of today's blood results are awaited.",
                        "The remaining blood tests are still to be reported.",
                    ]
                )
            ),
            SentenceStatus.UNVERIFIABLE,
        )
    for a in ctx.missing_analytes:
        b.add(
            "lab_missing",
            f"{analyte_name(a, st)[0].upper() + analyte_name(a, st)[1:]} was not reported.",
            SentenceStatus.UNVERIFIABLE,
        )
    if ctx.imaging is not None:
        b.add("imaging_current", _imaging_text(ctx.imaging, st, rng), None, (ctx.imaging.fact_id,))
    if ctx.imaging_pending:
        b.add("imaging_pending", "The MRE report is awaited.", SentenceStatus.UNVERIFIABLE)
    b.para()
    hedge = ctx.opinion_hedged
    op = {
        "pleased": (
            ["I am pleased with {his} progress.", "I am encouraged by this response."],
            "I think {he} is in clinical remission.",
            "{Poss} Crohn's disease is in clinical remission.",
        ),
        "concerned": (
            ["I am concerned that {his} inflammatory markers remain raised."],
            "I suspect {his} disease is still active.",
            "{Poss} disease remains active.",
        ),
        "flare_suspected": (
            ["I suspect this represents a flare of {his} Crohn's disease."],
            "I suspect this is a flare.",
            "{He} is having a flare of {his} Crohn's disease.",
        ),
        "stable": (
            ["I am reassured that {his} condition looks stable."],
            "I think {his} condition is stable.",
            "{Poss} condition is stable.",
        ),
        "stricture_concern": (
            ["I wonder whether a fibrotic stricture is contributing to {his} symptoms."],
            "I suspect a fibrotic stricture is contributing.",
            "{He} has a fibrotic stricture.",
        ),
    }[ctx.opinion]
    if hedge:
        b.add(
            "opinion_hedged",
            str(rng.choice(op[0] + [op[1]])).format(**pron),
            SentenceStatus.UNVERIFIABLE,
        )
    else:
        b.add("status_assertion", op[2].format(**pron))
    plan_text = {
        "repeat_bloods": "I have arranged repeat blood tests in eight weeks.",
        "repeat_mre": "We will plan a repeat MRE in six months.",
        "switch_therapy": "I would favour a change of biological therapy if the markers remain raised.",
        "continue_therapy": "I would like to continue the current treatment unchanged.",
        "colonoscopy": "I have requested an ileocolonoscopy.",
        "dietitian": "I will refer {him} to the dietitian.",
    }
    for p in ctx.plans:
        b.add("plan", plan_text[p].format(**pron), SentenceStatus.UNVERIFIABLE)
    counsel = {
        "nsaids": "{He} was advised to avoid anti-inflammatory painkillers.",
        "smoking": "{He} was encouraged to stop smoking.",
        "adherence": "We discussed the importance of taking treatment regularly.",
        "vaccination": "{He} was reminded to keep vaccinations up to date.",
    }
    for c2 in ctx.counselling:
        b.add("counselling", counsel[c2].format(**pron), SentenceStatus.UNVERIFIABLE)
    b.para()
    b.add("closing", "Yours sincerely,", SentenceStatus.UNVERIFIABLE)
    b.para()
    b.add(
        "signature",
        f"Dr {st.clinician_id}, Consultant Gastroenterologist",
        SentenceStatus.UNVERIFIABLE,
    )
    return b.build()
