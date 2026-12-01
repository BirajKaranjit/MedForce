"""Local-model letter renderer (optional realism stress test; the assignment's LLM-written letters).

Writes a clinic letter from the PUBLIC render context only. Every call goes through
:class:`LLMClient`, so prompts and raw outputs are recorded and replayable without a model or key.
Output is validated: every number the facts contain must appear in the text; otherwise the
letter is rejected (never silently accepted).
"""

from __future__ import annotations

import json
import re

from m3v.llm.client import LLMClient, LLMRequest
from m3v.views.letters.context import RenderContext
from m3v.views.letters.template import fmt_date, fmt_lab


class RenderValidationError(ValueError):
    """The model output dropped or altered a required number."""


def facts_for_prompt(ctx: RenderContext) -> dict[str, object]:
    """Plain-language facts the letter must contain (numbers already formatted as to be quoted)."""
    st = ctx.style
    return {
        "patient": f"{ctx.title} {ctx.surname}, age {ctx.age}, ileal Crohn's disease",
        "visit_date": fmt_date(ctx.visit_date, st),
        "treatment": ctx.treatment,
        "treatment_event": ctx.treatment_event,
        "steroid_taper": ctx.steroid_taper,
        "symptoms": ctx.symptoms,
        "blood_results": [
            f"{lf.analyte.value}: {fmt_lab(lf, st)} (collected {fmt_date(lf.collected_on, st)})" for lf in ctx.labs
        ],
        "blood_results_pending": ctx.labs_pending,
        "not_reported": [a.value for a in ctx.missing_analytes],
        "mre": None
        if ctx.imaging is None
        else f"MRE {fmt_date(ctx.imaging.acquired_on, st)}: terminal ileal wall {ctx.imaging.wall_mm:.0f} mm, "
        f"{'active inflammation' if ctx.imaging.active else 'no active inflammation'}, oedema {ctx.imaging.oedema}, stricture {ctx.imaging.stricture}",
        "mre_report_awaited": ctx.imaging_pending,
        "earlier_findings_to_mention": [
            (
                f"{c.lab.analyte.value} {fmt_lab(c.lab, st)} on {fmt_date(c.original_date, st)}"
                if c.kind == "lab" and c.lab
                else f"MRE wall {c.imaging.wall_mm:.0f} mm, {'active' if c.imaging.active else 'no active inflammation'}"
                if c.imaging
                else ""
            )
            + ("" if c.present_as == "dated" else " (state it without its date, as if current)")
            for c in ctx.carried
        ],
        "clinician_opinion": ctx.opinion,
        "opinion_style": "hedged" if ctx.opinion_hedged else "stated as fact",
        "plans": list(ctx.plans),
        "counselling": list(ctx.counselling),
    }


def build_prompt(ctx: RenderContext) -> str:
    return (
        "You are a hospital gastroenterology consultant writing a clinic letter to the patient's GP. "
        "Write one realistic letter of 120-220 words in plain UK clinical style, with a salutation and sign-off. "
        "Use EVERY number, date and unit below exactly as given; do not invent any other result. "
        "Mention opinions, plans and counselling naturally. Output only the letter text.\n\nFACTS (JSON):\n"
        + json.dumps(facts_for_prompt(ctx), indent=1, ensure_ascii=False)
    )


def required_numbers(ctx: RenderContext) -> list[str]:
    nums: list[str] = []
    for lab in ctx.labs:
        nums.append(f"{lab.value:.{lab.decimals}f}")
    if ctx.imaging is not None:
        nums.append(f"{ctx.imaging.wall_mm:.0f}")
    return nums


def validate_letter(ctx: RenderContext, text: str) -> None:
    """Raise :class:`RenderValidationError` unless every required number appears in ``text``."""
    tokens = set(re.findall(r"\d+(?:\.\d+)?", text))
    missing = [n for n in required_numbers(ctx) if n not in tokens]
    if missing or len(text.split()) < 40:
        raise RenderValidationError(f"letter {ctx.context_id}: missing numbers {missing} or too short")


def render_hf(ctx: RenderContext, client: LLMClient, model: str, revision: str) -> str:
    """Render one letter through the client (record/replay aware) and validate it."""
    resp = client.complete(
        LLMRequest(
            purpose=f"letter:{ctx.context_id}",
            prompt=build_prompt(ctx),
            model=model,
            revision=revision,
            params={"temperature": 0.0, "max_new_tokens": 120, "max_time_s": 12.0},
        )
    )
    validate_letter(ctx, resp.text)
    return resp.text
