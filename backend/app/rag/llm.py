"""Pluggable text generation. Retrieval and citations never depend on which provider is used."""
from __future__ import annotations

import logging
import re
import time

import httpx

from ..core.config import settings


log = logging.getLogger("constitution")


class LLMError(Exception):
    pass


class LLM:
    name = "none"

    def generate(self, system: str, prompt: str, max_tokens: int = 700) -> str:
        raise NotImplementedError

    def _post(self, url: str, body: dict, headers: dict | None = None) -> dict:
        try:
            r = httpx.post(url, json=body, headers=headers, timeout=settings.llm_timeout if isinstance(self, Ollama) else settings.llm_hosted_timeout)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError as e:
            raise LLMError(f"{self.name} returned HTTP {e.response.status_code}") from e
        except httpx.HTTPError as e:
            raise LLMError(f"{self.name} is not reachable ({type(e).__name__})") from e


class Ollama(LLM):
    def __init__(self, model: str = ""):
        self.model = model or settings.llm_model or "gemma3:4b"
        self.name = f"ollama/{self.model}"
        # as a fallback it stays local: LLM_BASE_URL then belongs to the hosted service
        self.url = ((not model and settings.llm_base_url) or "http://127.0.0.1:11434").rstrip("/")

    def generate(self, system, prompt, max_tokens=700):
        d = self._post(f"{self.url}/api/chat", {
            "model": self.model, "stream": False, "options": {"temperature": 0.1, "num_predict": max_tokens, "num_ctx": 8192},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
        return d["message"]["content"].strip()


class Anthropic(LLM):
    def __init__(self, model: str):
        self.model = model
        self.name = f"anthropic/{self.model}"
        self.url = (settings.llm_base_url or "https://api.anthropic.com").rstrip("/")

    def generate(self, system, prompt, max_tokens=700):
        d = self._post(f"{self.url}/v1/messages", {"model": self.model, "max_tokens": max(max_tokens, 2000), "system": system,
                                                   "messages": [{"role": "user", "content": prompt}]},
                       {"x-api-key": settings.llm_api_key, "anthropic-version": "2023-06-01"})
        return "".join(b.get("text", "") for b in d["content"]).strip()


class OpenAICompatible(LLM):
    def __init__(self, model: str):
        self.model = model
        self.name = f"hosted/{self.model}"
        self.url = (settings.llm_base_url or "https://api.openai.com/v1").rstrip("/")

    def generate(self, system, prompt, max_tokens=700):
        d = self._post(f"{self.url}/chat/completions", {"model": self.model, "max_tokens": max(max_tokens, 4000), "temperature": 0,  # thinking counts as output
                       **({"reasoning_effort": settings.llm_reasoning_effort} if settings.llm_reasoning_effort else {}),
                       "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]},
                       {"Authorization": f"Bearer {settings.llm_api_key}"})
        text = (d.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        text = re.sub(r"<(think|thought|thinking)>.*?</\1>", "", text, flags=re.S).strip()
        if not text:
            raise LLMError(f"{self.name} returned an empty answer")
        return text


class Chain(LLM):
    """Models in order of preference. One that fails is passed over for a minute, so that readers do not wait for it again.
    `name` says which of them wrote the last text."""
    PAUSE = 60
    _until: dict[str, float] = {}  # shared by all requests of this process

    def __init__(self, models: list[LLM]):
        self.models, self.name = models, models[0].name

    def generate(self, system, prompt, max_tokens=700):
        now = time.monotonic()
        ready = [m for m in self.models if self._until.get(m.name, 0) <= now] or self.models[-1:]
        for m in ready:
            try:
                text = m.generate(system, prompt, max_tokens)
                self.name = m.name
                return text
            except LLMError as e:
                log.warning("language model passed over", extra={"fields": {"model": m.name, "reason": str(e)}})
                self._until[m.name] = now + self.PAUSE
                last = e
        raise last


def _models() -> list[LLM]:
    kinds = {"anthropic": Anthropic, "openai": OpenAICompatible}
    if settings.llm_provider == "none":
        return []
    if settings.llm_provider == "ollama":
        return [Ollama()]
    if settings.llm_provider not in kinds:
        raise LLMError(f"Unknown LLM_PROVIDER {settings.llm_provider!r}")
    hosted = [kinds[settings.llm_provider](name.strip()) for name in settings.llm_model.split(",") if name.strip()]
    return hosted + ([Ollama(settings.llm_fallback_model)] if settings.llm_fallback_model else [])


def get_llm() -> LLM | None:
    models = _models()
    return Chain(models) if len(models) > 1 else models[0] if models else None


def get_selector() -> LLM | None:
    """The model that points at sentences. When hosted models are set up but busy, the best matches are shown at once
    instead of waiting for the local model, which has to be loaded first."""
    return get_note_writer() or get_llm()


def get_note_writer() -> LLM | None:
    """The models allowed to write study notes that are kept. Small local models misread articles in ways the checks do not
    catch (seen with gemma3:4b on Articles 63 and 101), so only hosted ones may, with no local stand-in."""
    hosted = [m for m in _models() if not isinstance(m, Ollama)]
    return Chain(hosted) if hosted else None
