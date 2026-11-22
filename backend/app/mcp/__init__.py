"""The MCP server at /mcp (lane M). Until then: a 404 app and a lifespan that does nothing.

Frozen interface: sprint-7.md, Interface 7.
"""

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass

from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from ..config import Settings
from ..runtime import Runtime


@dataclass
class McpMount:
    app: ASGIApp  # mounted at /mcp; a 404 app when mcp_enabled is False
    lifespan: Callable[[], AbstractAsyncContextManager[None]]


async def _not_found(scope: Scope, receive: Receive, send: Send) -> None:
    await PlainTextResponse("Not Found", status_code=404)(scope, receive, send)


@asynccontextmanager
async def _null_lifespan():
    yield


def build_mcp_app(get_runtime: Callable[[], Runtime], settings: Settings) -> McpMount:
    return McpMount(app=_not_found, lifespan=_null_lifespan)
