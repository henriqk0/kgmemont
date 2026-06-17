"""Tests for the FastAPI application."""

from __future__ import annotations

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("OPENROUTER_API_KEY", "test-placeholder")
os.environ.setdefault("NEO4J_USER", "neo4j")
os.environ.setdefault("NEO4J_PASSWORD", "test")

from app.main import app


@pytest.fixture(autouse=True)
def mock_neo4j():
    mock_driver = MagicMock()
    with (
        patch("app.main.connect_database", new_callable=AsyncMock),
        patch("app.main.close_database", new_callable=AsyncMock),
        patch("app.main.run_migrations", new_callable=AsyncMock),
        patch("app.core.database.get_driver", return_value=mock_driver),
        patch("app.repositories.base.get_driver", return_value=mock_driver),
    ):
        yield


client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "neo4j" in data
    assert "version" in data


def test_ingest_rex_sync(sample_rex_payload):
    response = client.post(
        "/api/v1/ingest/rex?mode=sync",
        json=sample_rex_payload,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "completed"


def test_ingest_rex_async(sample_rex_payload):
    response = client.post(
        "/api/v1/ingest/rex",
        json=sample_rex_payload,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "queued"


def test_ingest_rex_invalid_payload():
    response = client.post(
        "/api/v1/ingest/rex",
        json={"invalid": True},
    )
    assert response.status_code == 422
