import os

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app

client = TestClient(app)


@pytest.mark.skipif(
    not os.getenv("DATABASE_URL"),
    reason="DATABASE_URL is required for the PostgreSQL integration test",
)
def test_database_health_endpoint_connects() -> None:
    response = client.get("/db-health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}
