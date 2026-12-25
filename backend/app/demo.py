"""Fill the app with realistic example data:  python -m app.demo

For demonstrations only. Never run it on a system that real people use.
"""

import random
from datetime import UTC, datetime, timedelta
from getpass import getpass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.database.session import engine
from app.models import (
    AuditLog,
    CategoryRoute,
    Department,
    Incident,
    IncidentComment,
    IncidentStatus,
    Role,
    Team,
    User,
)
from app.models.incident import RESOLVE_TIME, RESPONSE_TIME, work_out_priority

FINISHED_INCIDENTS = 33  # raised 1 to 13 days ago
OPEN_INCIDENTS = 12  # raised in the last 14 hours

PEOPLE = [
    ("Priya Nair", Role.AGENT, "IT Services"),
    ("Arjun Mehta", Role.AGENT, "IT Services"),
    ("Sara Thomas", Role.AGENT, "IT Services"),
    ("Vikram Shah", Role.MANAGER, "IT Services"),
    ("Ravi Kumar", Role.EMPLOYEE, "Finance"),
    ("Meera Iyer", Role.EMPLOYEE, "Human Resources"),
    ("Imran Khan", Role.EMPLOYEE, "Sales"),
    ("Anita Desai", Role.EMPLOYEE, "Finance"),
    ("David Paul", Role.EMPLOYEE, "Sales"),
]

# Team, its agent, and the categories it looks after.
TEAMS = [
    ("Network Team", "Priya Nair", ["network"]),
    ("Service Desk", "Arjun Mehta", ["hardware", "software", "other"]),
    ("Identity and Email", "Sara Thomas", ["access", "email"]),
]

# Problem, category, impact, urgency, what happened, how it was fixed.
PROBLEMS = [
    (
        "VPN does not connect",
        "network",
        "team",
        "high",
        "It stops at 80%.",
        "Renewed the VPN certificate.",
    ),
    (
        "Laptop will not turn on",
        "hardware",
        "person",
        "high",
        "The screen stays black.",
        "Replaced the charger.",
    ),
    (
        "Cannot send email",
        "email",
        "person",
        "medium",
        "Messages stay in the outbox.",
        "Rebuilt the mail profile.",
    ),
    (
        "Install design software",
        "software",
        "person",
        "low",
        "Needed for a new project.",
        "Installed and activated it.",
    ),
    (
        "Wi-Fi is slow on floor 3",
        "network",
        "team",
        "medium",
        "Video calls keep freezing.",
        "Moved an access point.",
    ),
    (
        "Cannot open the payroll system",
        "access",
        "person",
        "high",
        "It says access denied.",
        "Restored the missing permission.",
    ),
    (
        "Printer shows a paper jam",
        "hardware",
        "team",
        "low",
        "There is no paper stuck.",
        "Cleaned the paper sensor.",
    ),
    (
        "Spreadsheet program keeps closing",
        "software",
        "person",
        "medium",
        "It closes with large files.",
        "Installed the latest update.",
    ),
    (
        "Shared folder is missing",
        "access",
        "team",
        "medium",
        "It was there yesterday.",
        "Mapped the folder again.",
    ),
    (
        "Email is down for everyone",
        "email",
        "company",
        "high",
        "Nobody can sign in to email.",
        "Restarted the mail gateway.",
    ),
]


def email_of(name: str) -> str:
    return name.lower().replace(" ", ".") + "@demo.example.com"


def team_of(db: Session, person: str) -> int | None:
    for team, agent, _ in TEAMS:
        if agent == person:
            return db.scalar(
                select(Team.id).where(func.lower(Team.name) == team.lower())
            )
    return None


def add_demo_data(db: Session, password: str) -> int:
    if not 12 <= len(password) <= 128:
        raise ValueError("The password must have 12 to 128 characters")
    if db.scalar(select(User).where(User.email == email_of(PEOPLE[0][0]))):
        raise ValueError("The demo data has already been added")

    add_teams(db)
    people = add_people(db, password)
    agents = {user.team_id: user for user in people if user.role == Role.AGENT}
    routes = {
        route.category: route.team_id for route in db.scalars(select(CategoryRoute))
    }
    employees = [user for user in people if user.role == Role.EMPLOYEE]

    # The same "random" choices every time, so each demo looks alike.
    chance = random.Random(14)
    now = datetime.now(UTC)
    hours_ago = [chance.uniform(110, 13 * 24) for _ in range(FINISHED_INCIDENTS)]
    hours_ago += [chance.uniform(0.2, 14) for _ in range(OPEN_INCIDENTS)]
    history: list[AuditLog] = []
    for hours in sorted(hours_ago, reverse=True):  # the oldest gets the lowest number
        add_incident(
            db,
            history,
            chance,
            now,
            created=now - timedelta(hours=hours),
            requester=chance.choice(employees),
            agents=agents,
            routes=routes,
            finished=hours > 24,
        )
    db.add_all(sorted(history, key=lambda entry: entry.created_at))
    db.commit()
    return len(hours_ago)


