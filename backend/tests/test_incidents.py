import pytest
from helpers import add_user, signed_in

from app.models import Role

INCIDENTS = "/api/v1/incidents"
REPORT = {
    "title": "VPN does not connect",
    "description": "It stops at 80%.\nI have restarted twice.",
    "category": "network",
    "impact": "person",
    "urgency": "high",
}


@pytest.fixture
def people(client, db):
    return {
        "ravi": add_user(db, "ravi@example.com", Role.EMPLOYEE, "Ravi"),
        "other": add_user(db, "other@example.com", Role.EMPLOYEE, "Other"),
        "agent": add_user(db, "agent@example.com", Role.AGENT, "Agent Anu"),
    }


@pytest.fixture
def ravi(people):
    return signed_in(people["ravi"])


@pytest.fixture
def agent(people):
    return signed_in(people["agent"])


@pytest.fixture
def incident(ravi):
    response = ravi.post(INCIDENTS, json=REPORT)
    assert response.status_code == 201
    return response.json()


def update(session, incident, **changes):
    """Send the incident back with some fields changed."""
    body = {key: incident[key] for key in ("version", "category", "priority", "status")}
    body["assignee_id"] = incident["assignee"] and incident["assignee"]["id"]
    body["team_id"] = incident["team"] and incident["team"]["id"]
    return session.put(f"{INCIDENTS}/{incident['id']}", json=body | changes)


def resolve(session, incident, assignee):
    response = update(
        session,
        incident,
        status="resolved",
        assignee_id=assignee.id,
        resolution="Renewed the certificate",
    )
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(
    ("impact", "urgency", "priority"),
    [
        ("person", "low", "low"),
        ("person", "medium", "medium"),
        ("person", "high", "high"),
        ("team", "high", "high"),
        ("company", "high", "critical"),
    ],
)
def test_priority_comes_from_impact_and_urgency(ravi, impact, urgency, priority):
    body = REPORT | {"impact": impact, "urgency": urgency}
    created = ravi.post(INCIDENTS, json=body).json()
    assert created["priority"] == priority
    assert created["status"] == "new"
    assert created["number"] == f"INC-{created['id']:05}"


def test_bad_reports_are_refused(ravi, client):
    assert ravi.post(INCIDENTS, json=REPORT | {"title": "Hi"}).status_code == 422
    assert ravi.post(INCIDENTS, json=REPORT | {"category": "x"}).status_code == 422
    assert client.post(INCIDENTS, json=REPORT).status_code == 401


def test_employees_see_only_their_own(people, ravi, agent, incident):
    other = signed_in(people["other"])
    path = f"{INCIDENTS}/{incident['id']}"
    assert other.get(INCIDENTS).json()["total"] == 0
    assert other.get(path).status_code == 404
    assert other.post(f"{path}/comments", json={"body": "Hello"}).status_code == 404
    assert other.post(f"{path}/close").status_code == 404
    assert ravi.get(INCIDENTS).json()["total"] == 1
    assert agent.get(INCIDENTS).json()["total"] == 1


def test_employees_cannot_do_staff_work(ravi, incident):
    assert update(ravi, incident, priority="critical").status_code == 403
    assert ravi.get(f"{INCIDENTS}/assignees").status_code == 403
    note = {"body": "Secret", "is_internal": True}
    path = f"{INCIDENTS}/{incident['id']}/comments"
    assert ravi.post(path, json=note).status_code == 403


def test_full_life_of_an_incident(people, ravi, agent, incident):
    path = f"{INCIDENTS}/{incident['id']}"
    started = update(
        agent, incident, status="in_progress", assignee_id=people["agent"].id
    ).json()
    assert started["assignee"]["full_name"] == "Agent Anu"

    resolved = resolve(agent, started, people["agent"])
    assert resolved["resolved_at"]
    assert update(agent, resolved, priority="low").status_code == 400

    reopened = ravi.post(f"{path}/reopen", json={"reason": "It broke again"}).json()
    assert reopened["status"] == "in_progress"
    assert reopened["resolution"] is None
    assert reopened["comments"][-1]["body"] == "It broke again"

    resolve(agent, reopened, people["agent"])
    closed = ravi.post(f"{path}/close").json()
    assert closed["status"] == "closed"
    assert ravi.post(f"{path}/comments", json={"body": "Hi"}).status_code == 400
    assert ravi.post(f"{path}/reopen", json={"reason": "Again"}).status_code == 400

    assert [entry["action"] for entry in closed["history"]] == [
        "incident.created",
        "incident.updated",
        "incident.updated",
        "incident.reopened",
        "incident.updated",
        "incident.closed",
    ]
    assert closed["history"][1]["details"]["changes"] == {
        "status": ["new", "in_progress"],
        "assignee": [None, "Agent Anu"],
    }


def test_workflow_rules(people, agent, incident):
    anu = people["agent"].id
    assert update(agent, incident, status="in_progress").status_code == 400
    assert update(agent, incident, status="closed", assignee_id=anu).status_code == 400
    refused = update(agent, incident, status="resolved", assignee_id=anu)
    assert refused.json()["detail"] == "Describe how the incident was resolved"
    assert update(agent, incident, assignee_id=people["ravi"].id).status_code == 422

    started = update(agent, incident, status="in_progress", assignee_id=anu).json()
    assert update(agent, started, status="new").status_code == 400


def test_two_people_cannot_overwrite_each_other(people, agent, incident):
    anu = people["agent"].id
    assert update(agent, incident, assignee_id=anu).status_code == 200
    assert update(agent, incident, priority="low").status_code == 409


def test_internal_notes_are_hidden_from_the_requester(ravi, agent, incident):
    path = f"{INCIDENTS}/{incident['id']}"
    agent.post(f"{path}/comments", json={"body": "We are looking"})
    agent.post(f"{path}/comments", json={"body": "Old router", "is_internal": True})
    assert len(agent.get(path).json()["comments"]) == 2
    visible = ravi.get(path).json()["comments"]
    assert [comment["body"] for comment in visible] == ["We are looking"]


def test_filters(people, ravi, agent, incident):
    printer = REPORT | {"title": "Printer is jammed", "urgency": "low"}
    second = ravi.post(INCIDENTS, json=printer).json()
    resolve(agent, second, people["agent"])

    def ids(**params):
        items = agent.get(INCIDENTS, params=params).json()["items"]
        return [item["id"] for item in items]

    assert ids() == [second["id"], incident["id"]]
    assert ids(state="open") == [incident["id"]]
    assert ids(state="resolved") == [second["id"]]
    assert ids(priority="high") == [incident["id"]]
    assert ids(assigned="me") == [second["id"]]
    assert ids(assigned="nobody") == [incident["id"]]
    assert ids(search="PRINTER") == [second["id"]]
    assert ids(search=incident["number"].lower()) == [incident["id"]]


def test_assignees_are_active_staff(people, agent, db):
    assert [p["full_name"] for p in agent.get(f"{INCIDENTS}/assignees").json()] == [
        "Agent Anu"
    ]
