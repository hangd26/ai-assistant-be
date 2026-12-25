from __future__ import annotations

from app.services import llm_extraction


def test_get_llm_does_not_pass_unsupported_temperature(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class FakeChatOpenAI:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    monkeypatch.setattr(llm_extraction, "ChatOpenAI", FakeChatOpenAI)

    llm_extraction.get_llm()

    assert captured["model"] == llm_extraction.settings.OPENAI_MODEL
    assert "temperature" not in captured