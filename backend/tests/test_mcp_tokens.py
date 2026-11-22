"""MCP tokens: creation shows the secret once, only its hash is stored, revocation is immediate, admin only."""

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app.ai.models import McpToken
from app.db import open_session
from app.main import create_app
from app.mcp.tokens import TOKEN_PREFIX, hash_token

from .conftest import PASSWORD

ADMIN_PASSWORD = "admin-password-1"
URL = "/api/mcp/tokens"


def logged_in(settings, password):
    """A client with one lifespan (the MCP session manager can be entered once per app)."""
    app = create_app(settings.model_copy(update={"admin_password": ADMIN_PASSWORD}))
    with TestClient(app, base_url="http://localhost:8100") as client:
        assert client.post("/api/auth/login", json={"password": password}).status_code == 204
        yield client


@pytest.fixture
def admin(settings):
    yield from logged_in(settings, ADMIN_PASSWORD)


@pytest.fixture
def viewer(settings):
    yield from logged_in(settings, PASSWORD)


def test_create_returns_the_secret_once_and_stores_only_its_hash(admin):
    response = admin.post(URL, json={"name": "laptop", "expires_days": 30})
    assert response.status_code == 201
    body = response.json()
    secret = body["token"]
    assert secret.startswith(TOKEN_PREFIX) and len(secret) >= len(TOKEN_PREFIX) + 43  # 256 bits, urlsafe
    assert body["prefix"] == secret[:16] and body["expires_at"]
    with open_session(admin.app.state.rt.db) as session:
        row = session.exec(select(McpToken)).one()
        assert row.sha256 == hash_token(secret)
        assert secret not in {str(v) for v in row.model_dump().values()}


def test_list_never_contains_the_secret(admin):
    secret = admin.post(URL, json={"name": "a", "expires_days": None}).json()["token"]
    listed = admin.get(URL)
    assert listed.status_code == 200
    assert secret not in listed.text
    assert "sha256" not in listed.text
    [item] = listed.json()
    assert set(item) == {"id", "name", "prefix", "created_at", "last_used_at", "expires_at"}
    assert item["expires_at"] is None and item["last_used_at"] is None


def test_delete_revokes_at_once(admin):
    created = admin.post(URL, json={"name": "a", "expires_days": None}).json()
    headers = {"Accept": "application/json, text/event-stream", "Authorization": f"Bearer {created['token']}"}
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    assert admin.post("/mcp", json=call, headers=headers).status_code == 200
    assert admin.delete(f"{URL}/{created['id']}").status_code == 204
    assert admin.post("/mcp", json=call, headers=headers).status_code == 401
    assert admin.get(URL).json() == []
    assert admin.delete(f"{URL}/{created['id']}").status_code == 404


@pytest.mark.parametrize("body", [{"name": ""}, {"name": "x" * 61}, {"name": "ok", "expires_days": 7}, {}])
def test_bad_create_bodies_are_422(admin, body):
    assert admin.post(URL, json=body).status_code == 422


def test_viewer_gets_403_on_all_three_routes(viewer):
    assert viewer.get(URL).status_code == 403
    assert viewer.post(URL, json={"name": "x"}).status_code == 403
    assert viewer.delete(f"{URL}/1").status_code == 403


def test_anonymous_gets_401(settings):
    with TestClient(create_app(settings)) as client:
        assert client.get(URL).status_code == 401
