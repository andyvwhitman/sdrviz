"""Test fixtures: every test gets its own copy of a once-seeded database and a fresh app."""

import os
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import create_schema, make_engine, seed_if_empty
from app.main import create_app

PASSWORD = "test-password"
os.environ.setdefault("SDRVIZ_TRANSCRIBER", "none")  # tests never load a speech model


@pytest.fixture(autouse=True)
def no_anthropic_key(request, monkeypatch):
    """No test reaches the Anthropic API: the key is removed from the environment unless the test is `live_ai`."""
    if request.node.get_closest_marker("live_ai") is None:
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.delenv("SDRVIZ_ANTHROPIC_API_KEY", raising=False)


def pytest_collection_modifyitems(config, items):
    """`live_ai` tests run only when asked for with -m live_ai."""
    if "live_ai" in (config.getoption("-m") or ""):
        return
    skip = pytest.mark.skip(reason="live_ai: run with -m live_ai and a key")
    for item in items:
        if item.get_closest_marker("live_ai"):
            item.add_marker(skip)


@pytest.fixture(scope="session")
def template_db(tmp_path_factory) -> Path:
    settings = Settings()
    path = tmp_path_factory.mktemp("template") / "sdrviz.sqlite"
    engine = make_engine(path)
    create_schema(engine)
    seed_if_empty(engine, settings)
    engine.dispose()  # checkpoints the WAL into the main file
    return path


@pytest.fixture
def settings(template_db, tmp_path) -> Settings:
    db_path = tmp_path / "sdrviz.sqlite"
    shutil.copy(template_db, db_path)
    return Settings(
        password=PASSWORD,
        secret="test-secret",
        db_path=db_path,
        audio_dir=tmp_path / "audio",
        sim_start="14:07:30",
        sim_speed=0.0,  # frozen: tests assert exact moments
        prerender_audio=False,
        transit_sources=[],  # no network in tests
    )


@pytest.fixture
def client(settings):
    """A logged-in client; the sim clock is frozen at 14:07:30 (the `keyed` moment)."""
    with TestClient(create_app(settings)) as test_client:
        response = test_client.post("/api/auth/login", json={"password": PASSWORD})
        assert response.status_code == 204
        yield test_client


@pytest.fixture
def anonymous(settings):
    with TestClient(create_app(settings)) as test_client:
        yield test_client
