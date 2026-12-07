"""Add durable, workspace-scoped analysis groups."""
import sqlalchemy as sa
from alembic import op

revision = "0006_analysis_batches"
down_revision = "0005_raster_layers"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "analysis_batches",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("creator_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("id", "workspace_id", name="uq_analysis_batches_id_workspace"),
        sa.UniqueConstraint("workspace_id", "creator_id", "idempotency_key", name="uq_analysis_batches_idempotency"),
    )
    op.create_index("ix_analysis_batches_workspace_created", "analysis_batches", ["workspace_id", "created_at", "id"])
    op.create_table(
        "analysis_batch_children",
        sa.Column("batch_id", sa.Uuid(), primary_key=True),
        sa.Column("position", sa.Integer(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("analysis_id", sa.Uuid(), nullable=False),
        sa.Column("retried_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["batch_id", "workspace_id"], ["analysis_batches.id", "analysis_batches.workspace_id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["analysis_id", "workspace_id"], ["analyses.id", "analyses.workspace_id"], ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("analysis_id"),
        sa.CheckConstraint("position >= 0 AND position < 100", name="position"),
    )


def downgrade():
    op.drop_table("analysis_batch_children")
    op.drop_table("analysis_batches")
