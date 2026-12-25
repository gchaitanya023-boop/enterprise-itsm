from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models import Role

MAX_ID = 2_147_483_647  # the largest id that the database can hold

# Saved in lowercase, so Ravi@x.com and ravi@x.com are the same account.
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=254,
        pattern=r"^[!-?A-~]+@[!-?A-~]+$",
    ),
]


FullName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=120,
        pattern=r"^[^\x00-\x1f]+$",
    ),
]
NewPassword = Annotated[str, Field(min_length=12, max_length=128)]
DepartmentId = Annotated[int, Field(ge=1, le=MAX_ID)]
TeamId = Annotated[int, Field(ge=1, le=MAX_ID)]


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    """What the API reveals about a user. The password hash is never included."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: Role
    department_id: int | None


class UserDetail(UserOut):
    team_id: int | None
    is_active: bool


class UserPage(BaseModel):
    items: list[UserDetail]
    total: int
    page_size: int


class UserCreate(BaseModel):
    email: Email
    full_name: FullName
    password: NewPassword
    role: Role
    department_id: DepartmentId | None
    team_id: TeamId | None = None


class UserUpdate(BaseModel):
    full_name: FullName
    role: Role
    department_id: DepartmentId | None
    team_id: TeamId | None
    is_active: bool


class PasswordReset(BaseModel):
    password: NewPassword


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: NewPassword
