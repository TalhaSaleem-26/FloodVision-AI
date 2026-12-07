# FloodVision AI API

Phase 45.5 adds a dedicated CPU inference worker to the PostgreSQL-backed API, private storage, and durable job dispatch. Run PowerShell commands from `backend/`.

## Environment and dependencies

```powershell
# Create the environment only if backend/.venv is absent.
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -c "import sys; print(sys.executable, sys.version); assert sys.version_info[:2] == (3, 12) and sys.prefix != sys.base_prefix"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

`pyproject.toml` declares package metadata, Python compatibility, direct dependency ranges and the development extra. `requirements.txt` pins runtime and development dependencies, including transitive packages and Windows markers. Install from the pinned file to reproduce this phase. The local launcher imports the application from the source checkout. The recorded verification used Windows CPython 3.12.10.

## Local PostgreSQL and migrations

Copy `.env.example` to `.env` if absent. In that ignored file, configure independent random values for `FV_DB_ADMIN_PASSWORD`, `FV_MIGRATOR_PASSWORD`, and `FV_RUNTIME_PASSWORD`. Set the database and migration URLs from the examples with URL-encoded passwords. Use an independent high-entropy signing key of at least 32 bytes. Set the exact trusted browser origin. For explicit localhost HTTP development, set `FLOODVISION_AUTH_COOKIE_SECURE=false`.

```powershell
docker compose up -d --wait db
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
docker compose exec -T db psql -U fv_admin -d floodvision_dev -c "SELECT current_database(), current_setting('server_version'), PostGIS_Version()"
```

The default project is `floodvision-phase453`. Development binds only to `127.0.0.1:55433` and uses a named volume. The test service binds only to `127.0.0.1:55434` and uses disposable storage. Set `FV_DEV_DB_PORT` or `FV_TEST_DB_PORT` and update the URLs if a port is occupied. Use `docker compose stop db` to stop development while preserving its volume. Bootstrap creates separate admin, migration and runtime roles on first initialization. Changing Compose environment passwords after bootstrap requires a coordinated database credential rotation. Migrations run explicitly, outside API startup. Use an explicitly provisioned PostGIS database and a migration account with schema permissions.

If readiness returns 503, check `docker compose ps`, migration revision, the selected URL and runtime privileges. A connection failure and a schema mismatch have separate readiness check names. Keep database URLs and credentials out of copied command output. Use scoped `docker compose logs db` for local diagnostics.

## Configuration and server

```powershell
# Optional, if .env does not already exist.
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m app
```

The launcher uses loopback port 8000 by default and disables Uvicorn access logging so the application can log its safe route template once per request. Settings read `FLOODVISION_*` environment variables before the matching values in `backend/.env`. Factory callers can supply an explicit validated settings instance.

| Setting after the prefix | Default and behavior |
| --- | --- |
| `APP_NAME`, `APP_VERSION` | `FloodVision AI API`, `0.1.0`. The version uses three numeric components. |
| `ENVIRONMENT`, `DEBUG` | `development`, `false`. Environments are development, test and production. Debug enables development debug-level logs while responses stay sanitized. |
| `API_PREFIX` | `/api/v1`. The prefix applies to product routes. |
| `HOST`, `PORT` | `127.0.0.1`, `8000`. The launcher uses these binding settings. |
| `LOG_LEVEL` | `INFO`. Also accepts DEBUG, WARNING, ERROR and CRITICAL. |
| `CORS_ORIGINS`, `CORS_CREDENTIALS` | `[]`, `false`. Use a JSON array of explicit canonical origins, such as `["http://localhost:5173"]`. Production requires HTTPS origins. Credentialed requests require a nonempty list. |
| `DOCS_ENABLED` | Enabled by default for development and test. Production forces documentation and debug off and rejects explicit attempts to enable them. |
| `HEALTH_TIMEOUT_SECONDS` | `0.5`. Each required async readiness check receives this timeout, with an allowed range greater than zero through 10 seconds. |

## Endpoint contracts

| GET endpoint | Response |
| --- | --- |
| `/api/v1/info` | `200` with `name`, application `version` and router `api_version` of `v1`. |
| `/health/live` | `200` with `{"status":"live"}`. |
| `/health/ready` | `200` when required checks pass. If a database URL is configured, connectivity and the Alembic revision are required. PostgreSQL is otherwise unconfigured. Redis, object storage and ML workers remain unconfigured in this phase. A failed required check returns `503` with check statuses and the standard error fields. |
| `/openapi.json`, `/docs`, `/redoc` | JSON schema and documentation UI when enabled. Disabled routes return `404`. |

Errors use `code`, `message` and `request_id` when the status permits a response body. The API echoes a single `X-Request-ID` containing 1–64 ASCII letters, digits, dots, underscores or hyphens. It generates a fresh ID otherwise. Production request logs use JSON. Development logs are readable text. Both log the matched route template or an unmatched marker, with no raw URL or query string.

### Authentication and workspaces

All routes below are relative to `/api/v1`.

| Route | Request and result |
| --- | --- |
| `POST /auth/register` | JSON email, display_name and password. Returns 201 with the public user record. |
| `POST /auth/token` | JSON email and password; exact trusted Origin. Returns a bearer access token and a refresh cookie. |
| `POST /auth/refresh` | Exact trusted Origin and current refresh cookie. Returns a replacement cookie and access token, or 401. |
| `POST /auth/logout` | Exact trusted Origin; revokes the supplied cookie family, clears the cookie and returns 204. |
| `GET /auth/me` | Bearer access token; returns the current public user record. |
| `POST /workspaces`, `GET /workspaces` | Bearer required. Create with name and optional description, or list only accessible workspaces. |
| `GET /workspaces/{id}`, `PATCH /workspaces/{id}` | Members can read. Owners can edit name or description. |
| `GET /workspaces/{id}/members`, `POST /workspaces/{id}/members` | Owners can list or add an existing registered user by UUID and role. |
| `PATCH /workspaces/{id}/members/{user_id}`, `DELETE /workspaces/{id}/members/{user_id}` | Owners can change roles or remove memberships. The final owner is protected. |

List endpoints use bounded `limit` (1–100) and `offset` (0–10,000). Use `next_offset` to paginate. Workspace metadata and membership mutation requests are capped at 8 KiB along with authentication requests. Direct membership administration takes a known UUID and exposes no global directory. Invitations and workspace deletion are deferred.

For a browser client, keep the access token in memory and send it in `Authorization: Bearer …`. Send cookie requests with credentials and configure an explicit CORS origin and `FLOODVISION_CORS_CREDENTIALS=true` for cross-origin frontend use. The refresh cookie is host-only, HttpOnly, Secure by default, SameSite Strict by default, and scoped to the auth prefix. Keep the frontend and API same-site for this cookie strategy. Coordinate refresh across tabs and in-flight requests. A replay after rotation revokes the family, including access authorized by that family. Logout also invalidates family-bound access on subsequent requests. A 401 after refresh requires signing in again. Duplicate registration returns 409 and can reveal account existence; generic login errors cover missing, disabled and invalid accounts.

## Tests and coverage

```powershell
$testTemp = Join-Path .venv ([guid]::NewGuid().ToString())
.\.venv\Scripts\python.exe -B -m pytest --basetemp $testTemp -p no:cacheprovider -m "not postgres"
```

For the complete suite, start a fresh test-only service. Stop it after the run so its temporary data is discarded. Populate the two test URL variables from the same bootstrap credentials used for this test container.

```powershell
docker compose --profile test up -d --wait test-db
$env:PHASE453_TEST_DATABASE_URL = 'postgresql+psycopg://fv_runtime:<url-encoded-password>@127.0.0.1:55434/floodvision_test'
$env:PHASE453_TEST_MIGRATION_URL = 'postgresql+psycopg://fv_migrate:<url-encoded-password>@127.0.0.1:55434/floodvision_test'
$testTemp = Join-Path .venv ([guid]::NewGuid().ToString())
.\.venv\Scripts\python.exe -B -m pytest --basetemp $testTemp -p no:cacheprovider --cov=app --cov-branch --cov-report=term-missing --cov-report=json:.venv/coverage.json
docker compose --profile test stop test-db
```

The tests use isolated settings and a unique temporary directory in the backend environment. Integration tests refuse an existing application schema and run migration reversals only on the explicitly selected local test database. Test startup, migrations and SQL use PostgreSQL/PostGIS. The API contract tests run in-process.

## Architecture and next phase

The factory owns lifespan, middleware and router registration. Request dependencies read app-scoped settings and allow test overrides. Required readiness checks are injected cancellable async functions and run concurrently. Future network checks also need client-level timeouts. Health and API startup are independent of ML workers.

This backend is intended for local integration. Before public release, complete HTTPS and trusted proxy configuration, distributed rate limiting, email verification, account recovery, MFA, signing-key rotation, backup and recovery, and privacy and retention policies. [Phase 45.5 report](docs/PHASE_45_5_REPORT.md) · [Cloud compatibility](docs/CLOUD_DEPLOYMENT_COMPATIBILITY.md)

## Local storage and job dispatch

Set the Phase 45.4 values from `.env.example` in an ignored `.env`, using distinct random development and test credentials. Set the runtime and migration database URLs to the selected database. Use an explicit Compose project name when creating a new isolated environment. Existing project names select existing volumes.

```powershell
docker compose --profile orchestration up -d --wait db redis storage
.\.venv\Scripts\python.exe -m alembic upgrade head
docker compose --profile orchestration run storage-init
```

Host access defaults to PostgreSQL on port 55433, Redis on 56379, and S3 on 59000. All three ports bind to loopback. For the worker, use a separate ignored `.env.worker` with the same development bucket, credentials, and queue namespace as the API. Set its database, Redis, and S3 endpoints to the Compose service addresses `db:5432`, `redis:6379`, and `http://storage:9000`. Set `FV_WORKER_ENV_FILE` to select another ignored worker configuration.

