# Phase 45.6D dashboard preflight

## Approval boundary

The workspace aggregate contract was approved and implemented. The authenticated dashboard is available from workspace details. The original audit below describes why the earlier analysis list was insufficient.

## Contract audit

| Dashboard input | Existing authorized source | Scope and limitation |
| --- | --- | --- |
| Workspace and role | GET /api/v1/workspaces/{workspace_id} | Returns the caller's current membership role. Existing role and revocation boundaries remain authoritative. |
| Recent analyses | GET /api/v1/analyses?workspace_id=…&limit=…&offset=… | Explicit workspace access check, descending creation time and ID, offset bounded at 10,000. Returns items and next_offset. No total, status/date/model filters, or search. |
| Analysis status and timing | AnalysisView from list and detail | pending_dispatch, queued, running, succeeded and failed. Includes stage, creation, queue, start and completion timestamps, plus sanitized failure fields. These describe individual records. |
| Water and duration | Successful worker result_summary | The JSON summary contains statistics, geospatial metadata and worker timing when present. The public schema does not type these nested keys. A terminal job timestamp is distinct from model or pipeline duration. |
| Geographic overview | Per-analysis result summary | Nullable source geospatial metadata. A CRS-aware parser must validate available bounds and transform them before display. There is no typed workspace location feed. Never derive coordinates from names. |
| Filename | Separate authorized upload response | AnalysisView exposes upload_id, not source filename. Per-row lookups would duplicate requests. Use the analysis ID unless a safe list projection is approved. |
| Artifacts | Analysis-scoped artifact list and download endpoints | The list exposes metadata. Downloads mint an authorized expiring URL. The dashboard summary needs neither signed URLs nor storage keys. |
| Activity | Existing analysis timestamps | A recent-analysis timeline can derive creation and terminal events within the displayed page. No authorized unified activity or audit feed exists. |
| Availability | GET /health/live and /health/ready | API liveness and dependency readiness are distinct from worker availability. Neither shows that every worker is healthy. |

The underlying worker produces predictions of surface water, including permanent water. The supported summary is neither a confirmed flood extent nor evidence of temporal change. Also retain the research distinction between validation IoU and independent geographic test IoU.

## Proposed additive contract for approval

Add `GET /api/v1/workspaces/{workspace_id}/analysis-summary` with a bounded half-open UTC creation window `from <= created_at < to`. Return effective bounds, generation time, total, a required count for each of the five persisted statuses, and UTC daily buckets containing creation counts grouped by current status. Include a nullable processing duration statistic with a sample count, based on terminal rows with valid start and completion times. Keep counts at zero for an empty population and statistics null where there are no eligible observations. Label duration as recorded start-to-completion elapsed time. Bucketed current status is a snapshot grouped by submission date, not historical status transitions.

Extend the existing scoped analysis list with optional creation-window and status filters if synchronized table filters are approved. Preserve default sort, response shape and existing callers. Defer model and free-text filters, the activity API, and a map endpoint. Recent-data water and geography can use validated per-record summaries, with unsupported or missing fields shown as unavailable.

Use bearer authentication and the existing workspace membership dependency for owner, editor and viewer. Return 404 for inaccessible workspaces and 401 without authentication. Filter and aggregate in PostgreSQL. Use database aggregate filters and UTC grouping with the existing workspace/creation index, `ix_analyses_workspace_created`. Check explain plans before adding another index. Keep worker fields, private storage data, and other tenants' rows outside responses. Verify empty sets, all five statuses, included/excluded boundary instants, absent and invalid timings, bounded filters, pagination stability for fixed records, each member role, revoked membership and tenant isolation. Verify the typed schema and retain the existing backend suite.

## Independent work

`src/dashboard/layout.ts` defines a versioned widget preference format, stable defaults, safe restoration and keyboard-friendly order changes. Preferences store only widget identifiers under an account/workspace key. No data requests or runtime dashboard routes were introduced. Three tests cover format recovery, reordering, and account/workspace isolation.

The index had no staged changes. The reported root `.gitignore` had no current diff. Its latest relevant committed change excludes Phase 43 generated local coverage output. The separate frontend ignore file excludes local coverage reports.

## Remaining verification and readiness

TypeScript, ESLint, production build and `npm test` passed. The original baseline had seven unit tests and the updated suite passed ten. Existing public and workspace preview browser suites passed at 14 viewports each, with seven axe scans passing. Initial public JavaScript remains 68.64 kB gzip. The layout module is independent of the runtime bundle.

