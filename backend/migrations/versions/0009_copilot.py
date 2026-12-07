"""Persist private workspace Copilot conversations."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0009_copilot"
down_revision = "0008_watch_zones"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "copilot_conversations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(80), nullable=False),
        sa.Column("messages", JSONB(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_copilot_conversations_owner_updated", "copilot_conversations", ["workspace_id", "owner_id", "updated_at", "id"])


def downgrade():
    op.drop_table("copilot_conversations")
