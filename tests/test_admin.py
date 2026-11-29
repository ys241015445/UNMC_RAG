import asyncio
import csv
import io

import pytest
from fastapi.testclient import TestClient

from app.conversations.store import InMemoryConversationStore
from app.main import app
from app.rag.conversation_store import InMemoryChatHistory


@pytest.fixture
def isolated_stores():
    previous_study = app.state.memory_store
    previous_home = getattr(app.state, "chat_history_store", None)
    previous_pool = getattr(app.state, "db_pool", None)
    study = InMemoryConversationStore()
    home = InMemoryChatHistory()
    app.state.memory_store = study
    app.state.chat_history_store = home
    app.state.db_pool = None
    yield study, home
    app.state.memory_store = previous_study
    app.state.chat_history_store = previous_home
    app.state.db_pool = previous_pool


def test_admin_page_is_linked_from_settings_not_participant_pages() -> None:
    client = TestClient(app)
    admin = client.get("/admin")
    assert admin.status_code == 200
    assert "text/html" in admin.headers["content-type"]
    assert "Conversations" in admin.text
    assert 'id="export-btn"' in admin.text
    assert "Export interactions" in admin.text
    assert "/static/admin.js" in admin.text
    assert 'href="/setting"' in admin.text

    settings = client.get("/setting")
    assert 'href="/admin"' in settings.text

    for path in ("/", "/k7q2", "/m3x9", "/p8d4", "/t5w1"):
        page = client.get(path)
        assert page.status_code == 200
        assert 'href="/admin"' not in page.text


def test_admin_lists_every_user_id_and_exports_interactions(isolated_stores) -> None:
    study, home = isolated_stores

    async def seed() -> str:
        session = await study.create_session(
            school_email="ada",
            condition_id="LL",
            entry_path="k7q2",
            opening_message="Hello from the study.",
        )
        await study.append_message(
            session_id=session.id,
            school_email="ada",
            condition_id="LL",
            entry_path="k7q2",
            role="user",
            content="When is graduation?",
            status="received",
            reason="",
            layer="",
            citations=[],
        )
        await home.save_conversation(
            "bob",
            "c_home_1",
            "Visa letter",
            [{"role": "user", "content": "Need a visa letter"}],
        )
        return session.id

    session_id = asyncio.run(seed())
    client = TestClient(app)

    listed = client.get("/api/v1/admin/users")
    assert listed.status_code == 200
    users = {row["user_id"]: row for row in listed.json()["users"]}
    assert set(users) == {"ada", "bob"}
    assert users["ada"]["thread_count"] == 1
    assert users["ada"]["message_count"] == 2
    assert users["ada"]["threads"][0]["source"] == "study"
    assert users["ada"]["threads"][0]["condition_id"] == "LL"
    assert users["ada"]["threads"][0]["entry_path"] == "k7q2"
    assert users["bob"]["threads"][0]["source"] == "home"
    assert users["bob"]["threads"][0]["title"] == "Visa letter"

    study_thread = client.get(f"/api/v1/admin/threads/study/{session_id}")
    assert study_thread.status_code == 200
    assert [message["content"] for message in study_thread.json()["messages"]] == [
        "Hello from the study.",
        "When is graduation?",
    ]

    home_thread = client.get("/api/v1/admin/threads/home/c_home_1")
    assert home_thread.status_code == 200
    assert home_thread.json()["messages"][0]["content"] == "Need a visa letter"

    missing = client.get("/api/v1/admin/threads/study/not-a-session")
    assert missing.status_code == 404
    assert client.get("/api/v1/admin/threads/other/c_home_1").status_code == 404

    exported = client.get("/api/v1/admin/export")
    assert exported.status_code == 200
    assert "text/csv" in exported.headers["content-type"]
    assert 'filename="interactions.csv"' in exported.headers["content-disposition"]
    table = list(csv.DictReader(io.StringIO(exported.text.lstrip("\ufeff"))))
    contents = {(row["user_id"], row["role"], row["content"]) for row in table}
    assert ("ada", "assistant", "Hello from the study.") in contents
    assert ("ada", "user", "When is graduation?") in contents
    assert ("bob", "user", "Need a visa letter") in contents
    ada_user = next(row for row in table if row["content"] == "When is graduation?")
    assert ada_user["source"] == "study"
    assert ada_user["condition_id"] == "LL"
    assert ada_user["entry_path"] == "k7q2"
    assert ada_user["seq"] == "2"
