from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DbSession, RecordId, require_roles
from app.core.audit import record
from app.models import STAFF, Category, CategoryRoute, Role, Team
from app.schemas.department import DepartmentIn as TeamIn
from app.schemas.department import DepartmentOut as TeamOut
from app.schemas.team import RouteItem

router = APIRouter(prefix="/teams", tags=["Support teams"])
admin_only = Depends(require_roles(Role.ADMIN))


def check_name_is_free(db: Session, name: str, own_id: int | None = None):
    existing = db.scalar(select(Team).where(func.lower(Team.name) == func.lower(name)))
    if existing and existing.id != own_id:
        raise HTTPException(409, "A team with that name already exists")


def current_routes(db: Session) -> list[RouteItem]:
    found = {
        route.category: route.team_id for route in db.scalars(select(CategoryRoute))
    }
    return [RouteItem(category=c, team_id=found.get(c)) for c in Category]


@router.get(
    "",
    response_model=list[TeamOut],
    dependencies=[Depends(require_roles(*STAFF))],
)
def list_teams(db: DbSession):
    return db.scalars(select(Team).order_by(Team.name)).all()


@router.post("", response_model=TeamOut, status_code=201, dependencies=[admin_only])
def create_team(body: TeamIn, db: DbSession, admin: CurrentUser):
    check_name_is_free(db, body.name)
    team = Team(name=body.name)
    db.add(team)
    db.flush()
    record(db, admin, "team.created", team.id, name=body.name)
    db.commit()
    return team


# The two "/routes" paths must stay above "/{team_id}".
@router.get("/routes", response_model=list[RouteItem], dependencies=[admin_only])
def list_routes(db: DbSession):
    return current_routes(db)


@router.put("/routes", response_model=list[RouteItem], dependencies=[admin_only])
def set_route(body: RouteItem, db: DbSession, admin: CurrentUser):
    team = db.get(Team, body.team_id) if body.team_id is not None else None
    if body.team_id is not None and team is None:
        raise HTTPException(422, "That team does not exist")
    route = db.get(CategoryRoute, body.category)
    old = db.get(Team, route.team_id) if route else None
    if old is team:
        return current_routes(db)
    if team is None:
        db.delete(route)
    elif route is None:
        db.add(CategoryRoute(category=body.category, team_id=team.id))
    else:
        route.team_id = team.id
    changes = {body.category: [old.name if old else None, team.name if team else None]}
    record(db, admin, "team.routed", (team or old).id, changes=changes)
    db.commit()
    return current_routes(db)


@router.put("/{team_id}", response_model=TeamOut, dependencies=[admin_only])
def rename_team(team_id: RecordId, body: TeamIn, db: DbSession, admin: CurrentUser):
    team = db.get(Team, team_id)
    if team is None:
        raise HTTPException(404, "Team not found")
    check_name_is_free(db, body.name, own_id=team.id)
    if team.name != body.name:
        changes = {"name": [team.name, body.name]}
        record(db, admin, "team.renamed", team.id, changes=changes)
        team.name = body.name
        db.commit()
    return team
