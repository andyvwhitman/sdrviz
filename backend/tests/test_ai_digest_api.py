"""GET and POST /api/ai/digest against a fake digest generator (sprint 7, lane B)."""

import threading
from datetime import UTC, datetime, timedelta

from sqlmodel import select

from app.ai.models import AiDigest, AiUsage
from app.db import open_session

from .ai_helpers import admin, digest_data, digests, fake_now, make_client, viewer  # noqa: F401


def post(client, window=1):
    return client.post("/api/ai/digest", json={"window": window})


def stored(client, model):
    with open_session(client.app.state.rt.db) as session:
        return session.exec(select(model)).all()


def test_post_stores_and_returns_a_digest_and_get_serves_it(viewer, digests):
    assert viewer.get("/api/ai/digest?window=1").status_code == 404
    response = post(viewer)
    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "done" and body["window_hours"] == 1 and body["fresh"] is True
    assert body["headline"] == "Slow order near CP Landover" and body["topics"][0]["recording_ids"] == [1]
    assert body["model"] == "claude-opus-5-5" and body["stats"]["used"] == 10 and body["age_s"] < 5
    assert body["since"].endswith(("-04:00", "-05:00"))
    assert digests.calls == 1
    recordings = [{"id": 1, "time": "14:03", "freq": "amtk-k-tower", "label": "K TOWER"}]
    assert body["topics"][0]["recordings"] == recordings  # decision 99: served as stored
    got = viewer.get("/api/ai/digest?window=1").json()
    assert got["topics"][0]["recordings"] == recordings
    assert got == body | {"age_s": got["age_s"]}
    assert viewer.get("/api/ai/digest?window=3").status_code == 404  # windows are separate
    usage = stored(viewer, AiUsage)
    assert len(usage) == 1 and usage[0].kind == "digest" and usage[0].cost_usd > 0
    assert digests.calls == 1  # GET never calls Claude


def test_second_post_within_fifteen_minutes_makes_no_call(viewer, digests):
    first = post(viewer).json()
    digests.data = digest_data(input_hash="hash-b")  # even with new input
    assert post(viewer).json()["id"] == first["id"]
    assert digests.calls == 1


def test_after_fifteen_minutes_same_input_makes_no_call_but_changed_input_does(viewer, digests):
    first = post(viewer).json()
    fake_now(viewer, datetime.now(UTC) + timedelta(minutes=16))
    again = post(viewer).json()
    assert digests.calls == 1 and again["id"] == first["id"] and again["fresh"] is True
    fake_now(viewer, datetime.now(UTC) + timedelta(minutes=40))
    digests.data = digest_data(input_hash="hash-b")
    third = post(viewer).json()
    assert digests.calls == 2 and third["id"] != first["id"]
    assert viewer.get("/api/ai/digest?window=1").json()["id"] == third["id"]


def test_fewer_than_three_usable_rows_is_quiet_with_no_call(viewer, digests):
    digests.data = digest_data(used=2)
    body = post(viewer).json()
    assert body["state"] == "quiet" and body["headline"] == "Quiet: 2 usable transmissions" and body["topics"] == []
    assert digests.calls == 0 and stored(viewer, AiUsage) == []
    assert viewer.get("/api/ai/digest?window=1").json()["state"] == "quiet"


def test_a_failure_keeps_serving_the_last_good_digest_as_stale(viewer, digests):
    good = post(viewer).json()
    fake_now(viewer, datetime.now(UTC) + timedelta(minutes=30))
    digests.data = digest_data(input_hash="hash-b")
    digests.fail = True
    stale = post(viewer)
    assert stale.status_code == 200
    assert stale.json()["id"] == good["id"] and stale.json()["fresh"] is False
    assert [d.state for d in stored(viewer, AiDigest)] == ["done", "failed"]
    got = viewer.get("/api/ai/digest?window=1").json()
    assert got["id"] == good["id"] and got["fresh"] is False
    assert digests.calls == 2
    assert post(viewer).json()["id"] == good["id"] and digests.calls == 2  # no hammering after a failure
    fake_now(viewer, datetime.now(UTC) + timedelta(minutes=33))
    digests.fail = False
    assert post(viewer).json()["id"] != good["id"] and digests.calls == 3


def test_a_failure_with_nothing_stored_is_502(viewer, digests):
    digests.fail = True
    response = post(viewer)
    assert response.status_code == 502 and response.json()["code"] == "digest_failed"
    assert viewer.get("/api/ai/digest?window=1").status_code == 404  # a failed row is never served


def test_two_concurrent_posts_make_one_call(viewer, digests):
    digests.delay = 0.3
    results = []
    threads = [threading.Thread(target=lambda: results.append(post(viewer))) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert [r.status_code for r in results] == [200, 200]
    assert results[0].json()["id"] == results[1].json()["id"]
    assert digests.calls == 1


def test_bad_windows_are_422(viewer, digests):
    assert post(viewer, 2).status_code == 422
    assert viewer.get("/api/ai/digest?window=2").status_code == 422
    assert viewer.get("/api/ai/digest").status_code == 422
    assert digests.calls == 0


def test_viewers_can_make_digests_even_when_chat_is_admin_only(settings, digests):
    with make_client(settings, ai_chat_viewers=False) as client:
        assert post(client).status_code == 200


def test_old_digests_are_swept_with_the_conversations(viewer, digests, monkeypatch):
    post(viewer)
    assert len(stored(viewer, AiDigest)) == 1
    from app.ai import conversations

    with open_session(viewer.app.state.rt.db) as session:
        conversations.sweep(session, datetime.now(UTC) + timedelta(days=31), 30)
    assert stored(viewer, AiDigest) == []
