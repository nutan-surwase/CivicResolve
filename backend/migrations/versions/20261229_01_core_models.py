"""Create first reviewed core tables (grievances and audit only).

This is a partial foundation, not the complete CivicResolve schema migration.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261229_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "grievances",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("name", sa.String(255)), sa.Column("language", sa.String(32)),
        sa.Column("category_id", sa.String(128)), sa.Column("category", sa.String(255)),
        sa.Column("description", sa.Text()), sa.Column("location", sa.Text()),
        sa.Column("urgency", sa.String(32)), sa.Column("status", sa.String(64)),
        sa.Column("department", sa.String(255)), sa.Column("sensitive", sa.Integer()),
        sa.Column("duplicate_group", sa.String(128)), sa.Column("created_at", sa.String(64)),
        sa.Column("due_at", sa.String(64)), sa.Column("confidence", sa.Float()),
        sa.Column("resolution", sa.Text()), sa.Column("disputed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("assigned_to", sa.String(255)), sa.Column("latitude", sa.Float()), sa.Column("longitude", sa.Float()),
    )
    op.create_table(
        "audit",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("grievance_id", sa.String(128)), sa.Column("actor", sa.String(255)),
        sa.Column("model", sa.String(255)), sa.Column("confidence", sa.Float()),
        sa.Column("timestamp", sa.String(64)), sa.Column("action", sa.String(255)),
        sa.Column("reasoning", sa.Text()),
    )
    op.create_index("ix_audit_grievance_id", "audit", ["grievance_id"])


def downgrade() -> None:
    op.drop_index("ix_audit_grievance_id", table_name="audit")
    op.drop_table("audit")
    op.drop_table("grievances")