```powershell
docker compose --profile worker up -d --build verification-worker
.\.venv\Scripts\python.exe -m app.workers.runner
```

Start the API in a separate shell using the existing launcher. Use `--once` with the dispatcher for a single bounded pass. The upload verification worker subscribes only to the verification queue. Use the inference profile for eligible analysis jobs. To stop verification, inference, and infrastructure without deleting persistent data, use `docker compose --profile worker --profile inference --profile orchestration stop verification-worker inference-worker db redis storage`.

### Upload and analysis workflow

1. Send a filename, declared content type, exact size, and hexadecimal SHA-256 to `POST /api/v1/workspaces/{id}/uploads`. Owners and editors receive a short-lived PUT target. Send the bytes directly to that URL with the signed content type and length. Browser clients should use a known-size Blob and let the browser set Content-Length.
2. Call `POST /api/v1/uploads/{id}/complete` and poll `GET /api/v1/uploads/{id}`. The verifier checks byte integrity and seals the exact bytes under a server-controlled key. The inference worker checks raster structure separately. Workspace members can list uploads at `GET /api/v1/workspaces/{id}/uploads`.
3. Send the workspace ID, completed upload ID, and optional analysis flags to `POST /api/v1/analyses` with an `Idempotency-Key`. HTTP 202 means durable admission. `GET /api/v1/analyses` and `GET /api/v1/analyses/{id}` return persisted status. A queued analysis has been dispatched and awaits an inference worker.

