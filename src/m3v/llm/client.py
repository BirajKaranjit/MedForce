"""Model client with live / record / replay modes.

Every model call is keyed by the SHA-256 of its canonical request (prompt, model, pinned
revision, parameters). ``record`` stores request and raw response; ``replay`` needs neither a
model nor a key. A real generator (local Hugging Face model or a hosted provider) is just an
object with ``generate(request) -> str``; nothing in the core depends on one.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict


class MissingReplayError(RuntimeError):
    """Replay mode found no recorded response for a request."""


class LLMRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    purpose: str
    prompt: str
    model: str
    revision: str
    params: dict[str, float | int | str] = {}

    def key(self) -> str:
        blob = json.dumps(self.model_dump(), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class LLMResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str
    model: str
    revision: str


class Generator(Protocol):
    """Anything that can turn a request into text (local model, hosted API, test fake)."""

    def generate(self, request: LLMRequest) -> str: ...


class LLMClient:
    """Cache-backed client. ``cache_dir`` holds one JSON file per request key."""

    def __init__(
        self,
        cache_dir: Path,
        mode: Literal["live", "record", "replay"] = "replay",
        generator: Generator | None = None,
    ) -> None:
        if mode != "replay" and generator is None:
            raise ValueError(f"mode {mode!r} needs a generator; use replay mode to run without a model or key")
        self.cache_dir, self.mode, self.generator = cache_dir, mode, generator

    def complete(self, request: LLMRequest) -> LLMResponse:
        path = self.cache_dir / f"{request.key()}.json"
        if self.mode == "replay":
            if not path.is_file():
                raise MissingReplayError(
                    f"no recorded response for {request.purpose} ({request.key()[:12]}); run with record mode where a model is available"
                )
            return LLMResponse.model_validate(json.loads(path.read_text(encoding="utf-8"))["response"])
        assert self.generator is not None
        text = self.generator.generate(request)
        response = LLMResponse(text=text, model=request.model, revision=request.revision)
        if self.mode == "record":
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(
                    {"request": request.model_dump(), "response": response.model_dump()},
                    indent=1,
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
        return response


class HFLocalGenerator:
    """Local Hugging Face causal LM (imported lazily; not needed for any default path).

    Not exercised in the default test suite. Run it on a machine with the model available:
    ``M3V_HF_MODEL=<id> M3V_HF_REVISION=<hash> m3v hf-letters ...``.
    """

    def __init__(
        self,
        model_id: str,
        revision: str,
        device: str = "cpu",
        max_new_tokens: int = 120,
        max_time_s: float = 12.0,
    ) -> None:
        self.model_id, self.revision, self.device, self.max_new_tokens, self.max_time_s = (
            model_id,
            revision,
            device,
            max_new_tokens,
            max_time_s,
        )
        self._tok: Any | None = None
        self._model: Any | None = None

    def _load(self) -> None:
        if self._model is not None:
            return
        from transformers import AutoModelForCausalLM, AutoTokenizer  # type: ignore[import-not-found,unused-ignore]

        self._tok = AutoTokenizer.from_pretrained(self.model_id, revision=self.revision)
        self._model = AutoModelForCausalLM.from_pretrained(self.model_id, revision=self.revision).to(self.device)

    def generate(self, request: LLMRequest) -> str:
        self._load()
        assert self._tok is not None and self._model is not None
        req_max_new_tokens = int(request.params.get("max_new_tokens", self.max_new_tokens))
        req_max_time = float(request.params.get("max_time_s", self.max_time_s))
        messages = [{"role": "user", "content": request.prompt}]
        try:
            encoded = self._tok.apply_chat_template(messages, add_generation_prompt=True, return_tensors="pt")
        except Exception:
            # Some tokenizers do not provide a chat template; fall back to plain prompt encoding.
            encoded = self._tok(request.prompt, return_tensors="pt")

        if hasattr(encoded, "to"):
            encoded = encoded.to(self.device)

        if hasattr(encoded, "shape"):
            input_ids = encoded
            out = self._model.generate(
                input_ids,
                max_new_tokens=req_max_new_tokens,
                max_time=req_max_time,
                do_sample=False,
            )
            generated = out[0][input_ids.shape[1] :]
        else:
            # BatchEncoding path (common with newer tokenizers).
            input_ids = encoded["input_ids"]
            attention_mask = encoded.get("attention_mask")
            out = self._model.generate(
                input_ids=input_ids,
                attention_mask=attention_mask,
                max_new_tokens=req_max_new_tokens,
                max_time=req_max_time,
                do_sample=False,
            )
            generated = out[0][input_ids.shape[1] :]

        return str(self._tok.decode(generated, skip_special_tokens=True)).strip()
