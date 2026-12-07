"""Add analysis attempt fencing and committed artifact metadata."""
from alembic import op

revision = "0004_inference"
down_revision = "0003_orchestration"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE analyses ADD COLUMN stage varchar(24), ADD COLUMN result_summary jsonb")
    op.execute('''
CREATE TABLE analysis_attempts (
	id UUID NOT NULL,
	analysis_id UUID NOT NULL,
	number INTEGER NOT NULL,
	token UUID NOT NULL,
	worker_id VARCHAR(100) NOT NULL,
	status VARCHAR(16) NOT NULL,
	lease_until TIMESTAMP WITH TIME ZONE NOT NULL,
	heartbeat_at TIMESTAMP WITH TIME ZONE NOT NULL,
	started_at TIMESTAMP WITH TIME ZONE NOT NULL,
	completed_at TIMESTAMP WITH TIME ZONE,
	cleaned_at TIMESTAMP WITH TIME ZONE,
	model_version VARCHAR(64) NOT NULL,
	error_code VARCHAR(48),
	error_message VARCHAR(140),
	CONSTRAINT pk_analysis_attempts PRIMARY KEY (id),
	CONSTRAINT uq_attempts_analysis_number UNIQUE (analysis_id, number),
	CONSTRAINT uq_attempts_id_analysis UNIQUE (id, analysis_id),
	CONSTRAINT ck_analysis_attempts_status CHECK (status IN ('active','succeeded','failed','abandoned')),
	CONSTRAINT ck_analysis_attempts_positive_number CHECK (number > 0),
	CONSTRAINT fk_analysis_attempts_analysis_id_analyses FOREIGN KEY(analysis_id) REFERENCES analyses (id) ON DELETE RESTRICT,
	CONSTRAINT uq_analysis_attempts_token UNIQUE (token)
)
    ''')
    op.execute('''
CREATE UNIQUE INDEX ix_attempts_active_analysis ON analysis_attempts (analysis_id) WHERE status = 'active'
    ''')
    op.execute('''
CREATE INDEX ix_attempts_status_lease ON analysis_attempts (status, lease_until)
    ''')
    op.execute('''
CREATE TABLE artifacts (
	id UUID NOT NULL,
	analysis_id UUID NOT NULL,
	attempt_id UUID NOT NULL,
	kind VARCHAR(48) NOT NULL,
	object_key VARCHAR(240) NOT NULL,
	filename VARCHAR(80) NOT NULL,
	media_type VARCHAR(64) NOT NULL,
	size_bytes BIGINT NOT NULL,
	sha256 VARCHAR(64) NOT NULL,
	model_version VARCHAR(64) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	CONSTRAINT pk_artifacts PRIMARY KEY (id),
	CONSTRAINT fk_artifacts_attempt_id_analysis_attempts FOREIGN KEY(attempt_id, analysis_id) REFERENCES analysis_attempts (id, analysis_id) ON DELETE RESTRICT,
	CONSTRAINT uq_artifacts_analysis_kind UNIQUE (analysis_id, kind),
	CONSTRAINT ck_artifacts_positive_size CHECK (size_bytes > 0),
	CONSTRAINT uq_artifacts_object_key UNIQUE (object_key)
)
    ''')


def downgrade():
    op.drop_table("artifacts")
    op.drop_table("analysis_attempts")
    op.drop_column("analyses", "result_summary")
    op.drop_column("analyses", "stage")
