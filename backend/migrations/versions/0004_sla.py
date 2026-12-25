"""Add SLA deadlines and escalation to incidents."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TIMES = (
    "response_due_at",
    "responded_at",
    "resolve_due_at",
    "on_hold_since",
    "escalated_at",
)


def upgrade():
    for name in TIMES:
        op.add_column(
            "incidents", sa.Column(name, sa.DateTime(timezone=True), nullable=True)
        )
    op.add_column(
        "incidents",
        sa.Column(
            "paused_seconds", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
    )

    # Give the incidents that already exist their deadlines.
    op.execute("""
        UPDATE incidents SET
            response_due_at = created_at + CASE priority
                WHEN 'critical' THEN interval '15 minutes'
                WHEN 'high' THEN interval '1 hour'
                WHEN 'medium' THEN interval '4 hours'
                ELSE interval '8 hours' END,
            resolve_due_at = created_at + CASE priority
                WHEN 'critical' THEN interval '4 hours'
                WHEN 'high' THEN interval '8 hours'
                WHEN 'medium' THEN interval '24 hours'
                ELSE interval '72 hours' END,
            responded_at = CASE WHEN assignee_id IS NOT NULL THEN updated_at END,
            on_hold_since = CASE WHEN status = 'on_hold' THEN updated_at END
    """)
    op.alter_column("incidents", "response_due_at", nullable=False)
    op.alter_column("incidents", "resolve_due_at", nullable=False)
    op.create_index(
        op.f("ix_incidents_resolve_due_at"), "incidents", ["resolve_due_at"]
    )


def downgrade():
    op.drop_index(op.f("ix_incidents_resolve_due_at"), table_name="incidents")
    op.drop_column("incidents", "paused_seconds")
    for name in TIMES:
        op.drop_column("incidents", name)
