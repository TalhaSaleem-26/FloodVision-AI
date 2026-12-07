# Phase 45.6E Analysis Studio

The workspace Studio provides a staged SAR file workflow, private upload, server verification, configurable outputs, job monitoring, analysis history, result metadata and on-demand artifact retrieval. Workspace roles and authorization remain server enforced. The route and its stylesheet load separately.

The checksum worker reads 1 MiB slices and uses incremental SHA-256. The browser uses a signed PUT with the prescribed content type and browser-generated Content-Length. Upload progress reports actual bytes. Job progress remains indeterminate. A stable idempotency key is reused for the same submission intent. Polling serializes requests, backs off on transient failures, and stops at terminal states or route unmount. Outputs distinguish missing values from zero.

## Actual verification

Chromium registered a disposable user, created a workspace, uploaded a synthetic 544×544 dual-band GeoTIFF, verified the sealed input, requested raster, vector and area products and observed successful CPU inference through the isolated outbox and Celery workers. The browser checked SHA-256 for all six authorized artifact responses and found the analysis in history and dashboard. The latest run took 26.071 seconds including artifact retrieval and navigation. Pipeline elapsed time was 3.680 seconds. It reported 50.766% predicted water coverage, 16.804 km² estimated mapped water area and 295,936 valid pixels. These are synthetic-fixture results.

Studio selection and results passed 14 Chromium viewport configurations and two sampled axe scans. Invalid file selection was rejected in the browser. Initial public JS remained 68.91 kB gzip, Studio JS/CSS were 5.91/1.20 kB gzip and the checksum worker was 18.36 kB raw.

[Desktop Studio](screenshots/phase-45-6e/selection-1440.png) · [Mobile Studio](screenshots/phase-45-6e/selection-390.png) · [Tablet Studio](screenshots/phase-45-6e/selection-768.png) · [Verified input](screenshots/phase-45-6e/verified.png) · [Results and artifacts](screenshots/phase-45-6e/results-1440.png) · [History](screenshots/phase-45-6e/history.png)

## Deployment and outstanding verification

The local verification used an exact-origin CORS rule on a private disposable bucket for PUT and GET with Content-Type allowed. Cloud providers require separate browser preflight and signed request verification. Preserve HTTPS, secure cookies, signed hostname, private storage and service-side limits. The backend caps the schema at 128 MiB and defaults to 16 MiB at service and worker level. Surface-water predictions can include permanent water and cannot establish new inundation or operational warnings.

Remaining acceptance work includes expanded Studio failure and security tests, direct pipeline comparison, provider-specific compatibility, fitted bounds preview, source filenames in history, and additional progress and processing screenshots. Phase 45.6F awaits approval.

## Acceptance continuation

- Added a fitted geographic envelope with coordinate text for EPSG:4326 and EPSG:3857. Other CRS values retain labelled source coordinates where available. This is a metadata preview rather than raster imagery. Build verification passed. A fresh real-inference browser capture of this view remains open.
- History filename blocker: `AnalysisView` exposes `upload_id`; the workspace upload list is independently paginated. Approve an additive read-only `source_filename` on analysis list items, joined once using both upload and workspace IDs after membership filtering. Existing detail filename lookup remains available. No backend contract changed.
- Full backend regression passed: 102 tests, one inherited Starlette TestClient deprecation warning, 83.63% statement coverage and 73.13% branch coverage.
- Frontend lint, TypeScript, production build, 23 unit tests and both public and workspace Chromium suites passed. Eight Studio tests cover file names, size bounds and zero versus missing metrics. The prerender step emitted a dependency-scan shutdown warning and completed. Public JS is 68.91 kB gzip, Studio JS/CSS are 6.48/1.30 kB gzip, shared geography JS is 0.34 kB gzip and the checksum worker is 18.36 kB raw.
- Direct offline inference reused the browser fixture, production bundle, options and worker input basename. The mask, probability raster, original GeoJSON and simplified GeoJSON matched the browser analysis SHA-256 byte for byte. With a different basename the hashes differed because raster tags and vector properties include the source basename. Direct coverage was 50.765706098615915%, area was 16.803578556702963 km² and valid pixels were 295,936, matching the displayed rounded values. Report and manifest hashes were excluded because their metadata varies between runs. Full scientific metadata parity was not checked.
- Resume with the isolated browser acceptance suite for the geographic preview, then remaining failure and authorization scenarios and progress-state screenshots. Prior screenshots are linked above. No Phase 45.6F work has begun.

