from collections import Counter

import pytest
from helpers import add_user, signed_in
from sqlalchemy import select

from app.demo import add_demo_data
from app.models import Incident, Role

PASSWORD = "for the demo only"


def test_demo_data_fills_the_dashboard(client, db):
    assert add_demo_data(db, PASSWORD) == 45
    incidents = db.scalars(select(Incident).order_by(Incident.id)).all()
    created = [incident.created_at for incident in incidents]
    assert created == sorted(created)
    statuses = Counter(incident.status for incident in incidents)
    assert statuses["closed"] == 33
    assert statuses.keys() == {"closed", "new", "in_progress", "on_hold"}
    assert {"met", "missed"} <= {incident.sla for incident in incidents}

    login = {"email": "vikram.shah@demo.example.com", "password": PASSWORD}
    assert client.post("/api/v1/auth/login", json=login).status_code == 200
    data = client.get("/api/v1/dashboard").json()
    assert data["open"] > 0
    assert data["sla_met_percent"] > 70

    detail = client.get(f"/api/v1/incidents/{incidents[0].id}").json()
    assert detail["history"][0]["action"] == "incident.created"


def test_demo_data_is_added_only_once(client, db):
    add_demo_data(db, PASSWORD)
    with pytest.raises(ValueError, match="already"):
        add_demo_data(db, PASSWORD)
    admin = signed_in(add_user(db, "boss@example.com", Role.ADMIN))
    assert admin.get("/api/v1/users").json()["total"] == 10
