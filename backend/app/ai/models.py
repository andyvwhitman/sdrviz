"""The AI tables: conversations, digests, spend and MCP tokens. All datetimes are naive UTC, as elsewhere."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


class AiConversation(SQLModel, table=True):
    __tablename__ = "ai_conversation"

    id: str = Field(primary_key=True)  # uuid4 hex
    owner: str = Field(index=True)  # request.session["ai_owner"]
    role: str  # viewer | admin at creation
    title: str = ""  # first 60 characters of the first question
    model: str
    prompt_version: str
    turns: int = 0
    created_at: datetime
    updated_at: datetime = Field(index=True)


class AiMessage(SQLModel, table=True):
    __tablename__ = "ai_message"

    id: int | None = Field(default=None, primary_key=True)
    conversation_id: str = Field(foreign_key="ai_conversation.id", index=True)
    seq: int  # 0, 1, 2 ... in API order
    role: str  # user | assistant | system
    content: Any = Field(sa_column=Column(JSON))  # API content, verbatim (str or list of blocks)
    citations: list | None = Field(default=None, sa_column=Column(JSON))  # on the turn's final assistant message
    created_at: datetime


class AiDigest(SQLModel, table=True):
    __tablename__ = "ai_digest"

    id: int | None = Field(default=None, primary_key=True)
    window_hours: int = Field(index=True)
    since: datetime
    until: datetime = Field(index=True)
    generated_at: datetime
    state: str  # done | quiet | failed
    body: dict | None = Field(default=None, sa_column=Column(JSON))  # headline, topics, quality_note
    stats: dict | None = Field(default=None, sa_column=Column(JSON))
    input_hash: str = ""
    model: str = ""
    error: str = ""
    cost_usd: float = 0.0


class AiUsage(SQLModel, table=True):
    __tablename__ = "ai_usage"

    id: int | None = Field(default=None, primary_key=True)
    at: datetime = Field(index=True)
    kind: str  # chat | digest
    model: str
    conversation_id: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float = 0.0


class McpToken(SQLModel, table=True):
    __tablename__ = "mcp_token"

    id: int | None = Field(default=None, primary_key=True)
    name: str
    prefix: str  # first 16 characters, for display
    sha256: str = Field(unique=True, index=True)
    created_at: datetime
    last_used_at: datetime | None = None
    expires_at: datetime | None = None
