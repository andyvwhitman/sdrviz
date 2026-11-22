"""/api/mcp/tokens: create, list and revoke MCP tokens, admin only (lane M). main.py applies the ADMIN dependency."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlmodel import select

from ..ai.models import McpToken
from ..deps import DB
from ..mcp.tokens import create_token, delete_token

router = APIRouter(prefix="/mcp/tokens", tags=["mcp"])


class TokenIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    expires_days: Literal[30, 90, 365] | None = None


class TokenOut(BaseModel):
    id: int
    name: str
    prefix: str
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime | None


class TokenCreated(BaseModel):
    id: int
    name: str
    prefix: str
    token: str  # the only time the secret is sent
    expires_at: datetime | None


@router.get("", response_model=list[TokenOut])
def list_tokens(session: DB) -> list[McpToken]:
    return list(session.exec(select(McpToken).order_by(McpToken.created_at.desc())))


@router.post("", status_code=201, response_model=TokenCreated)
def create(body: TokenIn, session: DB) -> TokenCreated:
    row, plaintext = create_token(session, body.name.strip(), body.expires_days)
    return TokenCreated(id=row.id, name=row.name, prefix=row.prefix, token=plaintext, expires_at=row.expires_at)


@router.delete("/{token_id}", status_code=204)
def revoke(token_id: int, session: DB) -> Response:
    if not delete_token(session, token_id):
        raise HTTPException(status_code=404, detail="No such token")
    return Response(status_code=204)
