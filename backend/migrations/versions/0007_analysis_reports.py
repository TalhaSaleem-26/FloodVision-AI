"""Add private scientific report publication records."""
import sqlalchemy as sa
from alembic import op

revision = "0007_analysis_reports"
down_revision = "0006_analysis_batches"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "analysis_reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("analysis_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("revision", sa.String(24), nullable=False),
        sa.Column("state", sa.String(10), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("claim", sa.Uuid()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("size_bytes", sa.Integer()),
        sa.Column("sha256", sa.String(64)),
        sa.Column("error_code", sa.String(48)),
        sa.ForeignKeyConstraint(
            ["analysis_id", "workspace_id"], ["analyses.id", "analyses.workspace_id"], ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("analysis_id", "revision", name="uq_analysis_reports_revision"),
        sa.CheckConstraint("state IN ('generating', 'ready', 'failed')", name="state"),
        sa.CheckConstraint("attempts BETWEEN 1 AND 3", name="attempts"),
        sa.CheckConstraint("(state = 'generating') = (claim IS NOT NULL AND lease_until IS NOT NULL)", name="lease"),
        sa.CheckConstraint("(state = 'ready') = (size_bytes IS NOT NULL AND sha256 IS NOT NULL)", name="publication"),
        sa.CheckConstraint("size_bytes > 0 AND sha256 ~ '^[a-f0-9]{64}$'", name="integrity"),
    )
    op.create_index("ix_analysis_reports_active", "analysis_reports", ["state", "lease_until"])


def downgrade():
    op.drop_table("analysis_reports")
