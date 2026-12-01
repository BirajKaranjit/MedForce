"""Provider-agnostic runtime settings from environment variables (ADR-005).

Defaults need no API key, no network and no model download. A hosted provider can be added
later as another implementation that reads its own credentials from the environment; nothing
in the core depends on it.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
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

        If no explicit mapping is supplied, values are loaded from ``.env`` and then
        overridden by real process environment variables. This keeps the normal project
        offline while allowing local Hugging Face settings without a credentials package.

        Raises:
            SettingsError: on invalid values or inconsistent combinations.
        """
        if environ is None:
            env_values: dict[str, str] = {}
            env_file = Path(__file__).resolve().parents[3] / ".env"
            if env_file.is_file():
                for raw_line in env_file.read_text(encoding="utf-8").splitlines():
                    line = raw_line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, value = line.split("=", 1)
                    key = key.strip()
                    if key.startswith("M3V_"):
                        value = value.strip()
                        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                            value = value[1:-1]
                        env_values[key] = value
            env_values.update({key: value for key, value in os.environ.items() if key.startswith("M3V_")})
            env = env_values
        else:
            env = dict(environ)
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
