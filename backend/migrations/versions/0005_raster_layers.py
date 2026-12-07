"""Add durable raster generation state."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005_raster_layers"
down_revision = "0004_inference"
branch_labels = None
depends_on = None


def upgrade():
    op.create_unique_constraint("uq_analyses_id_workspace", "analyses", ["id", "workspace_id"])
    op.create_table(
        "analysis_raster_layers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("analysis_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("layer", sa.String(20), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("revision", sa.String(32), nullable=False),
        sa.Column("state", sa.String(8), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("claim", sa.Uuid()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("error_code", sa.String(48)),
        sa.Column("descriptor", JSONB()),
        sa.ForeignKeyConstraint(
            ["analysis_id", "workspace_id"], ["analyses.id", "analyses.workspace_id"],
            name="fk_analysis_raster_layers_analysis_id_analyses", ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("analysis_id", "layer", "source_sha256", "revision",
                            name="uq_raster_layers_identity"),
        sa.CheckConstraint("layer IN ('vv','vh','water_mask','water_probability')",
                           name="ck_analysis_raster_layers_layer"),
        sa.CheckConstraint("state IN ('pending','ready','failed')", name="ck_analysis_raster_layers_state"),
        sa.CheckConstraint("source_sha256 ~ '^[0-9a-f]{64}$' AND attempts >= 0",
                           name="ck_analysis_raster_layers_identity"),
        sa.CheckConstraint("(claim IS NULL) = (lease_until IS NULL)", name="ck_analysis_raster_layers_lease"),
        sa.CheckConstraint("(state = 'ready') = (descriptor IS NOT NULL)",
                           name="ck_analysis_raster_layers_publication"),
        sa.CheckConstraint("state = 'pending' OR claim IS NULL", name="ck_analysis_raster_layers_terminal_claim"),
    )
    op.create_index("ix_raster_layers_recovery", "analysis_raster_layers", ["state", "next_retry_at"])


def downgrade():
    op.drop_table("analysis_raster_layers")
    op.drop_constraint("uq_analyses_id_workspace", "analyses", type_="unique")
