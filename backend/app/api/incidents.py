import re
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import CurrentUser, DbSession, RecordId, require_roles
from app.core.audit import record
from app.core.notify import notify, team_members
from app.core.sla import FINISHED, escalate, is_open, is_overdue
from app.models import (
    STAFF,
    AuditLog,
    CategoryRoute,
    Incident,
    IncidentComment,
    IncidentStatus,
    Priority,
    Team,
    User,
)
from app.models.incident import work_out_priority
from app.schemas.incident import (
    CommentCreate,
    CommentOut,
    HistoryOut,
    IncidentCreate,
    IncidentDetail,
    IncidentFull,
    IncidentPage,
    IncidentUpdate,
    Person,
    Reason,
)

PAGE_SIZE = 20

router = APIRouter(prefix="/incidents", tags=["Incidents"])
staff_only = Depends(require_roles(*STAFF))


class State(StrEnum):
    """The choices of the status filter: every status, plus "open"."""

    OPEN = "open"
    NEW = "new"
    IN_PROGRESS = "in_progress"
    ON_HOLD = "on_hold"
    RESOLVED = "resolved"
    CLOSED = "closed"


class Assigned(StrEnum):
    ME = "me"
    TEAM = "team"
    NOBODY = "nobody"


class Attention(StrEnum):
    OVERDUE = "overdue"
    ESCALATED = "escalated"


class Sort(StrEnum):
    NEWEST = "newest"
    DUE = "due"


def is_staff(user: User) -> bool:
    return user.role in STAFF


def find_incident(
    db: Session, incident_id: int, user: User, lock: bool = False
) -> Incident:
    """`lock` makes a second person's change wait until this one is saved."""
    incident = db.get(Incident, incident_id, with_for_update=lock or None)
    # Someone else's incident looks exactly like one that does not exist.
    if incident is None or not (is_staff(user) or incident.requester_id == user.id):
        raise HTTPException(404, "Incident not found")
    return incident


def details_of(db: Session, incident: Incident, user: User) -> IncidentDetail:
    comments = (
        select(IncidentComment)
        .where(IncidentComment.incident_id == incident.id)
        .options(selectinload(IncidentComment.author))
        .order_by(IncidentComment.id)
    )
    if not is_staff(user):
        comments = comments.where(IncidentComment.is_internal.is_(False))
    history = db.execute(
        select(AuditLog, User.full_name)
        .outerjoin(User, AuditLog.actor_id == User.id)
        .where(AuditLog.entity_type == "incident", AuditLog.entity_id == incident.id)
        .order_by(AuditLog.id)
    )
    return IncidentDetail(
        **IncidentFull.model_validate(incident).model_dump(),
        comments=[
            CommentOut.model_validate(comment) for comment in db.scalars(comments)
        ],
        history=[
            HistoryOut(
                id=entry.id,
                created_at=entry.created_at,
                action=entry.action,
                actor_name=name,
                details=entry.details,
            )
            for entry, name in history
        ],
    )


@router.get("", response_model=IncidentPage)
def list_incidents(
    db: DbSession,
    user: CurrentUser,
    search: Annotated[str, Query(max_length=100, pattern=r"^[^\x00]*$")] = "",
    state: State | None = None,
    priority: Priority | None = None,
    assigned: Assigned | None = None,
    attention: Attention | None = None,
    sort: Sort = Sort.NEWEST,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
):
    query = select(Incident)
    if not is_staff(user):
        query = query.where(Incident.requester_id == user.id)
    if term := search.strip():
        # "INC-00012", "inc12" and "12" all find incident 12.
        number = re.fullmatch(r"(?:inc-?)?0*([1-9][0-9]{0,8})", term, re.IGNORECASE)
        matches = Incident.title.icontains(term, autoescape=True)
        if number:
            matches = matches | (Incident.id == int(number[1]))
        query = query.where(matches)
    if state == State.OPEN:
        query = query.where(is_open())
    elif state is not None:
        query = query.where(Incident.status == state)
    if priority is not None:
        query = query.where(Incident.priority == priority)
    if assigned == Assigned.ME:
        query = query.where(Incident.assignee_id == user.id)
    elif assigned == Assigned.TEAM:
        # Without a team, this matches nothing.
        query = query.where(Incident.team_id == (user.team_id or 0))
    elif assigned == Assigned.NOBODY:
        query = query.where(Incident.assignee_id.is_(None))
    if attention == Attention.OVERDUE:
        query = query.where(is_overdue(datetime.now(UTC)))
    elif attention == Attention.ESCALATED:
        query = query.where(is_open(), Incident.escalated_at.is_not(None))

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    order = [Incident.id.desc()]
    if sort == Sort.DUE:
        order.insert(0, Incident.resolve_due_at)
    items = db.scalars(
        query.options(
            selectinload(Incident.requester),
            selectinload(Incident.assignee),
            selectinload(Incident.team),
        )
        .order_by(*order)
        .limit(PAGE_SIZE)
        .offset((page - 1) * PAGE_SIZE)
    ).all()
    return {"items": items, "total": total, "page_size": PAGE_SIZE}


