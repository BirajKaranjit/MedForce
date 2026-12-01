from __future__ import annotations

import pytest

from m3v.config.settings import Settings, SettingsError


def test_defaults_are_offline_and_need_no_credentials() -> None:
    s = Settings.from_env({})
    assert (s.renderer, s.extractor, s.llm_mode) == ("template", "rules", "replay")
    assert s.hf_model is None
    assert not {f for f in Settings.model_fields if f in {"api_key", "auth_token", "access_token", "bearer_token", "password"}}


def test_env_overrides() -> None:
    s = Settings.from_env({"M3V_RENDERER": "hf_local", "M3V_HF_MODEL": "org/model", "M3V_HF_REVISION": "abc123"})
    assert s.renderer == "hf_local" and s.hf_model == "org/model"


def test_hf_local_requires_a_model() -> None:
    with pytest.raises(SettingsError):
        Settings.from_env({"M3V_EXTRACTOR": "hf_local"})


def test_model_requires_pinned_revision() -> None:
    with pytest.raises(SettingsError):
        Settings.from_env({"M3V_HF_MODEL": "org/model"})


def test_invalid_value_is_an_actionable_error() -> None:
    with pytest.raises(SettingsError):
        Settings.from_env({"M3V_RENDERER": "gpt"})
