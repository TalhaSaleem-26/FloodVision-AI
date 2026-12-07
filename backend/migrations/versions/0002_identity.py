"""Create identity, workspace membership, refresh state and audit tables."""

from alembic import op

revision = "0002_identity"
down_revision = "0001_postgis"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE users (
            id uuid CONSTRAINT pk_users PRIMARY KEY,
            email varchar(254) NOT NULL CONSTRAINT uq_users_email UNIQUE,
            display_name varchar(100) NOT NULL,
            password_hash text NOT NULL,
            platform_role varchar(16) NOT NULL DEFAULT 'user',
            status varchar(16) NOT NULL DEFAULT 'active',
            last_login_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_users_platform_role CHECK (platform_role IN ('user','administrator')),
            CONSTRAINT ck_users_status CHECK (status IN ('active','disabled')),
            CONSTRAINT ck_users_normalized_email CHECK (email = lower(email))
        );
        CREATE TABLE workspaces (
            id uuid CONSTRAINT pk_workspaces PRIMARY KEY,
            name varchar(100) NOT NULL,
            description varchar(1000),
            creator_id uuid NOT NULL CONSTRAINT fk_workspaces_creator_id_users
                REFERENCES users(id) ON DELETE RESTRICT,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE TABLE memberships (
            workspace_id uuid CONSTRAINT fk_memberships_workspace_id_workspaces
                REFERENCES workspaces(id) ON DELETE CASCADE,
            user_id uuid CONSTRAINT fk_memberships_user_id_users REFERENCES users(id) ON DELETE RESTRICT,
            role varchar(8) NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT pk_memberships PRIMARY KEY (workspace_id, user_id),
            CONSTRAINT ck_memberships_role CHECK (role IN ('owner','editor','viewer'))
        );
        CREATE INDEX ix_memberships_user_workspace ON memberships (user_id, workspace_id);
        CREATE TABLE refresh_sessions (
            id uuid CONSTRAINT pk_refresh_sessions PRIMARY KEY,
            user_id uuid NOT NULL CONSTRAINT fk_refresh_sessions_user_id_users REFERENCES users(id) ON DELETE CASCADE,
            digest varchar(64) NOT NULL CONSTRAINT uq_refresh_sessions_digest UNIQUE,
            family_id uuid NOT NULL,
            expires_at timestamptz NOT NULL,
            revoked_at timestamptz,
            replaced_by_id uuid CONSTRAINT fk_refresh_sessions_replaced_by_id_refresh_sessions
                REFERENCES refresh_sessions(id) ON DELETE SET NULL,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE UNIQUE INDEX ix_refresh_sessions_family_active
            ON refresh_sessions (family_id) WHERE revoked_at IS NULL;
        CREATE INDEX ix_refresh_sessions_user_family ON refresh_sessions (user_id, family_id);
        CREATE TABLE audit_events (
            id uuid CONSTRAINT pk_audit_events PRIMARY KEY,
            actor_id uuid CONSTRAINT fk_audit_events_actor_id_users REFERENCES users(id) ON DELETE SET NULL,
            workspace_id uuid CONSTRAINT fk_audit_events_workspace_id_workspaces
                REFERENCES workspaces(id) ON DELETE SET NULL,
            action varchar(64) NOT NULL,
            resource_type varchar(32) NOT NULL,
            resource_id uuid,
            request_id varchar(64) NOT NULL,
            details jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_audit_events_workspace_created ON audit_events (workspace_id, created_at);
        DO $policy$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fv_runtime') THEN
                REVOKE UPDATE, DELETE ON audit_events FROM fv_runtime;
                REVOKE INSERT, UPDATE, DELETE ON alembic_version FROM fv_runtime;
            END IF;
        END;
        $policy$;
    """)


def downgrade():
    for table in ("audit_events", "refresh_sessions", "memberships", "workspaces", "users"):
        op.drop_table(table)
