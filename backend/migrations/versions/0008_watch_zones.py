"""Add watch zones, bounded runs and workspace notifications."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0008_watch_zones"
down_revision = "0007_analysis_reports"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "watch_zones", sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False), sa.Column("description", sa.String(300), nullable=False),
        sa.Column("bounds", JSONB(), nullable=False), sa.Column("interval_hours", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False), sa.Column("notify", sa.Boolean(), nullable=False),
        sa.Column("next_check", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_success", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("id", "workspace_id"),
        sa.CheckConstraint("interval_hours BETWEEN 6 AND 168", name="interval"),
    )
    op.create_index("ix_watch_zones_due", "watch_zones", ["enabled", "next_check"])
    op.create_table(
        "watch_runs", sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("zone_id", sa.Uuid(), nullable=False), sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(12), nullable=False), sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("lease_until", sa.DateTime(timezone=True)), sa.Column("claim", sa.Uuid()), sa.Column("context", JSONB()),
        sa.ForeignKeyConstraint(["zone_id", "workspace_id"], ["watch_zones.id", "watch_zones.workspace_id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("zone_id", "scheduled_at"),
        sa.CheckConstraint("state IN ('running','succeeded','unavailable')", name="state"),
        sa.CheckConstraint("attempts BETWEEN 1 AND 3", name="attempts"),
    )
    op.create_index("ix_watch_runs_recovery", "watch_runs", ["state", "lease_until"])
    op.create_table(
        "workspace_notifications", sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False), sa.Column("zone_id", sa.Uuid(), nullable=False),
        sa.Column("recipient_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("scene_id", sa.String(200), nullable=False), sa.Column("title", sa.String(180), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["zone_id", "workspace_id"], ["watch_zones.id", "watch_zones.workspace_id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("zone_id", "recipient_id", "scene_id"),
    )
    op.create_index("ix_workspace_notifications_recipient", "workspace_notifications", ["workspace_id", "recipient_id", "created_at"])


def downgrade():
    op.drop_table("workspace_notifications")
    op.drop_table("watch_runs")
    op.drop_table("watch_zones")
