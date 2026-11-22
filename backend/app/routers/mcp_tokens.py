"""/api/mcp/tokens: create, list and revoke MCP tokens, admin only (lane M)."""

from fastapi import APIRouter

router = APIRouter(prefix="/mcp/tokens", tags=["mcp"])