@router.post("", response_model=IncidentDetail, status_code=201)
def raise_incident(body: IncidentCreate, db: DbSession, user: CurrentUser):
    incident = Incident(
        **body.model_dump(),
        priority=work_out_priority(body.impact, body.urgency),
        status=IncidentStatus.NEW,
        requester_id=user.id,
        created_at=datetime.now(UTC),
        paused_seconds=0,
    )
    incident.set_deadlines()
    # The category decides which team gets it.
    route = db.get(CategoryRoute, body.category)
    team = db.get(Team, route.team_id) if route else None
    incident.team = team
    db.add(incident)
    db.flush()
    record(
        db,
        user,
        "incident.created",
        incident.id,
        priority=incident.priority,
        team=team.name if team else None,
    )
    if team:
        members = team_members(db, team.id)
        notify(db, members, incident, f"New for {team.name}", user)
    db.commit()
    return details_of(db, incident, user)


# Must stay above "/{incident_id}", or "assignees" would be read as an id.
@router.get("/assignees", response_model=list[Person], dependencies=[staff_only])
def list_assignees(db: DbSession):
    return db.scalars(
        select(User)
        .where(User.role.in_(STAFF), User.is_active.is_(True))
        .order_by(User.full_name)
    ).all()


@router.get("/{incident_id}", response_model=IncidentDetail)
def get_incident(incident_id: RecordId, db: DbSession, user: CurrentUser):
    return details_of(db, find_incident(db, incident_id, user), user)


@router.put("/{incident_id}", response_model=IncidentDetail, dependencies=[staff_only])
def update_incident(
    incident_id: RecordId, body: IncidentUpdate, db: DbSession, user: CurrentUser
):
    incident = find_incident(db, incident_id, user, lock=True)
    if incident.version != body.version:
        raise HTTPException(
            409, "Someone else changed this incident. Reload the page and try again."
        )
    if incident.status in FINISHED:
        raise HTTPException(400, "Reopen the incident before changing it")
    if body.status == IncidentStatus.CLOSED:
        raise HTTPException(400, "Resolve the incident before closing it")
    if body.status == IncidentStatus.NEW and incident.status != IncidentStatus.NEW:
        raise HTTPException(400, "Work has started, so the status cannot be New")
    if body.status != IncidentStatus.NEW and body.assignee_id is None:
        raise HTTPException(400, "Assign the incident to someone first")
    if body.status == IncidentStatus.RESOLVED and body.resolution is None:
        raise HTTPException(400, "Describe how the incident was resolved")

    now = datetime.now(UTC)
    changes = {}
    for field in ("category", "priority", "status"):
        old, new = getattr(incident, field), getattr(body, field)
        if old != new:
            changes[field] = [old, new]
            setattr(incident, field, new)
    if body.assignee_id != incident.assignee_id:
        new_assignee = None
        if body.assignee_id is not None:
            new_assignee = db.get(User, body.assignee_id)
            if (
                new_assignee is None
                or not new_assignee.is_active
                or not is_staff(new_assignee)
            ):
                raise HTTPException(422, "Choose an active member of IT staff")
        changes["assignee"] = [
            incident.assignee.full_name if incident.assignee else None,
            new_assignee.full_name if new_assignee else None,
        ]
        incident.assignee = new_assignee

    if body.team_id != incident.team_id:
        new_team = db.get(Team, body.team_id) if body.team_id is not None else None
        if body.team_id is not None and new_team is None:
            raise HTTPException(422, "That team does not exist")
        changes["team"] = [
            incident.team.name if incident.team else None,
            new_team.name if new_team else None,
        ]
        incident.team = new_team

    if changes:
        if incident.on_hold_since and incident.status != IncidentStatus.ON_HOLD:
            incident.add_pause(incident.on_hold_since, now)
            incident.on_hold_since = None
        elif incident.status == IncidentStatus.ON_HOLD and not incident.on_hold_since:
            incident.on_hold_since = now
        if incident.responded_at is None and body.assignee_id is not None:
            incident.responded_at = now  # someone has taken it
        if incident.status == IncidentStatus.RESOLVED:
            incident.resolution = body.resolution
            incident.resolved_at = now
        incident.set_deadlines()
        incident.version += 1
        record(db, user, "incident.updated", incident.id, changes=changes)
        if "status" in changes:
            progress = f"Your incident is now {incident.status.replace('_', ' ')}"
            notify(db, [incident.requester_id], incident, progress, user)
        if "assignee" in changes:
            notify(db, [body.assignee_id], incident, "Assigned to you", user)
        if "team" in changes:
            members = team_members(db, body.team_id)
            notify(db, members, incident, "Moved to your team", user)
        db.commit()
    return details_of(db, incident, user)


