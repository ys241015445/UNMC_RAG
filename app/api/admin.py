"""Researcher view of every user id and the interactions stored for it."""

import csv
import io
from collections import defaultdict
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import Response

from app.conversations.store import (
    MessageRecord,
    SessionRecord,
    resolve_conversation_store,
)
from app.rag.conversation_store import ConversationStore as HomeConversationStore
from app.rag.conversation_store import InMemoryChatHistory

_EXPORT_COLUMNS = (
    "user_id",
    "source",
    "thread_id",
    "condition_id",
    "entry_path",
    "title",
    "seq",
    "role",
    "content",
    "status",
    "reason",
    "layer",
    "created_at",
    "thread_updated_at",
)


def create_admin_router() -> APIRouter:
    router = APIRouter(prefix="/api/v1/admin")

    @router.get("/users")
    async def list_users(request: Request) -> dict[str, Any]:
        study = resolve_conversation_store(request)
        sessions = await study.list_all_sessions()
        counts = await study.list_message_counts()
        home_rows = await _home_store(request).list_all()
        return {"users": _users_payload(sessions, counts, home_rows)}

    @router.get("/threads/{source}/{thread_id}")
    async def read_thread(source: str, thread_id: str, request: Request) -> dict[str, Any]:
        if source == "study":
            store = resolve_conversation_store(request)
            session = await store.get_session(thread_id)
            if session is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Conversation not found",
                )
            messages = await store.list_messages(session.id)
            return _study_thread(session, messages)
        if source == "home":
            for conversation in await _home_store(request).list_all():
                if str(conversation.get("id")) == thread_id:
                    return _home_thread(conversation)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found",
            )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )

    @router.get("/export")
    async def export_interactions(request: Request) -> Response:
        sessions, study_messages, home_rows = await _load_records(request)
        rows = _interaction_rows(sessions, study_messages, home_rows)
        buffer = io.StringIO()
        buffer.write("\ufeff")
        writer = csv.DictWriter(buffer, fieldnames=_EXPORT_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _csv_cell(row.get(key, "")) for key in _EXPORT_COLUMNS})
        return Response(
            content=buffer.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="interactions.csv"'},
        )

    return router


def _home_store(request: Request) -> HomeConversationStore | InMemoryChatHistory:
    pool = getattr(request.app.state, "db_pool", None)
    if pool is not None:
        return HomeConversationStore(pool)
    store = getattr(request.app.state, "chat_history_store", None)
    if store is None:
        store = InMemoryChatHistory()
        request.app.state.chat_history_store = store
    return store


async def _load_records(
    request: Request,
) -> tuple[list[SessionRecord], list[MessageRecord], list[dict[str, Any]]]:
    study = resolve_conversation_store(request)
    sessions = await study.list_all_sessions()
    messages = await study.list_all_messages()
    home_rows = await _home_store(request).list_all()
    return sessions, messages, home_rows