Check `/health/ready` for storage, database revision, Redis, and outbox admission. A broker outage can coexist with HTTP 200 readiness while the backlog remains within its limit. Keep signed URLs and credentials out of logs. Configure bucket CORS separately before testing browser delivery.

### Full integration tests

Start a fresh disposable test database and the separate test broker and storage services. Set `PHASE453_TEST_DATABASE_URL` and `PHASE453_TEST_MIGRATION_URL` as above. Set `PHASE454_TEST_ENABLED=1` and provide `PHASE454_TEST_S3_BUCKET=floodvision-test`, `PHASE454_TEST_S3_ENDPOINT=http://127.0.0.1:59001`, `PHASE454_TEST_S3_ACCESS_KEY`, `PHASE454_TEST_S3_SECRET_KEY`, and `PHASE454_TEST_REDIS_URL` for the test broker on port 56380. Bootstrap the test bucket with the same test S3 settings passed as `FLOODVISION_S3_*` to `python -m app.integrations.bootstrap` in a separate shell.

```powershell
docker compose --profile test --profile test-orchestration up -d --wait test-db test-redis test-storage
$testTemp = Join-Path .venv ([guid]::NewGuid().ToString())
.\.venv\Scripts\python.exe -B -m pytest --basetemp $testTemp -p no:cacheprovider --cov=app --cov-branch --cov-report=term-missing --cov-report=json:.venv/phase454-coverage.json
docker compose --profile test --profile test-orchestration stop test-db test-redis test-storage
```

