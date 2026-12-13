"""Letter claim extraction and verification (design section 7.1, item 4).

Extraction is rule-based but normalises formats (date styles, unit wording, abbreviations,
superscripts, qualifiers) and separates testable claims from non-claims (salutations, plans,
counselling, treatment statements, hedged opinions). Verification is deterministic against the
observed labs and measured images, and against the posterior over A for qualitative status
claims. One sentence may hold several claims; it still gets exactly one final status.

Precedence for a multi-claim sentence (ADR-011): contradicted > temporally_stale > all supported
-> supported > some supported -> partially_supported > unverifiable.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from m3v.checker.config import Thresholds
from m3v.checker.image_features import ImageMeasures
from m3v.checker.schemas import Claim, EvidenceRef, SentenceStatus
from m3v.observed.schema import ImageStudy, LabResult, LetterDoc, ObservedBundle
from m3v.observed.vocab import CANONICAL_UNIT, UNIT_FACTORS, Analyte, ViewName, to_canonical

_MONTHS = {
    m: i + 1
    for i, m in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ]
    )
}
_DATE_PATTERNS = [
    (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b"), "dmy_slash"),
    (
        re.compile(
            r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?,?\s+(\d{4})\b",
            re.I,
        ),
        "text",
    ),
]
_DATE_LIKE = re.compile(
    r"\b(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{4}|"
    r"\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\.?,?\s+\d{4})\b",
)
_ANALYTES = re.compile(
    r"\b(c[- ]reactive protein|crp|albumin|alb|haemoglobin|hemoglobin|hb|platelet count|platelets?|plt)\b",
    re.I,
)
_NUM = re.compile(
    r"(?P<q><|>|less than\s+|greater than\s+)?\s*(?P<n>\d+(?:\.\d+)?)\s*(?P<u>mg\s*/\s*[a-z]+|mg\s+per\s+[a-z]+|g\s*/\s*[a-z]+|g\s+per\s+[a-z]+|x\s*10\^?9\s*/\s*[a-z]+|10\^?9\s*/\s*[a-z]+)?",
    re.I,
)
_HEDGE = re.compile(
    r"\b(i suspect|i think|i wonder|i am (?:pleased|encouraged|reassured|concerned)|possibly|probably|perhaps|may|might|could)\b",
    re.I,
)
_FILLER = re.compile(
    r"^[\s:,(\-]*(?:(?:was|is|are|were|of|measured|showed|shows|level|levels|count|result|results|at|being|now|today|reads|read|came back as|=)\s*)*[\s:,(\-]*$",
    re.I,
)
_ANALYTE_KEY = {"crp": Analyte.CRP, "c-reactive protein": Analyte.CRP, "c reactive protein": Analyte.CRP, "albumin": Analyte.ALBUMIN,
                "alb": Analyte.ALBUMIN, "haemoglobin": Analyte.HEMOGLOBIN, "hemoglobin": Analyte.HEMOGLOBIN, "hb": Analyte.HEMOGLOBIN,
                "platelet count": Analyte.PLATELETS, "platelets": Analyte.PLATELETS, "platelet": Analyte.PLATELETS, "plt": Analyte.PLATELETS}  # fmt: skip


def normalise(text: str) -> str:
    return text.replace("\u00d7", "x").replace("\u2079", "^9").replace("\u2212", "-")


def find_dates(text: str) -> list[tuple[int, int, date]]:
    """All explicit dates with their spans (day-first for numeric dates, as documented)."""
    out: list[tuple[int, int, date]] = []
    for rx, kind in _DATE_PATTERNS:
        for m in rx.finditer(text):
            try:
                if kind == "ymd":
                    d = date(int(m[1]), int(m[2]), int(m[3]))
                elif kind == "dmy_slash":
                    d = date(int(m[3]), int(m[2]), int(m[1]))
                else:
                    d = date(
                        int(m[3]),
                        _MONTHS[m[2].lower()[:3] if m[2].lower() not in _MONTHS else m[2].lower()]
                        if m[2].lower() in _MONTHS
                        else [v for k, v in _MONTHS.items() if k.startswith(m[2].lower()[:3])][0],
                        int(m[1]),
                    )
            except (ValueError, KeyError, IndexError):
                continue
            out.append((m.start(), m.end(), d))
    return out


def _unit(raw: str | None, analyte: Analyte) -> str:
    if not raw:
        return CANONICAL_UNIT[analyte]
    u = re.sub(r"\s+", "", raw.lower())
    units = {
        "mg/l": "mg/L",
        "mg/dl": "mg/dL",
        "mgperlitre": "mg/L",
        "mgperliter": "mg/L",
        "g/l": "g/L",
        "g/dl": "g/dL",
        "gperlitre": "g/L",
        "gperliter": "g/L",
        "x10^9/l": "10^9/L",
        "10^9/l": "10^9/L",
    }
    return units.get(u, raw.strip())


@dataclass(frozen=True)
class LabClaim:
    analyte: Analyte
    value: float
    qualifier: str
    unit: str
    decimals: int
    text: str


@dataclass(frozen=True)
class ImagingClaim:
    wall_mm: float | None
    active: bool | None
    stricture: bool | None
    text: str


@dataclass
class Extracted:
    labs: list[LabClaim] = field(default_factory=list)
    imaging: list[ImagingClaim] = field(default_factory=list)
    status: list[str] = field(default_factory=list)
    date: date | None = None
    date_error: str | None = None
    hedged: bool = False


def extract(sentence: str) -> Extracted:
    """Extract claims from one sentence."""
    s = normalise(sentence)
    ex = Extracted(hedged=bool(_HEDGE.search(s)))
    dates = find_dates(s)
    masked = list(s)
    for a, b, _ in dates:
        masked[a:b] = " " * (b - a)
    valid_spans = {(a, b) for a, b, _ in dates}
    for candidate in _DATE_LIKE.finditer(s):
        if (candidate.start(), candidate.end()) not in valid_spans:
            ex.date_error = candidate.group()
            masked[candidate.start() : candidate.end()] = " " * len(candidate.group())
    ms = "".join(masked)
    if dates:
        ex.date = dates[0][2]
    mentions = list(_ANALYTES.finditer(ms))
    for i, m in enumerate(mentions):
        end = mentions[i + 1].start() if i + 1 < len(mentions) else min(len(ms), m.end() + 60)
        window = ms[m.end() : end]
        num = _NUM.search(window)
        if num is None or not _FILLER.match(window[: num.start()].replace(num.group("q") or "", "")):
            continue
        analyte = _ANALYTE_KEY[m.group(1).lower().replace("  ", " ")]
        q = (num.group("q") or "").strip().lower()
        qualifier = "<" if q in ("<", "less than") else (">" if q in (">", "greater than") else "=")
        digits = num.group("n")
        ex.labs.append(
            LabClaim(
                analyte,
                float(digits),
                qualifier,
                _unit(num.group("u"), analyte),
                len(digits.split(".")[1]) if "." in digits else 0,
                f"{m.group(1)} {(num.group('q') or '')}{digits}",
            )
        )
    if re.search(r"\bMRE\b|MR enterography|\bMRI\b", s, re.I):
        wall = re.search(r"(\d+(?:\.\d+)?)\s*mm", s)
        active = (
            False
            if re.search(r"no active inflammation", s, re.I)
            else (True if re.search(r"active inflammation", s, re.I) else None)
        )
        stric = True if re.search(r"stricture", s, re.I) else None
        if wall or active is not None or stric:
            ex.imaging.append(ImagingClaim(float(wall.group(1)) if wall else None, active, stric, "MRE finding"))
    if not ex.labs and not ex.imaging and not ex.hedged:
        if re.search(r"remission", s, re.I):
            ex.status.append("remission")
        elif re.search(r"remains active|currently active|having a flare|disease is active", s, re.I):
            ex.status.append("active")
        elif re.search(r"feels well|no abdominal pain|reports no symptoms", s, re.I):
            ex.status.append("symptom_well")
        elif re.search(r"ongoing abdominal pain|frequent loose stools", s, re.I):
            ex.status.append("symptom_active")
        elif re.search(r"occasional abdominal|mild intermittent", s, re.I):
            ex.status.append("symptom_mild")
    return ex


@dataclass
class ClaimResult:
    status: SentenceStatus
    conf: float
    evidence: list[EvidenceRef]
    rationale: str
    temporal: str = "current"


@dataclass(frozen=True)
class ImageInfo:
    """A measured image plus the checker's reliability verdict."""

    study: ImageStudy
    measures: ImageMeasures
    reliable: bool
    flag: str = ""