def add_teams(db: Session):
    """Create the teams, and routes for categories that have none yet."""
    for name, _, categories in TEAMS:
        team = db.scalar(select(Team).where(func.lower(Team.name) == name.lower()))
        if team is None:
            team = Team(name=name)
            db.add(team)
            db.flush()
        for category in categories:
            if db.get(CategoryRoute, category) is None:
                db.add(CategoryRoute(category=category, team_id=team.id))
    db.flush()


def add_people(db: Session, password: str) -> list[User]:
    password_hash = hash_password(password)
    people = []
    for name, role, department_name in PEOPLE:
        department = db.scalar(
            select(Department).where(
                func.lower(Department.name) == department_name.lower()
            )
        )
        if department is None:
            department = Department(name=department_name)
            db.add(department)
            db.flush()
        user = User(
            email=email_of(name),
            full_name=name,
            password_hash=password_hash,
            role=role,
            department_id=department.id,
            team_id=team_of(db, name),
        )
        db.add(user)
        people.append(user)
    db.flush()
    return people


def add_incident(
    db, history, chance, now, created, requester, agents, routes, finished
):
    title, category, impact, urgency, problem, fix = chance.choice(PROBLEMS)
    priority = work_out_priority(impact, urgency)
    team_id = routes[category]
    agent = agents.get(team_id) or chance.choice(list(agents.values()))

    # Most incidents are fixed in time, and a few are late.
    share = chance.uniform(0.1, 0.9) if chance.random() < 0.9 else 1.3
    resolved = created + RESOLVE_TIME[priority] * share
    responded = created + RESPONSE_TIME[priority] * chance.uniform(0.1, 0.8)
    closed = resolved + timedelta(hours=3)

    incident = Incident(
        title=title,
        description=problem,
        category=category,
        impact=impact,
        urgency=urgency,
        priority=priority,
        status=IncidentStatus.NEW,
        requester_id=requester.id,
        team_id=team_id,
        created_at=created,
        paused_seconds=0,
    )
    incident.set_deadlines()
    db.add(incident)
    db.flush()

    def note(when, actor, action, **details):
        history.append(
            AuditLog(
                created_at=when,
                actor_id=actor.id,
                action=action,
                entity_type="incident",
                entity_id=incident.id,
                details=details,
            )
        )

    note(created, requester, "incident.created", priority=priority)
    if responded > now or (not finished and chance.random() < 0.25):
        return  # nobody has taken it yet

    incident.status = IncidentStatus.IN_PROGRESS
    incident.assignee_id = agent.id
    incident.responded_at = responded
    changes = {
        "status": ["new", "in_progress"],
        "assignee": [None, agent.full_name],
    }
    note(responded, agent, "incident.updated", changes=changes)
    db.add(
        IncidentComment(
            incident_id=incident.id,
            author_id=agent.id,
            body="I am looking into this now.",
            created_at=responded,
        )
    )
    if not finished:
        if chance.random() < 0.25:
            incident.status = IncidentStatus.ON_HOLD
            incident.on_hold_since = responded + (now - responded) / 2
            changes = {"status": ["in_progress", "on_hold"]}
            note(incident.on_hold_since, agent, "incident.updated", changes=changes)
        return

    incident.status = IncidentStatus.RESOLVED
    incident.resolution = fix
    incident.resolved_at = resolved
    changes = {"status": ["in_progress", "resolved"]}
    note(resolved, agent, "incident.updated", changes=changes)
    if closed <= now:
        incident.status = IncidentStatus.CLOSED
        incident.closed_at = closed
        note(closed, requester, "incident.closed")


def main():
    print(
        "This adds 9 example users and 45 incidents. They cannot be removed one by one."
    )
    password = getpass("One password for all example users (12+ characters): ")
    if password != getpass("Repeat password: "):
        raise SystemExit("The passwords do not match")
    try:
        with Session(engine) as db:
            count = add_demo_data(db, password)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print(f"Added {count} incidents. Sign in as, for example:")
    for name, role, _ in (PEOPLE[0], PEOPLE[3], PEOPLE[4]):
        print(f"  {role:<10}{email_of(name)}")


if __name__ == "__main__":
    main()
