"""Create incidents and incident_comments."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def required_text(name, length=20, **options):
    return sa.Column(name, sa.String(length), nullable=False, **options)


def time(name, required=True):
    default = sa.func.now() if required else None
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=default,
        nullable=not required,
    )


def user_key(table, column):
    return sa.ForeignKeyConstraint(
        [column], ["users.id"], name=op.f(f"fk_{table}_{column}"), ondelete="RESTRICT"
    )


def one_of(column, *values):
    allowed = ", ".join(f"'{value}'" for value in values)
    return sa.CheckConstraint(
        f"{column} IN ({allowed})", name=op.f(f"ck_incidents_{column}")
    )


def upgrade():
    op.create_table(
        "incidents",
        sa.Column("id", sa.Integer(), nullable=False),
        required_text("title", 150),
        sa.Column("description", sa.Text(), nullable=False),
        required_text("category"),
        required_text("impact"),
        required_text("urgency"),
        required_text("priority"),
        required_text("status", server_default=sa.text("'new'")),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("requester_id", sa.Integer(), nullable=False),
        sa.Column("assignee_id", sa.Integer(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        time("created_at"),
        time("updated_at"),
        time("resolved_at", required=False),
        time("closed_at", required=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_incidents")),
        user_key("incidents", "requester_id"),
        user_key("incidents", "assignee_id"),
        one_of(
            "category", "hardware", "software", "network", "email", "access", "other"
        ),
        one_of("impact", "person", "team", "company"),
        one_of("urgency", "low", "medium", "high"),
        one_of("priority", "low", "medium", "high", "critical"),
        one_of("status", "new", "in_progress", "on_hold", "resolved", "closed"),
    )
    for column in ("status", "requester_id", "assignee_id"):
        op.create_index(op.f(f"ix_incidents_{column}"), "incidents", [column])

    op.create_table(
        "incident_comments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("incident_id", sa.Integer(), nullable=False),
        sa.Column("author_id", sa.Integer(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "is_internal", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        time("created_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_incident_comments")),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name=op.f("fk_incident_comments_incident_id"),
            ondelete="RESTRICT",
        ),
        user_key("incident_comments", "author_id"),
    )
    op.create_index(
        op.f("ix_incident_comments_incident_id"), "incident_comments", ["incident_id"]
    )


def downgrade():
    op.drop_table("incident_comments")
    op.drop_table("incidents")
