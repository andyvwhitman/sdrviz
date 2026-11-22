"""AI status, auth and the AI-off behaviour (sprint 7, lane B)."""

from app.ai.chat import ChatEvent

from .ai_helpers import ADMIN_PASSWORD, admin, ask, make_client, turns, viewer  # noqa: F401


def test_anonymous_is_refused_everywhere(anonymous):
    assert anonymous.get("/api/ai/status").status_code == 401
    assert anonymous.post("/api/ai/chat", json={"text": "hi"}).status_code == 401
    assert anonymous.get("/api/ai/conversations").status_code == 401
    assert anonymous.get("/api/ai/digest?window=1").status_code == 401
    assert anonymous.post("/api/ai/digest", json={"window": 1}).status_code == 401
    assert anonymous.get("/api/ai/usage").status_code == 401


def test_no_key_means_ai_off_and_the_rest_unchanged(settings):
    with make_client(settings, key=False) as client:
        status = client.get("/api/ai/status").json()
        assert status["enabled"] is False and status["reason"] == "no_api_key"
        assert status["chat"] is False and status["chat_reason"] == "no_api_key"
        assert status["digest_reason"] == "no_api_key"
        response = ask(client)
        assert response.status_code == 503 and response.json()["code"] == "ai_off"
        assert "detail" in response.json()
        response = client.post("/api/ai/digest", json={"window": 1})
        assert response.status_code == 503 and response.json()["code"] == "ai_off"
        response = client.get("/api/ai/digest?window=1")
        assert response.status_code == 404 and response.json()["code"] == "no_digest"
        assert client.get("/api/ai/conversations").json() == []
        assert client.get("/api/system").status_code == 200


def test_status_shape_and_spend_by_role(viewer, admin):
    seen = viewer.get("/api/ai/status").json()
    assert seen["enabled"] is True and seen["reason"] is None
    assert seen["chat"] is True and seen["digest"] is True
    assert seen["windows"] == [1, 3] and seen["fresh_min"] == 15
    assert seen["model"] == "claude-opus-5-5" and seen["mcp"]["enabled"] is True
    assert seen["spend"] is None
    spend = admin.get("/api/ai/status").json()["spend"]
    assert spend["chat_usd"] == 0 and spend["chat_limit_usd"] == 2.0 and spend["digest_limit_usd"] == 1.0
    assert spend["resets_at"].endswith(("-04:00", "-05:00")) and "T00:00:00" in spend["resets_at"]


def test_viewers_off(settings):
    with make_client(settings, ai_chat_viewers=False) as viewer_client:
        status = viewer_client.get("/api/ai/status").json()
        assert status["chat"] is False and status["chat_reason"] == "viewers_off"
        assert status["digest"] is True
        response = ask(viewer_client)
        assert response.status_code == 403 and response.json()["code"] == "chat_not_allowed"
    with make_client(settings, ADMIN_PASSWORD, ai_chat_viewers=False) as admin_client:
        assert admin_client.get("/api/ai/status").json()["chat"] is True


def test_usage_is_admin_only(viewer, admin):
    assert viewer.get("/api/ai/usage").status_code == 403
    assert admin.get("/api/ai/usage").json() == {"days": []}


def test_bad_key_from_the_engine_turns_ai_off(viewer, turns):
    turns.events = [ChatEvent("error", {"code": "bad_api_key", "message": "no"})]
    assert ask(viewer).status_code == 200
    status = viewer.get("/api/ai/status").json()
    assert status["enabled"] is False and status["reason"] == "bad_api_key"
    assert ask(viewer).json()["code"] == "ai_off"


def test_cross_origin_post_is_refused(viewer):
    response = viewer.post("/api/ai/chat", json={"text": "hi"}, headers={"Origin": "https://evil.example"})
    assert response.status_code == 403


def test_mcp_url_follows_the_public_url(settings):
    with make_client(settings, public_url="http://staging.example.org:8100/") as client:
        assert client.get("/api/ai/status").json()["mcp"]["url"] == "http://staging.example.org:8100/mcp"
