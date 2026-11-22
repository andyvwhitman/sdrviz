"""/api/ai: status, chat (SSE), conversations and the digest (lane B). Frozen interface: sprint-7.md, Interface 6."""

from fastapi import APIRouter

router = APIRouter(prefix="/ai", tags=["ai"])