## Additive contract acceptance

The analysis list now projects nullable source_filename from its associated upload using both upload ID and workspace ID in one SQL query. Pagination, date and status filters and tenant filtering are preserved. Studio history uses the generated field. PostgreSQL tests checked filename correctness across filtered and paginated responses and outsider denial. No migration was needed.

The full backend suite passed 102 tests with one inherited TestClient warning. Lint, TypeScript, production build, 23 frontend unit tests and public, workspace, account, dashboard and Studio Chromium suites passed. The dashboard run exercised the empty-workspace path. The fresh Studio run verified the fitted preview with EPSG:4326, the history filename, six artifact digests and 14 viewport configurations, with two sampled axe scans. It took 32.450 seconds including retrieval and navigation, with 4.469 seconds recorded for pipeline processing. Public JS was 68.91 kB gzip and Studio JS/CSS were 6.50/1.30 kB gzip.

[Geographic preview](screenshots/phase-45-6e/geographic-preview.png) · [History filename](screenshots/phase-45-6e/history.png)

The earlier four byte-identical scientific artifacts remain verified. Full scientific metadata parity, a real EPSG:3857 Studio job and the expanded failure and authorization browser matrix are still outstanding. The current EPSG:3857 transform is covered by the shared geography unit test.

Final filename-contract backend coverage was 83.64% statements (1,948/2,329) and 73.36% branches (314/428). Firefox and WebKit remained unavailable for browser regression. The Git index was empty at the end of verification.

## Remaining acceptance matrix

| Requirement | Outcome | Evidence |
| --- | --- | --- |
| Scientific metadata parity | Passed | The direct CPU run and retained browser result matched exactly across model, geospatial metadata, pixel statistics, area analytics, tiling, vectorization, geometry processing and warnings after excluding source paths and run-specific metadata. The prior four artifact SHA-256 matches still stand. |
| EPSG:3857 browser workflow | Passed for raster outputs | Real upload, verification, CPU inference and four artifact SHA-256 checks passed. The fitted view displayed west/south/east/north as 0, 0, 0.048868 and 0.048868 degrees. Selection and results passed 14 sizes and two sampled axe checks. Latest run took 22.616 s including retrieval and navigation, with 2.016 s recorded for pipeline processing. |
| EPSG:3857 area option | Failed on this fixture | Area-enabled execution returned the sanitized geospatial_error. The passing projected run disabled area and vectors. Area correctly displayed Unavailable. No protected ML changes were made. |
| Upload interruption and retry | Passed with controlled browser transport | The browser aborted its first PUT and retried the same signed target. The retried PUT, immutable verification and analysis ran against real services. |
| Ambiguous submission and idempotent replay | Passed with controlled browser transport | FastAPI accepted the first POST before the response was discarded. The retry used the same idempotency key and returned the same analysis ID. |
| Checksum rejection, viewer mutation denial, cross-workspace upload and analysis denial | Passed in existing real-service regression | The retained 102-test run covers digest_mismatch, size mismatch, viewer 403, tenant 404 and concurrent replay. It was reused because this checkpoint changed only the browser test. |
| Additional failure and authorization scenarios | Open | Signed upload and download expiry on the provider, worker/storage outage in the Studio, optional outputs all disabled in this browser flow, live role change and revocation in Studio, logout during Studio operations, and stale Studio data across logout, workspace and account changes still need dedicated verification. Earlier worker and dashboard evidence is separate. |
| Transient evidence | Partial | Captured checksum, transfer and transfer recovery using delayed or interrupted transport. The verified and projected result captures are genuine. Separate in-progress verification, queued and running captures were not verified. |

[Checksum](screenshots/phase-45-6e/checksum.png) · [Upload transfer](screenshots/phase-45-6e/upload-transfer.png) · [Transfer recovery](screenshots/phase-45-6e/transfer-recovery.png) · [Projected geographic preview](screenshots/phase-45-6e/geographic-preview.png)

No application bundle changed. Initial public JavaScript remains 68.91 kB gzip. The isolated test workers were stopped after each run. Phase 45.6F remains gated.

The final projected replay additionally captured the application's [verification check](screenshots/phase-45-6e/verification-check.png) and a genuine [running job](screenshots/phase-45-6e/running.png) from the live API. A separate queued capture was not obtained. The final replay completed in 19.449 seconds including artifact retrieval and navigation, with 1.566 seconds of recorded pipeline time, four verified artifacts, 14 viewport configurations and two sampled axe checks. This supersedes the earlier timing sample without replacing it as historical evidence.

