"""MCP bearer tokens: `sdrviz_mcp_` + 256 random bits, stored only as a SHA-256 hash (Interface 7)."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlmodel import Session, select

from ..ai.models import McpToken

TOKEN_PREFIX = "sdrviz_mcp_"
PREFIX_LENGTH = 16  # characters kept for display
LAST_USED_EVERY = timedelta(minutes=1)  # last_used_at is stamped at most this often


def utc_now() -> datetime:
    """Aware UTC: this SQLModel stores and returns timezone-aware datetimes (it rejects naive ones)."""
    return datetime.now(UTC)


def hash_token(plaintext: str) -> str:
    """Plain SHA-256 is right here: the secret is 256 random bits, not a password."""
    return hashlib.sha256(plaintext.encode()).hexdigest()


def create_token(session: Session, name: str, expires_days: int | None) -> tuple[McpToken, str]:
    """The row and the plaintext, which is returned once and never stored."""
    plaintext = TOKEN_PREFIX + secrets.token_urlsafe(32)
    now = utc_now()
    row = McpToken(
        name=name,
        prefix=plaintext[:PREFIX_LENGTH],
        sha256=hash_token(plaintext),
        created_at=now,
        expires_at=now + timedelta(days=expires_days) if expires_days else None,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row, plaintext


def verify_token(session: Session, plaintext: str, now: datetime) -> McpToken | None:
    """The live token behind this plaintext (not deleted, not expired), or None. A naive `now` is read as UTC."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    if not plaintext.startswith(TOKEN_PREFIX):
        return None
    digest = hash_token(plaintext)
    row = session.exec(select(McpToken).where(McpToken.sha256 == digest)).first()
    if row is None or not secrets.compare_digest(row.sha256, digest):
        return None
    if row.expires_at is not None and row.expires_at <= now:
        return None
    if row.last_used_at is None or now - row.last_used_at >= LAST_USED_EVERY:
        row.last_used_at = now
        session.add(row)
        session.commit()
        session.refresh(row)
    return row


def delete_token(session: Session, token_id: int) -> bool:
    """Revoke: the row goes, so the token stops working at once."""
    row = session.get(McpToken, token_id)
    if row is None:
        return False
    session.delete(row)
    session.commit()
    return True