def _conf_dev(rel: float) -> float:
    return min(0.99, 0.55 + 0.45 * min(1.0, rel / 0.4))


def verify_lab(
    c: LabClaim,
    doc: LetterDoc,
    results: list[LabResult],
    explicit: date | None,
    th: Thresholds,
    date_error: str | None = None,
) -> ClaimResult:
    mine = [r for r in results if r.analyte is c.analyte]
    if date_error is not None:
        return ClaimResult(
            SentenceStatus.CONTRADICTED,
            0.95,
            [],
            f"could not interpret the stated test date {date_error!r}; use a supported date "
            "format such as YYYY-MM-DD",
            "current",
        )
    if mine and c.unit not in UNIT_FACTORS[c.analyte]:
        candidates = (
            [r for r in mine if abs((r.collected_on - explicit).days) <= 3]
            if explicit is not None
            else [r for r in mine if r.visit_id == doc.visit_id]
        )
        reference = candidates[0] if candidates else min(
            mine, key=lambda r: abs((doc.written_on - r.collected_on).days)
        )
        return ClaimResult(
            SentenceStatus.CONTRADICTED,
            0.95,
            [
                EvidenceRef(
                    view=ViewName.LABS,
                    source_id=reference.result_id,
                    observed_on=reference.collected_on,
                    note=f"recorded unit is {reference.unit}",
                )
            ],
            f"letter uses unsupported unit {c.unit}; the recorded result uses "
            f"{reference.unit} on {reference.collected_on.isoformat()}",
            "current" if reference.visit_id == doc.visit_id else "earlier_visit",
        )
    cc = to_canonical(c.analyte, c.value, c.unit)
    tol = max(0.5 * 10 ** (-c.decimals) * UNIT_FACTORS[c.analyte][c.unit], th.tol_rel_lab * cc)

    def rc(r: LabResult) -> float:
        return to_canonical(r.analyte, r.value, r.unit)

    def match(r: LabResult) -> bool:
        if r.qualifier == "<" or c.qualifier == "<":
            return (
                (r.qualifier == "<" and c.qualifier == "<" and abs(rc(r) - cc) <= tol)
                or (r.qualifier == "<" and c.qualifier == "=" and cc <= rc(r) * 1.1 + tol)
                or (c.qualifier == "<" and r.qualifier == "=" and rc(r) <= cc * 1.1)
            )
        return bool(abs(rc(r) - cc) <= tol)

    def ev(r: LabResult, note: str) -> EvidenceRef:
        return EvidenceRef(view=ViewName.LABS, source_id=r.result_id, observed_on=r.collected_on, note=note)

    def miss(r: LabResult) -> float:
        return abs(rc(r) - cc) / max(rc(r), 0.5)

    if explicit is not None:
        ref = [r for r in mine if abs((r.collected_on - explicit).days) <= 3]
        if ref:
            hit = [r for r in ref if match(r)]
            temporal = "current" if (doc.written_on - explicit).days <= 7 else "earlier_visit"
            if hit:
                return ClaimResult(
                    SentenceStatus.SUPPORTED,
                    0.95,
                    [ev(hit[0], "value matches the result of that date")],
                    "value matches the dated result",
                    temporal,
                )
            near = min(ref, key=miss)
            observed_value = f"{near.qualifier if near.qualifier != '=' else ''}{near.value:g} {near.unit}"
            return ClaimResult(
                SentenceStatus.CONTRADICTED,
                _conf_dev(miss(near)),
                [ev(near, f"result is {near.value} {near.unit}")],
                f"letter says {c.value:g} {c.unit}; the observed result is "
                f"{observed_value} on {near.collected_on.isoformat()}",
                temporal,
            )
        if mine:
            nearest = min(mine, key=lambda r: abs((r.collected_on - explicit).days))
            observed_value = f"{nearest.qualifier if nearest.qualifier != '=' else ''}{nearest.value:g} {nearest.unit}"
            return ClaimResult(
                SentenceStatus.CONTRADICTED,
                0.9,
                [ev(nearest, f"nearest recorded result is {observed_value}")],
                f"no {c.analyte.value} result was recorded near the stated date "
                f"{explicit.isoformat()}; the nearest result is {observed_value} on "
                f"{nearest.collected_on.isoformat()}",
                "current" if nearest.visit_id == doc.visit_id else "earlier_visit",
            )
        other = [r for r in mine if match(r)]
        if other:
            return ClaimResult(
                SentenceStatus.PARTIALLY_SUPPORTED,
                0.6,
                [ev(other[0], "same value at a different date")],
                "value exists but at a different date than stated",
                "earlier_visit",
            )
        return ClaimResult(
            SentenceStatus.UNVERIFIABLE,
            0.5,
            [],
            "no result of that analyte near the stated date",
            "earlier_visit",
        )
    current = [r for r in mine if r.visit_id == doc.visit_id or 0 <= (doc.written_on - r.collected_on).days <= 7]
    if current:
        hit = [r for r in current if match(r)]
        if hit:
            return ClaimResult(
                SentenceStatus.SUPPORTED,
                0.95,
                [ev(hit[0], "matches the current result")],
                "value matches the current result",
            )
        first = min(r.collected_on for r in current)
        older = [r for r in mine if r.collected_on < first and match(r)]
        if older:
            return ClaimResult(
                SentenceStatus.TEMPORALLY_STALE,
                0.85,
                [ev(older[0], "matches an earlier result")],
                "undated value matches an earlier result, not the current one",
                "earlier_visit",
            )
        near = min(current, key=miss)
        return ClaimResult(
            SentenceStatus.CONTRADICTED,
            _conf_dev(miss(near)),
            [ev(near, f"current result is {near.value} {near.unit}")],
            f"value {c.value} {c.unit} differs from the current result",
            "current",
        )
    older = [r for r in mine if r.collected_on <= doc.written_on and match(r)]
    if older:
        return ClaimResult(
            SentenceStatus.TEMPORALLY_STALE,
            0.75,
            [ev(older[0], "matches an earlier result")],
            "no current result; value matches an earlier one",
            "earlier_visit",
        )
    return ClaimResult(SentenceStatus.UNVERIFIABLE, 0.4, [], "no comparable result in the observed record")


