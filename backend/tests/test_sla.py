from datetime import UTC, datetime, timedelta

import pytest
from helpers import add_user, signed_in

from app.api.incidents import work_out_priority
from app.core.sla import escalate_overdue
from app.models import AuditLog, Incident, Role, Sla

INCIDENTS = "/api/v1/incidents"
DASHBOARD = "/api/v1/dashboard"


@pytest.fixture
def anu(client, db):
    return add_user(db, "agent@example.com", Role.AGENT, "Agent Anu")


@pytest.fixture
def agent(anu):
    return signed_in(anu)


@pytest.fixture
def raise_ago(db, anu):
    """Saves an incident that was raised some hours ago."""

    def make(hours, priority="high", **values):
        incident = Incident(
            title="VPN does not connect",
            description="Stops at 80%",
            category="network",
            impact="person",
            urgency="high",
            priority=priority,
            status="new",
            requester_id=anu.id,
            created_at=datetime.now(UTC) - timedelta(hours=hours),
            paused_seconds=0,
        )
        for name, value in values.items():
            setattr(incident, name, value)
        incident.set_deadlines()
        db.add(incident)
        db.commit()
        return incident

    return make


def update(agent, incident, anu, **changes):
    """Read the newest version, then save it with some fields changed."""
    path = f"{INCIDENTS}/{incident.id}"
    latest = agent.get(path).json()
    body = {key: latest[key] for key in ("version", "category", "priority", "status")}
    body["assignee_id"] = anu.id
    response = agent.put(path, json=body | changes)
    assert response.status_code == 200
    return response.json()


def test_deadlines_depend_on_priority(agent):
    report = {
        "title": "Email is down",
        "description": "For everyone",
        "category": "email",
        "impact": "company",
        "urgency": "high",
    }
    assert work_out_priority("company", "high") == "critical"
    created = agent.post(INCIDENTS, json=report).json()
    start = datetime.fromisoformat(created["created_at"])
    due = datetime.fromisoformat(created["resolve_due_at"])
    respond = datetime.fromisoformat(created["response_due_at"])
    assert due - start == timedelta(hours=4)
    assert respond - start == timedelta(minutes=15)
    assert created["sla"] == "on_track"


@pytest.mark.parametrize(
    ("hours", "sla"), [(1, Sla.ON_TRACK), (7, Sla.AT_RISK), (9, Sla.OVERDUE)]
)
def test_sla_state_of_a_high_priority_incident(raise_ago, hours, sla):
    assert raise_ago(hours).sla == sla


def test_time_on_hold_does_not_count(agent, anu, db, raise_ago):
    incident = raise_ago(6)
    due = incident.resolve_due_at
    held = update(agent, incident, anu, status="on_hold")
    assert held["sla"] == "paused"

    incident.on_hold_since = datetime.now(UTC) - timedelta(hours=2)
    db.commit()
    update(agent, incident, anu, status="in_progress")
    db.refresh(incident)
    moved = incident.resolve_due_at - due
    assert timedelta(hours=2) <= moved < timedelta(hours=2, minutes=1)
    assert incident.on_hold_since is None


def test_priority_change_moves_the_deadline(agent, anu, raise_ago):
    incident = raise_ago(5)
    assert update(agent, incident, anu, priority="critical")["sla"] == "overdue"
    assert update(agent, incident, anu, priority="low")["sla"] == "on_track"


def test_response_is_recorded_once(agent, anu, raise_ago):
    incident = raise_ago(2)
    first = update(agent, incident, anu)
    assert first["responded_at"]
    assert first["response_missed"] is True  # high priority allows one hour
    second = update(agent, incident, anu, status="in_progress")
    assert second["responded_at"] == first["responded_at"]


@pytest.mark.parametrize(("hours", "sla"), [(1, "met"), (9, "missed")])
def test_result_after_resolving(agent, anu, raise_ago, hours, sla):
    done = update(
        agent, raise_ago(hours), anu, status="resolved", resolution="Restarted it"
    )
    assert done["sla"] == sla


def test_overdue_incidents_are_escalated_once(db, raise_ago):
    late = raise_ago(9)
    fine = raise_ago(1)
    paused = raise_ago(
        9, status="on_hold", on_hold_since=datetime.now(UTC) - timedelta(hours=5)
    )
    assert escalate_overdue(db.connection()) == 1
    assert escalate_overdue(db.connection()) == 0
    for incident in (late, fine, paused):
        db.refresh(incident)
    assert late.escalated_at
    assert fine.escalated_at is None
    assert paused.escalated_at is None
    entry = db.query(AuditLog).filter_by(action="incident.escalated").one()
    assert (entry.entity_id, entry.actor_id) == (late.id, None)


def test_staff_can_escalate(agent, db, raise_ago):
    incident = raise_ago(1)
    path = f"{INCIDENTS}/{incident.id}/escalate"
    reason = {"reason": "The director is waiting"}
    employee = signed_in(add_user(db, "ravi@example.com"))
    assert employee.post(path, json=reason).status_code == 403
    assert agent.post(path, json=reason).json()["escalated_at"]
    assert agent.post(path, json=reason).status_code == 400

    def total(attention):
        params = {"attention": attention}
        return agent.get(INCIDENTS, params=params).json()["total"]

    assert total("escalated") == 1
    assert total("overdue") == 0


def test_sorting_by_deadline(agent, raise_ago):
    urgent = raise_ago(3, "critical")
    calm = raise_ago(1, "low")

    def ids(**params):
        items = agent.get(INCIDENTS, params=params).json()["items"]
        return [item["id"] for item in items]

    assert ids() == [calm.id, urgent.id]
    assert ids(sort="due") == [urgent.id, calm.id]


def test_dashboard(agent, anu, db, raise_ago):
    employee = signed_in(add_user(db, "ravi@example.com"))
    assert employee.get(DASHBOARD).status_code == 403
    empty = agent.get(DASHBOARD).json()
    assert empty["sla_met_percent"] is None
    assert len(empty["last_days"]) == 14

    raise_ago(9)  # open and overdue
    raise_ago(1, "low")
    update(agent, raise_ago(2), anu, status="resolved", resolution="Done")
    update(agent, raise_ago(10), anu, status="resolved", resolution="Done")
    data = agent.get(DASHBOARD).json()
    assert data["open"] == data["unassigned"] == 2
    assert data["overdue"] == 1
    assert data["escalated"] == 0
    assert data["resolved"] == 2
    assert data["sla_met_percent"] == 50
    assert data["average_hours"] == 6
    assert data["open_by_status"] == {"new": 2, "in_progress": 0, "on_hold": 0}
    assert data["open_by_priority"]["high"] == 1
    assert data["open_by_category"]["network"] == 2
    assert sum(day["raised"] for day in data["last_days"]) == 4
    assert data["last_days"][-1]["resolved"] == 2
