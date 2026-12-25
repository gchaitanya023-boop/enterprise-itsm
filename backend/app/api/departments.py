from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DbSession, RecordId, require_roles
from app.core.audit import record
from app.models import Department, Role
from app.schemas.department import DepartmentIn, DepartmentOut

router = APIRouter(
    prefix="/departments",
    tags=["Departments"],
    dependencies=[Depends(require_roles(Role.ADMIN))],
)


def check_name_is_free(db: Session, name: str, own_id: int | None = None):
    """Finance and finance count as the same name."""
    existing = db.scalar(
        select(Department).where(func.lower(Department.name) == func.lower(name))
    )
    if existing and existing.id != own_id:
        raise HTTPException(409, "A department with that name already exists")


@router.get("", response_model=list[DepartmentOut])
def list_departments(db: DbSession):
    return db.scalars(select(Department).order_by(Department.name)).all()


@router.post("", response_model=DepartmentOut, status_code=201)
def create_department(body: DepartmentIn, db: DbSession, admin: CurrentUser):
    check_name_is_free(db, body.name)
    department = Department(name=body.name)
    db.add(department)
    db.flush()
    record(db, admin, "department.created", department.id, name=body.name)
    db.commit()
    return department


@router.put("/{department_id}", response_model=DepartmentOut)
def rename_department(
    department_id: RecordId, body: DepartmentIn, db: DbSession, admin: CurrentUser
):
    department = db.get(Department, department_id)
    if department is None:
        raise HTTPException(404, "Department not found")
    check_name_is_free(db, body.name, own_id=department.id)
    if department.name != body.name:
        record(
            db,
            admin,
            "department.renamed",
            department.id,
            changes={"name": [department.name, body.name]},
        )
        department.name = body.name
        db.commit()
    return department
