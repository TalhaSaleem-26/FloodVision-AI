#!/bin/sh
# The official image sources non-executable .sh init files.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv migration_password FV_MIGRATOR_PASSWORD
\getenv runtime_password FV_RUNTIME_PASSWORD
\getenv database_name POSTGRES_DB
CREATE ROLE fv_migrate LOGIN PASSWORD :'migration_password';
CREATE ROLE fv_runtime LOGIN PASSWORD :'runtime_password';
REVOKE CONNECT, TEMP ON DATABASE :"database_name" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"database_name" TO fv_migrate, fv_runtime;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO fv_migrate;
GRANT USAGE ON SCHEMA public TO fv_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE fv_migrate IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO fv_runtime;
SQL
