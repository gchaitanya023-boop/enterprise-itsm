"""Create an administrator:  python -m app.create_admin"""

from getpass import getpass

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.database.session import engine
from app.models import AuditLog, Role, User
from app.schemas.user import Email


def create_admin(db: Session, email: str, full_name: str, password: str) -> User:
    try:
        email = TypeAdapter(Email).validate_python(email)
    except ValidationError:
        raise ValueError("That is not a valid email address") from None
    full_name = full_name.strip()
    if not 1 <= len(full_name) <= 120:
        raise ValueError("Enter a name of up to 120 characters")
    if not 12 <= len(password) <= 128:
        raise ValueError("The password must have 12 to 128 characters")
    if db.scalar(select(User).where(User.email == email)):
        raise ValueError("A user with that email already exists")

    user = User(
        email=email,
        full_name=full_name,
        password_hash=hash_password(password),
        role=Role.ADMIN,
    )
    db.add(user)
    db.flush()  # gives the user an id
    db.add(
        AuditLog(
            action="user.created",
            entity_type="user",
            entity_id=user.id,
            details={"source": "command line", "role": Role.ADMIN},
        )
    )
    db.commit()
    return user


def main():
    email = input("Email: ")
    full_name = input("Full name: ")
    password = getpass("Password (12+ characters, hidden while you type): ")
    if password != getpass("Repeat password: "):
        raise SystemExit("The passwords do not match")
    try:
        with Session(engine) as db:
            user = create_admin(db, email, full_name, password)
            print("Administrator created:", user.email)
    except ValueError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
