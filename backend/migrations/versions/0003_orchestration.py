"""Add upload integrity, analysis ownership and durable dispatch state."""

from alembic import op

revision = "0003_orchestration"
down_revision = "0002_identity"
branch_labels = None
depends_on = None


def upgrade():
    op.execute('''
CREATE TABLE uploads (
	id UUID NOT NULL,
	workspace_id UUID NOT NULL,
	creator_id UUID NOT NULL,
	filename VARCHAR(120) NOT NULL,
	content_type VARCHAR(64) NOT NULL,
	expected_size BIGINT NOT NULL,
	expected_sha256 VARCHAR(64) NOT NULL,
	staging_key VARCHAR(220) NOT NULL,
	sealed_key VARCHAR(220) NOT NULL,
	verified_size BIGINT,
	verified_sha256 VARCHAR(64),
	status VARCHAR(16) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	completed_at TIMESTAMP WITH TIME ZONE,
	cleaned_at TIMESTAMP WITH TIME ZONE,
	error_code VARCHAR(48),
	claim UUID,
	lease_until TIMESTAMP WITH TIME ZONE,
	attempts INTEGER NOT NULL,
	CONSTRAINT pk_uploads PRIMARY KEY (id),
	CONSTRAINT uq_uploads_id UNIQUE (id, workspace_id),
	CONSTRAINT ck_uploads_status CHECK (status IN ('pending','verifying','completed','failed','expired')),
	CONSTRAINT ck_uploads_positive_size CHECK (expected_size > 0),
	CONSTRAINT ck_uploads_completed_integrity CHECK (status <> 'completed' OR (verified_size IS NOT NULL AND verified_sha256 IS NOT NULL AND verified_size = expected_size AND verified_sha256 = expected_sha256 AND completed_at IS NOT NULL)),
	CONSTRAINT fk_uploads_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES workspaces (id) ON DELETE RESTRICT,
	CONSTRAINT fk_uploads_creator_id_users FOREIGN KEY(creator_id) REFERENCES users (id) ON DELETE RESTRICT,
	CONSTRAINT uq_uploads_staging_key UNIQUE (staging_key),
	CONSTRAINT uq_uploads_sealed_key UNIQUE (sealed_key)
)
    ''')
    op.execute('''
CREATE INDEX ix_uploads_status_expiry ON uploads (status, expires_at)
    ''')
    op.execute('''
CREATE INDEX ix_uploads_workspace_created ON uploads (workspace_id, created_at, id)
    ''')
    op.execute('''
CREATE TABLE analyses (
	id UUID NOT NULL,
	workspace_id UUID NOT NULL,
	creator_id UUID NOT NULL,
	upload_id UUID NOT NULL,
	options JSONB NOT NULL,
	model_version VARCHAR(64) NOT NULL,
	status VARCHAR(20) NOT NULL,
	idempotency_key VARCHAR(128) NOT NULL,
	fingerprint VARCHAR(64) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	queued_at TIMESTAMP WITH TIME ZONE,
	started_at TIMESTAMP WITH TIME ZONE,
	completed_at TIMESTAMP WITH TIME ZONE,
	error_code VARCHAR(48),
	error_message VARCHAR(140),
	attempts INTEGER NOT NULL,
	CONSTRAINT pk_analyses PRIMARY KEY (id),
	CONSTRAINT fk_analyses_upload_id_uploads FOREIGN KEY(upload_id, workspace_id) REFERENCES uploads (id, workspace_id) ON DELETE RESTRICT,
	CONSTRAINT uq_analyses_idempotency UNIQUE (workspace_id, creator_id, idempotency_key),
	CONSTRAINT ck_analyses_status CHECK (status IN ('pending_dispatch','queued','running','succeeded','failed')),
	CONSTRAINT fk_analyses_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES workspaces (id) ON DELETE RESTRICT,
	CONSTRAINT fk_analyses_creator_id_users FOREIGN KEY(creator_id) REFERENCES users (id) ON DELETE RESTRICT
)
    ''')
    op.execute('''
CREATE INDEX ix_analyses_status ON analyses (status)
    ''')
    op.execute('''
CREATE INDEX ix_analyses_workspace_created ON analyses (workspace_id, created_at, id)
    ''')
    op.execute('''
CREATE TABLE outbox_events (
	id UUID NOT NULL,
	kind VARCHAR(32) NOT NULL,
	aggregate_id UUID NOT NULL,
	payload JSONB NOT NULL,
	request_id VARCHAR(64) NOT NULL,
	state VARCHAR(12) NOT NULL,
	attempts INTEGER NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	next_retry_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	claim UUID,
	lease_until TIMESTAMP WITH TIME ZONE,
	published_at TIMESTAMP WITH TIME ZONE,
	error_code VARCHAR(48),
	CONSTRAINT pk_outbox_events PRIMARY KEY (id),
	CONSTRAINT ck_outbox_events_state CHECK (state IN ('pending','claimed','published','dead'))
)
    ''')
    op.execute('''
CREATE INDEX ix_outbox_events_dispatch ON outbox_events (state, next_retry_at, created_at)
    ''')


def downgrade():
    for table in ("outbox_events", "analyses", "uploads"):
        op.drop_table(table)
