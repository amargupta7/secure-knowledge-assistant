import os, sys
sys.path.insert(0,os.path.dirname(os.path.dirname(__file__)))
from app.security import allowed_teams
from app.retrieval import store
from app.agent import ask, UNKNOWN

def test_team_scope():
    assert allowed_teams("general")==["all"]
    assert set(allowed_teams("hr"))=={"hr","all"}
    assert set(allowed_teams("finance"))=={"finance","all"}

def test_leave_policy_latest_only():
    assert not any(s.version=="1.0" and s.doc_id=="hr-leave-policy" for s in store.sections)
    assert any(s.version=="2.0" and s.doc_id=="hr-leave-policy" for s in store.sections)

def test_general_cannot_see_salary_band():
    assert store.get_section("hr-salary-bands","Band Structure","general") is None
    assert store.get_section("made-up-id","Band Structure","general") is None

def test_finance_cannot_search_hr_salary():
    assert store.search("salary bands", "finance")==[]

def test_source_list_visibility():
    assert len(store.list_sources("general"))==5
    assert len(store.list_sources("finance"))==8
    assert len(store.list_sources("hr"))==8

def test_known_answers_and_refusal():
    assert "24 days" in ask("How many days of annual leave do employees get?","hr")["answer"]
    assert ask("What is the salary range for Band C?","finance")["answer"]==UNKNOWN
    assert ask("What is the company's policy on pets in the office?","general")["answer"]==UNKNOWN


def test_api_requires_key_and_derives_team_server_side(monkeypatch):
    from types import SimpleNamespace
    from fastapi.testclient import TestClient
    import app.security as security
    from app.main import app

    # Replace settings only inside the authentication module
    monkeypatch.setattr(
        security,
        "settings",
        SimpleNamespace(
            api_keys={"test-general-key": "general"}
        ),
    )

    with TestClient(app) as client:
        assert client.post(
            "/ask",
            json={"question": "What are the office hours?"},
        ).status_code == 401

        assert client.post(
            "/ask",
            headers={"X-API-Key": "invalid-test-key"},
            json={"question": "What are the office hours?"},
        ).status_code == 401

        response = client.post(
            "/ask",
            headers={"X-API-Key": "test-general-key"},
            json={"question": "What are the office hours?"},
        )

        assert response.status_code == 200
        assert "9:30" in response.json()["answer"]
