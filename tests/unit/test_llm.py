from __future__ import annotations

from pathlib import Path

import pytest

from m3v.config.params import load_preset, preset_values
from m3v.generate.fault_profile import load_profile
from m3v.generate.patient import generate_patient
from m3v.llm.client import LLMClient, LLMRequest, MissingReplayError
from m3v.views.letters.hf_renderer import (
    RenderValidationError,
    build_prompt,
    render_hf,
    required_numbers,
    validate_letter,
)

ROOT = Path(__file__).resolve().parents[2]


class FakeGen:
    """A stand-in model: echoes the required numbers in a plausible letter (no model needed)."""

    def __init__(self, drop: bool = False) -> None:
        self.calls, self.drop = 0, drop

    def generate(self, request: LLMRequest) -> str:
        self.calls += 1
        nums = [] if self.drop else __import__("re").findall(r"\((?:collected)[^)]*\)|:\s([<>]?\s?\d+(?:\.\d+)?)", request.prompt)
        body = (
            "Dear Dr Smith, I reviewed the patient today. "
            + " ".join(f"The result was {n}." for n in nums if n)
            + " "
            + request.prompt[-400:].replace("{", "").replace("}", "")
        )
        return body + " Yours sincerely, Dr Example. " * 3


def _ctx():  # type: ignore[no-untyped-def]
    v = preset_values(load_preset(ROOT / "configs" / "patients" / "crohn_ileal_default.yaml"))
    gp = generate_patient(v, load_profile(ROOT / "configs" / "faults" / "clean.yaml"), 5, 0, "Pllm000")
    return next(c for c in gp.contexts if c.labs)


def test_record_then_replay_needs_no_generator(tmp_path: Path) -> None:
    req = LLMRequest(purpose="t", prompt="hello", model="m", revision="r1")
    gen = FakeGen()
    rec = LLMClient(tmp_path, "record", gen)  # type: ignore[arg-type]
    first = rec.complete(req)
    again = LLMClient(tmp_path, "replay").complete(req)  # no generator, no key, no model
    assert again == first and gen.calls == 1
    with pytest.raises(MissingReplayError):
        LLMClient(tmp_path, "replay").complete(req.model_copy(update={"prompt": "other"}))
    with pytest.raises(MissingReplayError):
        LLMClient(tmp_path, "replay").complete(req.model_copy(update={"revision": "r2"}))  # pinned revision is part of the key


def test_live_and_record_modes_need_a_generator(tmp_path: Path) -> None:
    for mode in ("live", "record"):
        with pytest.raises(ValueError):
            LLMClient(tmp_path, mode)  # type: ignore[arg-type]


def test_prompt_contains_numbers_but_no_hidden_state() -> None:
    ctx = _ctx()
    prompt = build_prompt(ctx)
    assert all(n in prompt for n in required_numbers(ctx))
    for forbidden in ("latent", "activity_a", "fibrosis", "fault", "injected", "seed", "truth"):
        assert forbidden not in prompt.lower()


def test_validation_rejects_dropped_or_altered_numbers(tmp_path: Path) -> None:
    ctx = _ctx()
    nums = " ".join(required_numbers(ctx))
    ok = "Dear Dr Smith, " + "I saw the patient and reviewed everything carefully today. " * 6 + nums
    validate_letter(ctx, ok)
    with pytest.raises(RenderValidationError):
        validate_letter(ctx, "Dear Dr Smith, " + "I saw the patient and reviewed everything. " * 8)

    class Bad:
        def generate(self, request: LLMRequest) -> str:
            return "Dear Dr Smith, " + "Nothing numeric here at all, just prose. " * 10

    with pytest.raises(RenderValidationError):
        render_hf(ctx, LLMClient(tmp_path, "record", Bad()), "m", "r")  # type: ignore[arg-type]


def test_render_hf_round_trip_with_a_fake_generator(tmp_path: Path) -> None:
    ctx = _ctx()
    nums = " ".join(required_numbers(ctx))

    class Good:
        def generate(self, request: LLMRequest) -> str:
            return "Dear Dr Smith, " + "I reviewed the patient and the results are as follows. " * 6 + nums

    text = render_hf(ctx, LLMClient(tmp_path, "record", Good()), "org/model", "rev1")  # type: ignore[arg-type]
    assert render_hf(ctx, LLMClient(tmp_path, "replay"), "org/model", "rev1") == text