## Implementation checkpoint and actual verification

The latest isolated browser run verified zero summary polling requests over two scheduled intervals after both logout and membership revocation. The dashboard now owns and clears its refresh interval when the route unmounts, the document becomes hidden, the active count reaches zero, or a request fails. The real-backend account suite also passed on this build.

- The summary returns `start`, `end`, `generated_at`, `total`, `counts`, `days`, and nullable `processing_duration`. The list accepts optional `start`, `end`, and `status`; omitted filters preserve the existing list behavior. Duration is recorded start-to-completion elapsed seconds for terminal records with start at or after submission and completion at or after start. It includes all elapsed time between those timestamps. The membership check precedes one PostgreSQL grouped query, and all aggregates derive from its statement snapshot. No migration was made. Query plans remain unmeasured.
- The complete backend suite passed 102 tests with one inherited TestClient warning. Coverage was 83.63% statements (1,946/2,327) and 73.13% branches (313/428).
- TypeScript, ESLint and production build passed. Public JavaScript is 68.65 kB gzip versus 68.64 kB. Lazy dashboard JS and CSS are 4.23 and 0.59 kB gzip. The dashboard uses native meters, daily submission bars with a table alternative, active jobs and failures from the latest 25 submissions, and recent lifecycle events derived from timestamps. Recent rows display predicted water coverage only when the worker summary supplies a valid percentage. The account bundle is 30.32 kB gzip.
- Chromium passed the production dashboard suite against loopback FastAPI and disposable PostGIS. It verified empty and synthetic populated dashboards at all 14 sizes, manual recovery after an interrupted request, widget and quick-navigation dialogs, an active count of three, and a server-side succeeded filter. Five axe scans passed in the seeded run. [Dashboard captures](screenshots/phase-45-6d/)
- The continuation added a fitted extent diagram for EPSG:4326 and EPSG:3857, with selected-analysis highlighting. Unsupported coordinate systems retain their source-coordinate text. Chromium verified synthetic projected bounds, 0% coverage, 0 km² estimated area, widget visibility persistence after reload, and empty and populated dashboards at all 14 viewport configurations. Three geography unit tests passed. The latest public JS is 68.65 kB gzip and dashboard JS/CSS are 4.83/0.72 kB gzip.
- A representative PostgreSQL plan on the small disposable fixture used a sequential scan and grouped aggregate. Planning took 8.005 ms and execution took 2.456 ms. This was a reduced aggregate probe, so it does not establish the full endpoint's production performance or justify an index change.
- Session restoration already treats an HTTP 401 as an anonymous first visit. The frontend now separately identifies the backend's explicit origin rejection and presents an accessible retry for service failures. The original screenshot had no network trace, so its exact cause remains unconfirmed. The post-change frontend suite passed 14 unit tests and both existing Chromium suites.
- The seeded browser suite also verified an active editor changing to viewer, then losing access while the dashboard was open. The real-backend account suite passed after that check, including session restoration, concurrent tab restoration and logout.
- Remaining work includes polling lifecycle verification, broader dashboard cache-isolation checks, a fresh combined backend regression run, and the full visual audit and redesign. Resume with those functional tests before starting the visual transformation. Phase 45.6E readiness is pending. Prior deployment gates include Firefox/WebKit, manual assistive technology, account page viewport coverage, refresh coordination without Web Locks and production Core Web Vitals.

## Final acceptance verification

- The fresh full backend run for the current backend source passed 102 tests with one inherited TestClient warning. Coverage was 83.63% statements and 73.13% branches. Subsequent acceptance changes were frontend-only.
- The full PostgreSQL aggregate projection, including duration count, sum, minimum and maximum, used a sequential scan and GroupAggregate on the disposable fixture. PostgreSQL examined 134 analysis rows in the aggregate scan, matched six, and reported 21 shared-buffer hits, 6.186 ms planning and 3.035 ms execution. The probe included a fixture workspace lookup and did not measure HTTP latency or production-scale performance.
- Production Chromium passed real API dashboard and account checks. Two old authenticated summary responses were held and released after logout and after signing in as another account in the same document. The new account could not access the old workspace and its new empty dashboard showed none of the old metrics or extents. Existing workspace-switch, revocation, polling and widget persistence tests also passed.
- Empty and populated dashboard, login, registration, onboarding, switcher, members and account settings passed the 14-configuration overflow matrix. The existing public and workspace suites each passed their four-route matrix.
