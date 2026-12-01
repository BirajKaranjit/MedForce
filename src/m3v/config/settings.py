"""Provider-agnostic runtime settings from environment variables (ADR-005).

Defaults need no API key, no network and no model download. A hosted provider can be added
later as another implementation that reads its own credentials from the environment; nothing
in the core depends on it.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator


class SettingsError(ValueError):
    """Raised for invalid or inconsistent settings, with an actionable message."""


class Settings(BaseModel):
    """Runtime switches. Defaults are fully offline and deterministic."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    renderer: Literal["template", "hf_local", "external_file"] = "template"
    extractor: Literal["rules", "hf_local"] = "rules"
    llm_mode: Literal["live", "record", "replay"] = "replay"
    hf_model: str | None = None
    hf_revision: str | None = None
    hf_device: Literal["cpu", "cuda"] = "cpu"
    hf_max_new_tokens: int = 120
    hf_max_time_s: float = 12.0

    @model_validator(mode="after")
    def _consistent(self) -> Settings:
        if self.hf_model and not self.hf_revision:
            raise ValueError("M3V_HF_MODEL requires M3V_HF_REVISION (pinned revision hash)")
        if "hf_local" in (self.renderer, self.extractor) and not self.hf_model:
            raise ValueError("renderer/extractor 'hf_local' requires M3V_HF_MODEL")
        return self

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Settings:
        """Build settings from ``M3V_*`` variables (defaults if unset).

        Raises:
            SettingsError: on invalid values or inconsistent combinations.
        """
        env = os.environ if environ is None else environ
        mapping = {
            "renderer": "M3V_RENDERER",
            "extractor": "M3V_EXTRACTOR",
            "llm_mode": "M3V_LLM_MODE",
            "hf_model": "M3V_HF_MODEL",
            "hf_revision": "M3V_HF_REVISION",
            "hf_device": "M3V_HF_DEVICE",
            "hf_max_new_tokens": "M3V_HF_MAX_NEW_TOKENS",
            "hf_max_time_s": "M3V_HF_MAX_TIME_S",
        }
        raw = {field: env[name] for field, name in mapping.items() if env.get(name)}
        try:
            return cls.model_validate(raw)
        except ValidationError as exc:
            raise SettingsError(str(exc)) from exc