## Final closure audit

| Requirement | Classification | Evidence |
| --- | --- | --- |
| EPSG:3857 ground area | Documented supported limitation | AreaAnalyzer explicitly requires EPSG:4326 and rejects other CRSs with “Area analyzer currently requires EPSG:4326.” It separately requires a north-up, unsheared affine transform and valid geographic bounds. The API sanitizes this as geospatial_error. Studio now explains the requirement and leaves the choice to the user. |
| Queued state | Passed | Paused only the disposable inference consumer, captured the actual queued API state, resumed consumption and observed terminal success. [Queued screenshot](screenshots/phase-45-6e/queued.png) |
| Same-browser account switch and delayed response after logout | Passed | Held a real authorized analysis detail response until the next account signed in, then released it. No old result or artifact UI appeared. |
| Cross-workspace artifact access | Passed | Real API returned 404 for both the old analysis artifact list and its download-grant route when called by the second account. |
| Interrupted transfer and duplicate-safe submission recovery | Passed | Controlled browser interruption and dropped response against real services. The same upload target was retried and the same idempotency key returned the same analysis ID. |
| Active-session security | Passed | See the two-blocker closure verification below. |
| Presigned upload and artifact expiry | Passed | Real provider returned 403 for expired PUT and GET. Fresh authorized targets recovered. |
| Temporary API interruption | Passed with controlled transport | One history request was aborted and manual refresh recovered against the actual API. |
| Actual API and object-storage outage | Passed | See the two-blocker closure verification below. |

TypeScript, ESLint, production build, 23 unit tests and public and workspace Chromium suites passed. The updated Studio browser check passed 14 viewport configurations, two sampled axe scans and four artifact digests. Public JavaScript remains 68.91 kB gzip and Studio JavaScript is 6.57 kB gzip. The inherited Vite dependency-scan shutdown warning did not prevent the build. Backend application code did not change. Existing backend baseline is 102 passing tests. Phase 45.6F remains gated.

Provider expiry passed against VersityGW with ten-second grants. Withholding the real initialization response caused the signed PUT to return 403. Explicit reselection requested a fresh target and the workflow succeeded. An expired artifact GET returned 403 and a fresh authorized grant worked. A separate one-request browser abort verified history recovery against the real API. That test did not stop the API service. An actual storage-service outage was not exercised in this closure run.

## Two-blocker closure verification

The dedicated Chromium suite in frontend/tests/studio-closure.mjs passed against the disposable FastAPI, PostgreSQL, Redis, VersityGW and CPU worker stack.

| Requirement | Result | Evidence |
| --- | --- | --- |
| Revocation and logout during active analysis monitoring | Passed | A real queued analysis was held by pausing the isolated consumer. Revocation cleared the viewer's Studio data and logout cleared the owner's session. Both stopped polling across more than two polling intervals. The old owner bearer returned 401. |
| Role downgrade and mutation denial | Passed | An editor downgraded to viewer in the open Studio. Focus revalidation removed the upload controls. Both upload initialization and analysis creation returned 403 for the downgraded account. |
| Logout during checksum and upload | Passed | Controlled transport held the real worker-script and upload requests. Logout called Worker.terminate and the active PUT was aborted. This test concerns browser cleanup. |
| Workspace switch with a delayed history response | Passed for the checked case | A real history response from the previous workspace was held while navigating to a different workspace and then released. The destination workspace remained selected and its empty history remained visible. This particular history response also contained an empty list. Previous acceptance evidence covers nonempty delayed responses in the dashboard and delayed Studio detail after account change. |
| Actual API interruption | Passed | Stopped the disposable FastAPI process during the Studio history workflow. The browser displayed a request error. Restart and refresh recovered. |
| Actual storage interruption and duplicate safety | Passed | Paused the disposable VersityGW process during the signed transfer. The browser reported failure after a test-shortened XHR timeout. After resuming the same gateway, the Studio retried the same upload target and obtained immutable verification. The workspace contained exactly one analysis, and the same ID completed after the consumer resumed. |

The gateway and API were restored and exercised successfully before teardown of the test-owned API, dispatcher and workers. No application source changed. ESLint, browser-test syntax checks and Git whitespace validation passed. The approved production JavaScript measurement remains 68.91 kB gzip. Existing cross-browser and production deployment limitations still apply. Phase 45.6F awaits approval.
