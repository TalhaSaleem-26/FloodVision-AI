# Phase 45.6K platform verification

## Scope

The integrated test mounts the production frontend against isolated PostgreSQL/PostGIS, Redis, object storage, API and renderer processes. Its synthetic fixture workspace contains verified uploads, an analysis, a generated report and a batch. A second workspace provides an empty comparison. Separate browser contexts use owner and member accounts, and a later account switch uses an outsider.

The protected route matrix checks 14 established viewport configurations per screen and scans representative screens with axe. It exercises role changes, revocation, delayed populated report responses, report and artifact denial, batch mutation controls, refresh, logout and account switching. Theme selection, a larger root font, Chromium viewport scaling and reduced motion are checked separately. The inherited public, account and GIS browser suites cover additional routes and states.

The integrated command uses the report fixture with `PHASE456J_REPORTS=1` and `PHASE456K_PLATFORM=1` and runs `python -m pytest -q tests/test_reports.py`. The first integrated run passed in 43.32 seconds with one inherited warning. It checked 13 protected screens with 14 viewport configurations each, seven full-screen axe scans, member role changes and revocation, delayed authenticated PDF cancellation, and account switching. It tested Chrome page scaling and larger root text as separate interactions.

The current production build, ESLint and `npm test` passed. The frontend command ran 23 demo and unit tests plus the 14-viewport public and demo browser suites. The full backend regression, with a real GIS browser and the authenticated account suites enabled, reported 114 passed, 1 skipped, and 33 warnings in 199.21 seconds. The separately verified batch browser is opt-in and was skipped in this run. The warnings were one inherited Starlette deprecation and 32 Rasterio warnings from intentionally ungeoreferenced fixtures. Firefox and WebKit binaries were unavailable. Coverage is local Chromium and does not establish assistive-technology or full WCAG conformance. [Phase 45.6K captures](screenshots/phase-45-6k/)

Phase 45.6K passed local acceptance.
