"""The MCP server at /mcp (lane M): stateless streamable HTTP behind bearer-token auth.

Frozen interface: sprint-7.md, Interface 7. With `SDRVIZ_MCP_ENABLED=false`: a 404 app and a null lifespan.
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


class _NotFound:
    """A class, not a function: Starlette would call a plain function as a request handler."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            await PlainTextResponse("Not Found", status_code=404)(scope, receive, send)


@asynccontextmanager
async def _null_lifespan():
    yield


def build_mcp_app(get_runtime: Callable[[], Runtime], settings: Settings) -> McpMount:
    if not settings.mcp_enabled:
        return McpMount(app=_NotFound(), lifespan=_null_lifespan)

    from .auth import BearerTokenMiddleware
    from .server import MAX_BODY_BYTES, build_server, transport_security

    live: list[ASGIApp] = []  # the SDK app of the running lifespan (its session manager can be entered only once)

    @asynccontextmanager
    async def lifespan():
        server = build_server(get_runtime)
        live.append(
            server.streamable_http_app(
                streamable_http_path="/",
                json_response=True,
                stateless_http=True,
                max_request_body_size=MAX_BODY_BYTES,
                transport_security=transport_security(settings.public_url),
            )
        )
        try:
            async with server.session_manager.run():
                yield
        finally:
            live.clear()

    async def at_root(scope: Scope, receive: Receive, send: Send) -> None:
        """Serve /mcp and /mcp/ alike: the inner app has one route, at its root."""
        if scope["method"] != "POST":  # stateless: no server-initiated stream (a GET would be held open) or session
            await PlainTextResponse("Method Not Allowed", status_code=405, headers={"Allow": "POST"})(
                scope, receive, send
            )
            return
        if not live:
            await PlainTextResponse("MCP is starting", status_code=503)(scope, receive, send)
            return
        await live[0]({**scope, "path": "/", "root_path": ""}, receive, send)

    app = BearerTokenMiddleware(at_root, get_runtime, settings.mcp_calls_per_minute)
    return McpMount(app=app, lifespan=lifespan)