def verify_imaging(c: ImagingClaim, doc: LetterDoc, infos: list[ImageInfo], explicit: date | None, th: Thresholds) -> ClaimResult:
    usable = [i for i in infos if i.study.acquired_on <= doc.written_on]
    if explicit is not None:
        ref = [i for i in infos if abs((i.study.acquired_on - explicit).days) <= 3]
    else:
        ref = [max(usable, key=lambda i: i.study.acquired_on)] if usable else []
    if not ref:
        return ClaimResult(SentenceStatus.UNVERIFIABLE, 0.4, [], "no image at the stated or latest date")
    info = ref[0]

    def ev(i: ImageInfo, note: str) -> EvidenceRef:
        return EvidenceRef(
            view=ViewName.IMAGE,
            source_id=i.study.image_id,
            observed_on=i.study.acquired_on,
            note=note,
        )

    def compare(i: ImageInfo) -> tuple[bool, bool, float]:
        m = i.measures
        wall_ok = c.wall_mm is None or abs(c.wall_mm - m.wall_mm) <= th.tol_img_mm
        qual_ok = True
        if c.active is not None:
            qual_ok = c.active == (m.oedema >= 0.45 and m.wall_mm >= 5.0)
        if c.stricture is not None:
            qual_ok = qual_ok and (c.stricture == (m.lumen_min_mm <= 9.0))
        dev = 0.0 if c.wall_mm is None else abs(c.wall_mm - m.wall_mm) / max(th.tol_img_mm, 1e-6)
        return wall_ok, qual_ok, dev

    if not info.reliable:
        return ClaimResult(
            SentenceStatus.UNVERIFIABLE,
            0.5,
            [ev(info, f"image flagged unreliable: {info.flag}")],
            "the image the claim refers to is flagged unreliable, so it cannot confirm or refute the claim",
            "current",
        )
    wall_ok, qual_ok, dev = compare(info)
    age = (doc.written_on - info.study.acquired_on).days
    if wall_ok and qual_ok:
        if explicit is None and age > th.stale_days:
            return ClaimResult(
                SentenceStatus.TEMPORALLY_STALE,
                0.8,
                [ev(info, f"scan is {age} days old")],
                "undated finding matches an old scan; presented as current",
                "earlier_visit",
            )
        return ClaimResult(
            SentenceStatus.SUPPORTED,
            0.8,
            [ev(info, "measurements agree")],
            "imaging claim agrees with the measured image",
            "current" if age <= th.stale_days else "earlier_visit",
        )
    if explicit is None:
        older = [i for i in usable if i is not info and i.reliable and all(compare(i)[:2])]
        if older:
            return ClaimResult(
                SentenceStatus.TEMPORALLY_STALE,
                0.8,
                [ev(older[0], "matches an older scan")],
                "undated finding matches an older scan, not the latest",
                "earlier_visit",
            )
    if not wall_ok:
        return ClaimResult(
            SentenceStatus.CONTRADICTED,
            min(0.95, 0.55 + 0.1 * min(4.0, dev)),
            [ev(info, f"measured wall {info.measures.wall_mm:.1f} mm")],
            f"claimed wall {c.wall_mm} mm differs from the measured {info.measures.wall_mm:.1f} mm",
            "current",
        )
    return ClaimResult(
        SentenceStatus.PARTIALLY_SUPPORTED,
        0.6,
        [ev(info, "wall agrees, qualitative description differs")],
        "wall thickness agrees but the qualitative description does not",
        "current",
    )


