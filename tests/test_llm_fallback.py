
from app import llm


def test_openai_has_priority(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    monkeypatch.setattr(
        llm, "_invoke_openai", lambda messages: "OpenAI answer"
    )
    monkeypatch.setattr(
        llm, "_invoke_lm_studio",
        lambda messages: "LM Studio answer"
    )

    answer, provider = llm.generate_answer([], [])

    assert provider == "openai"
    assert answer == "OpenAI answer"


def test_lm_studio_when_openai_key_missing(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    monkeypatch.setattr(
        llm, "_invoke_lm_studio",
        lambda messages: "Local answer"
    )

    answer, provider = llm.generate_answer([], [])

    assert provider == "lm_studio"
    assert answer == "Local answer"


def test_lm_studio_when_openai_fails(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    def fail_openai(messages):
        raise ConnectionError("OpenAI unavailable")

    monkeypatch.setattr(llm, "_invoke_openai", fail_openai)
    monkeypatch.setattr(
        llm, "_invoke_lm_studio",
        lambda messages: "Local answer"
    )

    answer, provider = llm.generate_answer([], [])

    assert provider == "lm_studio"


def test_extractive_when_both_fail(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    def fail(messages):
        raise ConnectionError("Provider unavailable")

    monkeypatch.setattr(llm, "_invoke_openai", fail)
    monkeypatch.setattr(llm, "_invoke_lm_studio", fail)

    docs = [{
        "title": "Leave Policy v2",
        "section": "Annual Leave",
        "doc_id": "hr-leave-policy",
        "content": "Employees receive 24 days of annual leave."
    }]

    answer, provider = llm.generate_answer([], docs)

    assert provider == "extractive"
    assert "24 days" in answer
    assert "Annual Leave" in answer
