from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.main import app

client = TestClient(app)


def test_live():
    assert client.get("/api/v1/health/live").json() == {"status": "ok"}


def test_ready_hides_details_when_database_is_down():
    error = OperationalError("SELECT 1", {}, Exception("secret detail"))
    with patch("app.main.engine.connect", side_effect=error):
        response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert "secret" not in response.text