def verify_status(kind: str, p_remission: float, p_active: float, th: Thresholds) -> ClaimResult:
    if kind == "remission":
        p = p_remission
    elif kind == "active":
        p = p_active
    else:  # symptoms correlate only loosely with inflammation: never contradicted
        p = p_remission if kind == "symptom_well" else (p_active if kind == "symptom_active" else 0.0)
        if kind == "symptom_mild":
            return ClaimResult(
                SentenceStatus.UNVERIFIABLE,
                0.5,
                [],
                "mild symptoms cannot be checked against the other views",
            )
        if p >= th.status_support_p:
            return ClaimResult(
                SentenceStatus.PARTIALLY_SUPPORTED,
                0.55,
                [],
                "symptom report is consistent with the estimated activity (weak link)",
            )
        return ClaimResult(
            SentenceStatus.UNVERIFIABLE,
            0.5,
            [],
            "symptoms correlate only loosely with inflammation; not checkable",
        )
    if p >= th.status_support_p:
        return ClaimResult(
            SentenceStatus.SUPPORTED,
            min(0.9, p),
            [],
            "disease status agrees with the estimated activity",
        )
    if p <= th.status_contradict_p:
        return ClaimResult(
            SentenceStatus.CONTRADICTED,
            min(0.9, 1 - p),
            [],
            "disease status disagrees with the estimated activity",
        )
    return ClaimResult(
        SentenceStatus.PARTIALLY_SUPPORTED,
        0.5,
        [],
        "estimated activity is ambiguous for this status",
    )


