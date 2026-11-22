"""/mcp over HTTP: bearer auth, limits, the off switch and the walls around it (lane M)."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app.ai.models import McpToken
from app.config import Settings
from app.db import open_session
from app.main import create_app
from app.mcp.server import transport_security
from app.mcp.tokens import create_token, delete_token, utc_now
from app.queries.registry import TOOLS

MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}},
}
LIST = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}


def make_http(settings: Settings):
    return TestClient(create_app(settings), base_url="http://localhost:8100")


@pytest.fixture
def http(settings):
    with make_http(settings) as client:
        yield client


def issue(http, name="t", days=None):
    with open_session(http.app.state.rt.db) as session:
        row, plaintext = create_token(session, name, days)
        return row.id, plaintext


def post(http, token: str | None, body: dict = LIST, path: str = "/mcp"):
    headers = dict(MCP_HEADERS)
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    return http.post(path, json=body, headers=headers)


def test_no_header_is_401_with_www_authenticate(http):
    response = post(http, None)
    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Bearer")


@pytest.mark.parametrize("token", ["", "nonsense", "sdrviz_mcp_" + "x" * 43])
def test_bad_token_is_401(http, token):
    assert post(http, token).status_code == 401


def test_other_auth_schemes_are_401(http):
    _, token = issue(http)
    response = http.post("/mcp", json=LIST, headers={**MCP_HEADERS, "Authorization": f"Basic {token}"})
    assert response.status_code == 401


def test_expired_token_is_401(http):
    token_id, token = issue(http, days=30)
    with open_session(http.app.state.rt.db) as session:
        row = session.get(McpToken, token_id)
        row.expires_at = utc_now() - timedelta(seconds=1)
        session.add(row)
        session.commit()
    assert post(http, token).status_code == 401


def test_deleted_token_is_401_at_once(http):
    token_id, token = issue(http)
    assert post(http, token).status_code == 200
    with open_session(http.app.state.rt.db) as session:
        assert delete_token(session, token_id)
    assert post(http, token).status_code == 401


def test_valid_token_initializes_and_lists_tools_at_exactly_mcp(http):
    _, token = issue(http)
    init = post(http, token, INIT)
    assert init.status_code == 200
    assert init.json()["result"]["serverInfo"]["name"] == "sdrviz"
    listed = post(http, token)
    assert listed.status_code == 200
    assert [t["name"] for t in listed.json()["result"]["tools"]] == list(TOOLS)


def test_mcp_with_a_trailing_slash_also_works(http):
    _, token = issue(http)
    assert post(http, token, path="/mcp/").status_code == 200


def test_valid_call_stamps_last_used(http):
    token_id, token = issue(http)
    assert post(http, token).status_code == 200
    with open_session(http.app.state.rt.db) as session:
        assert session.get(McpToken, token_id).last_used_at is not None


def test_the_61st_call_in_a_minute_is_429(http):
    _, token = issue(http)
    assert [post(http, token).status_code for _ in range(60)] == [200] * 60
    over = post(http, token)
    assert over.status_code == 429
    assert int(over.headers["retry-after"]) >= 1


def test_rate_limit_is_per_token(http):
    _, first = issue(http, "a")
    _, second = issue(http, "b")
    for _ in range(60):
        post(http, first)
    assert post(http, first).status_code == 429
    assert post(http, second).status_code == 200


def test_five_bad_tokens_from_one_address_then_429(http):
    _, good = issue(http)
    assert [post(http, "bad").status_code for _ in range(5)] == [401] * 5
    assert post(http, "bad").status_code == 429
    assert post(http, good).status_code == 429  # the address is blocked, whatever it sends


def test_disabled_switch_is_404(settings):
    settings.mcp_enabled = False
    with make_http(settings) as http:
        assert post(http, "anything").status_code == 404
        assert post(http, "anything", path="/mcp/").status_code == 404


def test_wrong_host_is_refused_by_transport_security(http):
    _, token = issue(http)
    response = http.post(
        "/mcp", json=LIST, headers={**MCP_HEADERS, "Authorization": f"Bearer {token}", "Host": "evil.example"}
    )
    assert response.status_code in (400, 421)


def test_public_host_is_allowed_by_transport_security():
    security = transport_security("https://dispatch.example.org")
    assert "dispatch.example.org" in security.allowed_hosts
    assert "https://dispatch.example.org" in security.allowed_origins


def test_mcp_token_does_not_open_the_api(http):
    _, token = issue(http)
    headers = {"Authorization": f"Bearer {token}"}
    assert http.get("/api/recordings", headers=headers).status_code == 401
    assert http.get("/api/mcp/tokens", headers=headers).status_code == 401
    assert http.get("/api/nodes", headers=headers).status_code == 401


def test_mcp_never_reaches_admin_routes(http):
    """Whatever follows /mcp is ignored: the MCP app has one endpoint and no route into /api."""
    _, token = issue(http)
    headers = {**MCP_HEADERS, "Authorization": f"Bearer {token}"}
    for path in ("/mcp/api/nodes", "/mcp/api/mcp/tokens"):
        response = http.post(path, json={"name": "x"}, headers=headers)
        assert "sdrviz_mcp_" not in response.text
    with open_session(http.app.state.rt.db) as session:
        assert len(session.exec(select(McpToken)).all()) == 1  # only the one issued here


def test_get_on_the_endpoint_does_not_open_a_stream(http):
    """Stateless server: no server-initiated stream, so a GET answers at once (405), not by hanging."""
    _, token = issue(http)
    response = http.get("/mcp", headers={"Accept": "text/event-stream", "Authorization": f"Bearer {token}"})
    assert response.status_code == 405