The test profile uses temporary storage. Stop it to reset between complete runs. Keep development databases and buckets out of test environment variables.

## Dedicated CPU inference worker

Select an isolated project and queue namespace before launch. Historical synthetic Phase 45.4 jobs are transport tests and are unsuitable for inference verification. Use the worker environment configuration described above plus `FLOODVISION_INFERENCE_MANIFEST_SHA256` from a separately trusted bundle record. Set `FV_INFERENCE_ENV_FILE` to the worker's ignored environment file. Compose mounts the authorized bundle from `FV_INFERENCE_BUNDLE_PATH` read-only. The build context admits package source and dependencies only.

```powershell
docker compose --profile inference up -d --build --wait inference-worker
docker compose --profile inference exec -T inference-worker cat /scratch/worker-ready.json
```

Use serial Celery execution per Linux inference container. Scale independent containers for concurrency. The default deployment limits are two CPUs, 2 GiB of container memory and 512 MiB of temporary space. The worker uses one PyTorch computation thread, 16 MiB input limit, four million raster pixels, 64 tiles, 500,000 vector pixels, 5,000 vector regions and a 64 MiB accumulator budget. Adjust these with the Phase 45.5 settings and the container quota together. Start the dispatcher with `FLOODVISION_INFERENCE_RECONCILIATION_ENABLED=true` only for an explicitly selected inference project.

The analysis detail response includes stage, scientific input status, model provenance, water statistics, geometry fidelity when requested, warnings and timings. Use `GET /api/v1/analyses/{id}/artifacts` for committed metadata and `GET /api/v1/analyses/{id}/artifacts/{artifact_id}/download` for a short-lived private URL. Workspace access is checked on each API call. An already-issued URL can remain usable until it expires. Results represent predicted surface water and require independent interpretation.

### Real CPU smoke test

The smoke script starts and shuts down a loopback API on port 8015 and briefly stops and restores its storage service to exercise durable retry. Run it only in a new project named `floodvision-phase455-audit-<id>` with its own dev database, bucket, and `floodvision-455-dev` queue namespace. Start the dedicated database, Redis, storage and both workers in that project. Initialize its private bucket and migrate it to head. Keep all Phase 45.4 projects stopped or on different endpoints.

Configure the host API with its runtime database URL, storage and broker settings, signing key, `FLOODVISION_AUTH_ORIGIN=http://127.0.0.1:8015` and insecure cookies explicitly for that loopback run. Set `PHASE455_PROJECT` and `PHASE455_ENV_FILE` to the dedicated project and its ignored Compose environment file.

```powershell
$env:PHASE455_FIXTURE = '.venv/phase455-fixture.json'
Get-Content -Raw tests/worker_sar_fixture.py |
  docker compose --env-file $env:PHASE455_ENV_FILE -p $env:PHASE455_PROJECT exec -T inference-worker python -B - |
  Set-Content -Encoding UTF8 $env:PHASE455_FIXTURE
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe -B tests/e2e_inference.py
```

The fixture script generates synthetic GeoTIFFs and a direct CPU comparison inside the worker. The smoke script compares output hashes and statistics, exercises invalid inputs, checks artifact access, redelivers a completed job, and verifies recovery after an actual storage interruption.