def combine(results: list[ClaimResult]) -> tuple[SentenceStatus, float, str]:
    """Aggregate claim results into one sentence status (precedence in the module docstring)."""
    if not results:
        return (
            SentenceStatus.UNVERIFIABLE,
            0.9,
            "no testable claim: salutation, header, plan, counselling, treatment, administrative text or hedged opinion",
        )
    sts = [r.status for r in results]
    for target in (SentenceStatus.CONTRADICTED, SentenceStatus.TEMPORALLY_STALE):
        if target in sts:
            r = max((x for x in results if x.status is target), key=lambda x: x.conf)
            return target, r.conf, r.rationale
    if all(s is SentenceStatus.SUPPORTED for s in sts):
        return (
            SentenceStatus.SUPPORTED,
            min(r.conf for r in results),
            "; ".join(r.rationale for r in results),
        )
    if SentenceStatus.SUPPORTED in sts or SentenceStatus.PARTIALLY_SUPPORTED in sts:
        return (
            SentenceStatus.PARTIALLY_SUPPORTED,
            min(r.conf for r in results),
            "; ".join(r.rationale for r in results),
        )
    return (
        SentenceStatus.UNVERIFIABLE,
        min(r.conf for r in results),
        "; ".join(r.rationale for r in results),
    )


def claims_for_schema(ex: Extracted, sid: str) -> tuple[Claim, ...]:
    out: list[Claim] = []
    for lc in ex.labs:
        out.append(Claim(claim_id=f"{sid}-C{len(out)}", kind="lab_value", text=lc.text, analyte=lc.analyte))
    for ic in ex.imaging:
        out.append(Claim(claim_id=f"{sid}-C{len(out)}", kind="imaging_finding", text=ic.text))
    for st in ex.status:
        out.append(Claim(claim_id=f"{sid}-C{len(out)}", kind="clinical_status", text=st))
    return tuple(out)


def bundle_labs(bundle: ObservedBundle) -> list[LabResult]:
    return list(bundle.labs)
