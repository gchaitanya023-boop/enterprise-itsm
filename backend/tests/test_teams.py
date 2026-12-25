import pytest
from helpers import add_user, signed_in

from app.core.sla import escalate_overdue
from app.models import Incident, Notification, Role

TEAMS = "/api/v1/teams"
INCIDENTS = "/api/v1/incidents"
NOTIFICATIONS = "/api/v1/notifications"
REPORT = {
    "title": "VPN does not connect",
    "description": "It stops at 80%",
    "category": "network",
    "impact": "person",
    "urgency": "high",
}


@pytest.fixture
def people(client, db):
    return {
        "boss": add_user(db, "boss@example.com", Role.ADMIN, "The Boss"),
        "manager": add_user(db, "manager@example.com", Role.MANAGER, "Vikram"),
        "agent": add_user(db, "agent@example.com", Role.AGENT, "Priya"),
        "ravi": add_user(db, "ravi@example.com", Role.EMPLOYEE, "Ravi"),
    }


@pytest.fixture
def network(people, db):
    """A Network team with one agent, which gets every network incident."""
    boss = signed_in(people["boss"])
    team = boss.post(TEAMS, json={"name": "Network"}).json()
    route = {"category": "network", "team_id": team["id"]}
    assert boss.put(f"{TEAMS}/routes", json=route).status_code == 200
    people["agent"].team_id = team["id"]
    db.commit()
    return team


@pytest.fixture
def incident(people, network):
    return signed_in(people["ravi"]).post(INCIDENTS, json=REPORT).json()


def messages(user):
    items = signed_in(user).get(NOTIFICATIONS).json()["items"]
    return [item["message"].split(":")[0] for item in items]


def update(user, incident, **changes):
    session = signed_in(user)
    path = f"{INCIDENTS}/{incident['id']}"
    latest = session.get(path).json()
    body = {key: latest[key] for key in ("version", "category", "priority", "status")}
    body["assignee_id"] = latest["assignee"] and latest["assignee"]["id"]
    body["team_id"] = latest["team"] and latest["team"]["id"]
    return session.put(path, json=body | changes)


def test_new_incidents_go_to_the_right_team(people, incident, network):
    assert incident["team"] == network
    assert messages(people["agent"]) == ["New for Network"]
    assert messages(people["ravi"]) == []

    agent = signed_in(people["agent"])
    mine = agent.get(INCIDENTS, params={"assigned": "team"}).json()
    assert [item["id"] for item in mine["items"]] == [incident["id"]]
    manager = signed_in(people["manager"])
    assert manager.get(INCIDENTS, params={"assigned": "team"}).json()["total"] == 0


def test_a_category_without_a_route_has_no_team(people, network):
    ravi = signed_in(people["ravi"])
    created = ravi.post(INCIDENTS, json=REPORT | {"category": "email"}).json()
    assert created["team"] is None


def test_everyone_hears_what_concerns_them(people, incident):
    agent, ravi, manager = people["agent"], people["ravi"], people["manager"]
    path = f"{INCIDENTS}/{incident['id']}"

    assert update(manager, incident, assignee_id=agent.id).status_code == 200
    assert messages(agent)[0] == "Assigned to you"

    update(agent, incident, status="in_progress")
    assert messages(ravi) == ["Your incident is now in progress"]

    signed_in(ravi).post(f"{path}/comments", json={"body": "Any news?"})
    assert messages(agent)[0] == "Ravi commented"

    note = {"body": "Old router", "is_internal": True}
    signed_in(manager).post(f"{path}/comments", json=note)
    assert messages(agent)[0] == "Vikram commented"
    assert len(messages(ravi)) == 1  # internal notes stay secret

    update(agent, incident, status="resolved", resolution="Renewed it")
    assert messages(ravi)[0] == "Your incident is now resolved"
    signed_in(ravi).post(f"{path}/close")
    assert messages(agent)[0] == "Closed"


def test_managers_hear_about_escalations(people, incident, db):
    saved = db.get(Incident, incident["id"])
    saved.resolve_due_at = saved.created_at.replace(year=2020)
    db.commit()
    assert escalate_overdue(db.connection()) == 1
    assert messages(people["manager"]) == ["Escalated"]


def test_moving_to_another_team(people, incident):
    boss = signed_in(people["boss"])
    desk = boss.post(TEAMS, json={"name": "Service Desk"}).json()
    moved = update(people["agent"], incident, team_id=desk["id"]).json()
    assert moved["team"]["name"] == "Service Desk"
    assert moved["history"][-1]["details"]["changes"] == {
        "team": ["Network", "Service Desk"]
    }
    assert update(people["agent"], incident, team_id=999999).status_code == 422


def test_reading_notifications(people, incident, db):
    agent, other = signed_in(people["agent"]), signed_in(people["ravi"])
    first = agent.get(NOTIFICATIONS).json()
    assert first["unread"] == 1
    path = f"{NOTIFICATIONS}/{first['items'][0]['id']}/read"
    assert other.post(path).status_code == 404  # not theirs
    assert agent.post(path).status_code == 204
    assert agent.get(NOTIFICATIONS).json()["unread"] == 0

    db.add(
        Notification(
            user_id=people["agent"].id, incident_id=incident["id"], message="Hello"
        )
    )
    db.commit()
    assert agent.post(f"{NOTIFICATIONS}/read-all").status_code == 204
    assert agent.get(NOTIFICATIONS).json()["unread"] == 0


def test_team_rules(people, network):
    boss = signed_in(people["boss"])
    assert boss.post(TEAMS, json={"name": "network"}).status_code == 409
    renamed = boss.put(f"{TEAMS}/{network['id']}", json={"name": "Networks"})
    assert renamed.json()["name"] == "Networks"
    nobody = {"category": "network", "team_id": None}
    routes = boss.put(f"{TEAMS}/routes", json=nobody).json()
    assert {"category": "network", "team_id": None} in routes

    body = {
        "full_name": "Ravi",
        "role": "employee",
        "department_id": None,
        "team_id": network["id"],
        "is_active": True,
    }
    path = f"/api/v1/users/{people['ravi'].id}"
    assert boss.put(path, json=body).status_code == 422
    assert boss.put(path, json=body | {"role": "agent"}).status_code == 200
