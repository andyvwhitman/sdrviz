"""Stored conversations: the API messages verbatim, replayed into the next turn, and their display form."""

import uuid
from datetime import datetime, timedelta

from sqlmodel import Session, col, delete, select

from ..timeutil import local_iso
from .models import AiConversation, AiDigest, AiMessage

MAX_LISTED = 50
TITLE_CHARS = 60


def new_fields(owner: str, role: str, text: str, model: str, prompt_version: str, now: datetime) -> dict:
    """The columns of a conversation that is not stored yet: it is written with its first finished turn, so a
    question that fails leaves no empty conversation behind (aware UTC `now`)."""
    return {
        "id": uuid.uuid4().hex,
        "owner": owner,
        "role": role,
        "title": text.strip()[:TITLE_CHARS],
        "model": model,
        "prompt_version": prompt_version,
        "created_at": now,
        "updated_at": now,
    }


def sweep(session: Session, now: datetime, retention_days: int) -> int:
    """Delete conversations (with their messages) and digests older than the retention. Returns the count."""
    cutoff = now - timedelta(days=retention_days)
    old = session.exec(select(AiConversation.id).where(col(AiConversation.updated_at) < cutoff)).all()
    if old:
        session.exec(delete(AiMessage).where(col(AiMessage.conversation_id).in_(old)))
        session.exec(delete(AiConversation).where(col(AiConversation.id).in_(old)))
    session.exec(delete(AiDigest).where(col(AiDigest.generated_at) < cutoff))
    session.commit()
    return len(old)


def get_owned(session: Session, conversation_id: str, owner: str | None) -> AiConversation | None:
    """The conversation, or None when it does not exist or belongs to another browser."""
    conversation = session.get(AiConversation, conversation_id)
    if conversation is None or owner is None or conversation.owner != owner:
        return None
    return conversation


def history(session: Session, conversation_id: str) -> list[dict]:
    """The stored messages, oldest first, as the API takes them."""
    rows = session.exec(
        select(AiMessage).where(AiMessage.conversation_id == conversation_id).order_by(col(AiMessage.seq))
    ).all()
    return [{"role": row.role, "content": row.content} for row in rows]


def store_turn(
    session: Session,
    conversation_id: str,
    fields: dict | None,
    new_messages: list[dict],
    citations: list | None,
    now: datetime,
) -> AiConversation:
    """Store a finished turn (append only): the messages in order, the citations on the last assistant message.
    `fields` creates the conversation when this is its first turn."""
    conversation = session.get(AiConversation, conversation_id)
    if conversation is None:
        conversation = AiConversation(**(fields or {}))
        session.add(conversation)
        session.flush()
    last = session.exec(
        select(AiMessage.seq)
        .where(AiMessage.conversation_id == conversation.id)
        .order_by(col(AiMessage.seq).desc())
        .limit(1)
    ).first()
    first_seq = 0 if last is None else last + 1
    last_assistant = max((i for i, m in enumerate(new_messages) if m["role"] == "assistant"), default=None)
    for i, message in enumerate(new_messages):
        session.add(
            AiMessage(
                conversation_id=conversation.id,
                seq=first_seq + i,
                role=message["role"],
                content=message["content"],
                citations=citations if i == last_assistant else None,
                created_at=now,
            )
        )
    conversation.turns += 1
    conversation.updated_at = now
    session.add(conversation)
    return conversation


def delete_conversation(session: Session, conversation: AiConversation) -> None:
    session.exec(delete(AiMessage).where(col(AiMessage.conversation_id) == conversation.id))
    session.delete(conversation)
    session.commit()


def list_for(session: Session, owner: str | None) -> list[dict]:
    """This browser's conversations, newest first, at most 50."""
    if owner is None:
        return []
    rows = session.exec(
        select(AiConversation)
        .where(AiConversation.owner == owner)
        .order_by(col(AiConversation.updated_at).desc())
        .limit(MAX_LISTED)
    ).all()
    return [
        {
            "id": c.id,
            "title": c.title,
            "created_at": local_iso(c.created_at),
            "updated_at": local_iso(c.updated_at),
            "turns": c.turns,
        }
        for c in rows
    ]


def _text_of(content) -> str:
    """The text blocks of a message's content joined (thinking and tool blocks left out)."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    return "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")


def _is_tool_result(content) -> bool:
    return isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content)


def display(session: Session, conversation: AiConversation) -> dict:
    """User and assistant text only. All the assistant text of one question is one message; tool traffic, thinking
    and system messages are left out."""
    rows = session.exec(
        select(AiMessage).where(AiMessage.conversation_id == conversation.id).order_by(col(AiMessage.seq))
    ).all()
    messages: list[dict] = []
    for row in rows:
        if row.role == "user" and not _is_tool_result(row.content):
            messages.append(
                {
                    "role": "user",
                    "text": _text_of(row.content),
                    "citations": [],
                    "created_at": local_iso(row.created_at),
                }
            )
        elif row.role == "assistant":
            if not messages or messages[-1]["role"] != "assistant":
                messages.append(
                    {"role": "assistant", "text": "", "citations": [], "created_at": local_iso(row.created_at)}
                )
            messages[-1]["text"] += _text_of(row.content)
            if row.citations:
                messages[-1]["citations"] = row.citations
    return {
        "id": conversation.id,
        "title": conversation.title,
        "created_at": local_iso(conversation.created_at),
        "messages": messages,
    }
