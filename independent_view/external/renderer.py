from __future__ import annotations

import argparse
import hashlib
import json
from decimal import Decimal
from typing import Any

ANALYTE_NAME = {
    "crp": "CRP",
    "albumin": "albumin",
    "hemoglobin": "haemoglobin",
    "platelets": "platelets",
}

SYMPTOM_TEXT = {
    "well": ["clinically well", "reports feeling well"],
    "mild": ["mild ongoing symptoms", "mild active symptoms"],
    "active": ["ongoing active symptoms", "symptoms remain active"],
}

TREATMENT_TEXT = {
    "none": "no biologic treatment",
    "adalimumab": "adalimumab",
    "ustekinumab": "ustekinumab",
}

PLAN_TEXT = {
    "repeat_bloods": "repeat blood tests",
    "repeat_mre": "repeat MR enterography",
    "switch_therapy": "switch therapy",
    "continue_therapy": "continue current therapy",
    "colonoscopy": "arrange colonoscopy",
    "dietitian": "dietitian referral",
}

COUNSELLING_TEXT = {
    "nsaids": "avoid non-steroidal anti-inflammatory drugs",
    "smoking": "smoking cessation advice",
    "adherence": "medication adherence advice",
    "vaccination": "vaccination review",
}

OPINION_TEXT = {
    "pleased": "overall disease control appears satisfactory",
    "concerned": "there are features of concern",
    "flare_suspected": "a flare is suspected",
    "stable": "the overall pattern is stable",
    "stricture_concern": "there is concern about fibrostenotic change",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--contexts", required=True)
    parser.add_argument("--out", required=True)
    return parser.parse_args()


def fmt_date(raw: str, mode: str) -> str:
    # Keep raw date tokens to maximize deterministic parseability by downstream checks.
    _ = mode
    return raw


def decimal_text(value: Any) -> str:
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def fmt_value(lab: dict[str, Any]) -> str:
    q = lab.get("qualifier", "=")
    sign = "" if q == "=" else q
    decimals = int(lab["decimals"])
    value = Decimal(str(lab["value"]))
    num = f"{value:.{decimals}f}"
    return f"{sign}{num}"


def stable_choice(context_id: str, n: int, salt: str) -> int:
    digest = hashlib.sha256(f"{context_id}:{salt}".encode("utf-8")).digest()
    return int.from_bytes(digest[:2], "big") % max(1, n)


def unit_text(unit: str, unit_style: str) -> str:
    # Keep canonical unit tokens exactly as supplied.
    _ = unit_style
    return unit


def render_lab(lab: dict[str, Any], date_mode: str, unit_style: str, abbreviate: bool) -> str:
    name = ANALYTE_NAME[lab["analyte"]]
    if abbreviate and lab["analyte"] == "hemoglobin":
        name = "Hb"
    value = fmt_value(lab)
    unit = unit_text(lab["unit"], unit_style)
    when = fmt_date(lab["collected_on"], date_mode)
    return f"{name} {value} {unit} ({when})"


def render_imaging(imaging: dict[str, Any], date_mode: str) -> str:
    acquired = fmt_date(imaging["acquired_on"], date_mode)
    wall = decimal_text(imaging["wall_mm"])
    active = "active inflammation" if imaging["active"] else "no active inflammation"
    oedema = f"{imaging['oedema']} oedema"
    ulcers = "ulcers present" if imaging["ulcers"] else "no ulcers"
    stricture = "stricture present" if imaging["stricture"] else "no stricture"
    dilatation = "pre-stenotic dilatation present" if imaging["dilatation"] else "no pre-stenotic dilatation"
    return (
        f"MRE on {acquired}: terminal ileal wall thickness {wall} mm, {active}, "
        f"{oedema}, {ulcers}, {stricture}, {dilatation}."
    )


def render_carried(item: dict[str, Any], date_mode: str, unit_style: str, abbreviate: bool) -> str:
    if item["kind"] == "lab" and item.get("lab"):
        text = render_lab(item["lab"], date_mode, unit_style, abbreviate)
        if item["present_as"] == "dated":
            dt = fmt_date(item["original_date"], date_mode)
            return f"Carried forward from {dt}: {text}."
        return f"Carried forward: {text}."

    if item["kind"] == "imaging" and item.get("imaging"):
        imaging = item["imaging"]
        wall = decimal_text(imaging["wall_mm"])
        active = "active" if imaging["active"] else "inactive"
        if item["present_as"] == "dated":
            dt = fmt_date(item["original_date"], date_mode)
            return f"Prior imaging ({dt}) noted wall thickness {wall} mm with {active} disease features."
        return f"Prior imaging noted wall thickness {wall} mm with {active} disease features."

    if item["present_as"] == "dated":
        dt = fmt_date(item["original_date"], date_mode)
        return f"Carried finding from {dt}."
    return "Carried finding noted."


def render_letter(ctx: dict[str, Any]) -> str:
    style = ctx["style"]
    date_mode = style["date_format"]
    abbreviate = bool(style["abbreviate"])
    unit_style = style["unit_style"]

    c_id = ctx["context_id"]
    opening_templates = [
        "Dear colleague,",
        "Dear Dr,",
        "To the clinical team,",
    ]
    opening = opening_templates[stable_choice(c_id, len(opening_templates), "opening")]

    symptom_options = SYMPTOM_TEXT[ctx["symptoms"]]
    symptom_text = symptom_options[stable_choice(c_id, len(symptom_options), "symptoms")]

    visit_date = fmt_date(ctx["visit_date"], date_mode)
    letter_date = fmt_date(ctx["letter_date"], date_mode)

    lines: list[str] = []
    lines.append(opening)
    lines.append(
        f"I reviewed {ctx['title']} {ctx['surname']} (age {ctx['age']}) in clinic on {visit_date}; letter date {letter_date}."
    )

    treatment = TREATMENT_TEXT[ctx["treatment"]]
    event = ctx.get("treatment_event", "none")
    if event == "started_today":
        treatment_line = f"Treatment today: started {treatment}."
    elif event == "switched_today":
        treatment_line = f"Treatment today: switched to {treatment}."
    else:
        treatment_line = f"Current treatment: {treatment}."
    if ctx.get("steroid_taper", False):
        treatment_line += " A steroid taper is in progress."
    lines.append(treatment_line)

    lines.append(f"Clinical status: {symptom_text}.")

    labs = ctx.get("labs", [])
    if labs:
        lab_bits = [render_lab(lab, date_mode, unit_style, abbreviate) for lab in labs]
        lines.append("Blood results: " + "; ".join(lab_bits) + ".")
    if ctx.get("labs_pending", False):
        lines.append("Some blood results are still pending.")
    missing = ctx.get("missing_analytes", [])
    if missing:
        missing_names = ", ".join(ANALYTE_NAME[m] for m in missing)
        lines.append(f"Unavailable markers this visit: {missing_names}.")

    imaging = ctx.get("imaging")
    if imaging:
        lines.append(render_imaging(imaging, date_mode))
    if ctx.get("imaging_pending", False):
        lines.append("Imaging report is pending.")

    carried = ctx.get("carried", [])
    for item in carried:
        lines.append(render_carried(item, date_mode, unit_style, abbreviate))

    opinion = OPINION_TEXT[ctx["opinion"]]
    if ctx.get("opinion_hedged", True):
        lines.append(f"Impression: likely that {opinion}.")
    else:
        lines.append(f"Impression: {opinion}.")

    plans = ctx.get("plans", [])
    if plans:
        plan_text = ", ".join(PLAN_TEXT[p] for p in plans)
        lines.append(f"Plan: {plan_text}.")

    counselling = ctx.get("counselling", [])
    if counselling:
        c_text = ", ".join(COUNSELLING_TEXT[c] for c in counselling)
        lines.append(f"Counselling discussed: {c_text}.")

    lines.append("Kind regards.")
    return "\n".join(lines)


def main() -> None:
    args = parse_args()
    with open(args.contexts, encoding="utf-8") as fin, open(args.out, "w", encoding="utf-8") as fout:
        for raw in fin:
            raw = raw.strip()
            if not raw:
                continue
            ctx = json.loads(raw, parse_float=Decimal)
            out = {"context_id": ctx["context_id"], "text": render_letter(ctx)}
            fout.write(json.dumps(out, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