@router.post("/{incident_id}/comments", response_model=IncidentDetail, status_code=201)
def add_comment(
    incident_id: RecordId, body: CommentCreate, db: DbSession, user: CurrentUser
):
    incident = find_incident(db, incident_id, user, lock=True)
    if body.is_internal and not is_staff(user):
        raise HTTPException(403, "Only IT staff can write internal notes")
    if incident.status == IncidentStatus.CLOSED:
        raise HTTPException(400, "This incident is closed")
    db.add(
        IncidentComment(
            incident_id=incident.id,
            author_id=user.id,
            body=body.body,
            is_internal=body.is_internal,
        )
    )
    readers = [incident.assignee_id]
    if not body.is_internal:
        readers.append(incident.requester_id)
    notify(db, readers, incident, f"{user.full_name} commented", user)
    db.commit()
    return details_of(db, incident, user)


def require_resolved(incident: Incident):
    if incident.status != IncidentStatus.RESOLVED:
        raise HTTPException(400, "Only a resolved incident can be closed or reopened")


@router.post("/{incident_id}/close", response_model=IncidentDetail)
def close_incident(incident_id: RecordId, db: DbSession, user: CurrentUser):
    """The person who raised it, or IT staff, confirms that the fix works."""
    incident = find_incident(db, incident_id, user, lock=True)
    require_resolved(incident)
    incident.status = IncidentStatus.CLOSED
    incident.closed_at = datetime.now(UTC)
    incident.version += 1
    record(db, user, "incident.closed", incident.id)
    people = [incident.assignee_id, incident.requester_id]
    notify(db, people, incident, "Closed", user)
    db.commit()
    return details_of(db, incident, user)


@router.post("/{incident_id}/reopen", response_model=IncidentDetail)
def reopen_incident(
    incident_id: RecordId, body: Reason, db: DbSession, user: CurrentUser
):
    incident = find_incident(db, incident_id, user, lock=True)
    require_resolved(incident)
    record(
        db,
        user,
        "incident.reopened",
        incident.id,
        earlier_resolution=incident.resolution,
    )
    incident.status = IncidentStatus.IN_PROGRESS
    # The time that it was thought to be fixed does not count against IT.
    incident.add_pause(incident.resolved_at, datetime.now(UTC))
    incident.set_deadlines()
    incident.resolution = None
    incident.resolved_at = None
    incident.escalated_at = None
    incident.version += 1
    db.add(
        IncidentComment(incident_id=incident.id, author_id=user.id, body=body.reason)
    )
    people = [incident.assignee_id, incident.requester_id]
    notify(db, people, incident, "Reopened", user)
    db.commit()
    return details_of(db, incident, user)


@router.post(
    "/{incident_id}/escalate",
    response_model=IncidentDetail,
    dependencies=[staff_only],
)
def escalate_incident(
    incident_id: RecordId, body: Reason, db: DbSession, user: CurrentUser
):
    incident = find_incident(db, incident_id, user, lock=True)
    if incident.status in FINISHED:
        raise HTTPException(400, "Only an open incident can be escalated")
    if incident.escalated_at:
        raise HTTPException(400, "This incident is already escalated")
    escalate(db, incident, user, body.reason)
    db.commit()
    return details_of(db, incident, user)
