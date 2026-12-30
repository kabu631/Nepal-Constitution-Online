"""Which model answers, with invented models."""
import pytest

from backend.app.core.config import settings
from backend.app.rag import llm


class Busy(llm.LLM):
    name = "hosted"

    def generate(self, *a, **k):
        raise llm.LLMError("hosted returned HTTP 429")


class Local(llm.LLM):
    name = "local"

    def generate(self, *a, **k):
        return "written locally"


@pytest.fixture(autouse=True)
def fresh():
    llm.Chain._until.clear()


def test_the_next_model_takes_over_is_named_and_the_failed_one_rests():
    calls = []

    class Counted(Busy):
        def generate(self, *a, **k):
            calls.append(1)
            return super().generate()
    both = llm.Chain([Counted(), Local()])
    assert both.generate("", "") == "written locally" and both.name == "local"
    assert both.generate("", "") == "written locally" and len(calls) == 1


def test_an_error_is_reported_when_every_model_fails():
    with pytest.raises(llm.LLMError):
        llm.Chain([Busy()]).generate("", "")


def test_hosted_reply_is_cleaned_of_thinking_and_never_empty(monkeypatch):
    model = llm.OpenAICompatible("m")
    reply = lambda text: monkeypatch.setattr(model, "_post", lambda *a, **k: {"choices": [{"message": {"content": text}}]})
    reply("<thought>let me see</thought>\nFive years.")
    assert model.generate("", "") == "Five years."
    reply(None)
    with pytest.raises(llm.LLMError):
        model.generate("", "")


def test_order_of_models_and_who_may_write_notes(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "llm_model", "small")
    assert isinstance(llm.get_llm(), llm.Ollama) and llm.get_note_writer() is None
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "llm_model", "big, medium")
    monkeypatch.setattr(settings, "llm_fallback_model", "small")
    assert [m.name for m in llm.get_llm().models] == ["hosted/big", "hosted/medium", "ollama/small"]
    assert "11434" in llm.get_llm().models[-1].url
    assert [m.name for m in llm.get_note_writer().models] == ["hosted/big", "hosted/medium"]