def _users_payload(
    sessions: list[SessionRecord],
    message_counts: dict[str, int],
    home_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    users: dict[str, dict[str, Any]] = {}

    def bucket(user_id: str) -> dict[str, Any]:
        row = users.get(user_id)
        if row is None:
            row = {"user_id": user_id, "threads": []}
            users[user_id] = row
        return row

    for session in sessions:
        bucket(session.school_email)["threads"].append(
            {
                "source": "study",
                "id": session.id,
                "condition_id": session.condition_id,
                "entry_path": session.entry_path,
                "title": "",
                "message_count": message_counts.get(session.id, 0),
                "created_at": _iso(session.created_at),
                "updated_at": _iso(session.updated_at),
            }
        )

    for conversation in home_rows:
        user_id = str(conversation.get("user_id") or "").strip()
        if not user_id:
            continue
        raw_messages = conversation.get("messages")
        bucket(user_id)["threads"].append(
            {
                "source": "home",
                "id": str(conversation.get("id") or ""),
                "condition_id": "",
                "entry_path": "",
                "title": str(conversation.get("title") or ""),
                "message_count": len(raw_messages) if isinstance(raw_messages, list) else 0,
                "created_at": _iso(
                    conversation.get("created_at") or conversation.get("updated_at")
                ),
                "updated_at": _iso(conversation.get("updated_at")),
            }
        )

    listed = list(users.values())
    for user in listed:
        user["threads"].sort(key=lambda thread: str(thread["updated_at"]), reverse=True)
        user["thread_count"] = len(user["threads"])
        user["message_count"] = sum(int(thread["message_count"]) for thread in user["threads"])
        user["updated_at"] = user["threads"][0]["updated_at"] if user["threads"] else ""
    listed.sort(key=lambda user: str(user["updated_at"]), reverse=True)
    return listed


def _study_thread(session: SessionRecord, messages: list[MessageRecord]) -> dict[str, Any]:
    return {
        "source": "study",
        "id": session.id,
        "user_id": session.school_email,
        "condition_id": session.condition_id,
        "entry_path": session.entry_path,
        "title": "",
        "created_at": _iso(session.created_at),
        "updated_at": _iso(session.updated_at),
        "messages": [
            {
                "role": message.role,
                "content": message.content,
                "status": message.status,
                "reason": message.reason,
                "layer": message.layer,
                "created_at": _iso(message.created_at),
                "citations": [dict(item) for item in message.citations],
            }
            for message in messages
        ],
    }


def _home_thread(conversation: dict[str, Any]) -> dict[str, Any]:
    raw_messages = conversation.get("messages")
    messages = raw_messages if isinstance(raw_messages, list) else []
    return {
        "source": "home",
        "id": str(conversation.get("id") or ""),
        "user_id": str(conversation.get("user_id") or ""),
        "condition_id": "",
        "entry_path": "",
        "title": str(conversation.get("title") or ""),
        "created_at": _iso(conversation.get("created_at") or conversation.get("updated_at")),
        "updated_at": _iso(conversation.get("updated_at")),
        "messages": [_home_message(message) for message in messages if isinstance(message, dict)],
    }


def _home_message(message: dict[str, Any]) -> dict[str, Any]:
    citations = message.get("citations")
    return {
        "role": str(message.get("role") or ""),
        "content": str(message.get("content") or ""),
        "status": str(message.get("status") or ""),
        "reason": str(message.get("reason") or ""),
        "layer": str(message.get("layer") or ""),
        "created_at": "",
        "citations": citations if isinstance(citations, list) else [],
    }


def _interaction_rows(
    sessions: list[SessionRecord],
    study_messages: list[MessageRecord],
    home_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    grouped: dict[str, list[MessageRecord]] = defaultdict(list)
    for message in study_messages:
        grouped[message.session_id].append(message)

    rows: list[dict[str, Any]] = []
    for session in sessions:
        updated_at = _iso(session.updated_at)
        for seq, message in enumerate(grouped.get(session.id, []), start=1):
            rows.append(
                {
                    "user_id": session.school_email,
                    "source": "study",
                    "thread_id": session.id,
                    "condition_id": session.condition_id,
                    "entry_path": session.entry_path,
                    "title": "",
                    "seq": seq,
                    "role": message.role,
                    "content": message.content,
                    "status": message.status,
                    "reason": message.reason,
                    "layer": message.layer,
                    "created_at": _iso(message.created_at),
                    "thread_updated_at": updated_at,
                }
            )

    for conversation in home_rows:
        raw_messages = conversation.get("messages")
        messages = raw_messages if isinstance(raw_messages, list) else []
        updated_at = _iso(conversation.get("updated_at"))
        seq = 0
        for message in messages:
            if not isinstance(message, dict):
                continue
            seq += 1
            rows.append(
                {
                    "user_id": str(conversation.get("user_id") or ""),
                    "source": "home",
                    "thread_id": str(conversation.get("id") or ""),
                    "condition_id": "",
                    "entry_path": "",
                    "title": str(conversation.get("title") or ""),
                    "seq": seq,
                    "role": str(message.get("role") or ""),
                    "content": str(message.get("content") or ""),
                    "status": str(message.get("status") or ""),
                    "reason": str(message.get("reason") or ""),
                    "layer": str(message.get("layer") or ""),
                    "created_at": "",
                    "thread_updated_at": updated_at,
                }
            )

    rows.sort(
        key=lambda row: (
            str(row["user_id"]),
            str(row["source"]),
            str(row["thread_id"]),
            int(row["seq"]),
        )
    )
    return rows


def _iso(value: datetime | str | None) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    if value is None:
        return ""
    return str(value)


def _csv_cell(value: object) -> str:
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text
