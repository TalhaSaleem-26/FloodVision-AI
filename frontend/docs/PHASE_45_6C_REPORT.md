# Phase 45.6C account and workspace integration

Phase 45.6C adds account and workspace routes on `backend/phase-45`. The approved additive backend contract resolves the original gap by returning the authenticated caller's required `current_member_role` on workspace list, detail, creation and update responses. No migration was needed.

## Original gap and resolution

- `GET /api/v1/workspaces` returns a page of `WorkspaceView` objects. `GET /api/v1/workspaces/{workspace_id}` returns the same view. It contains ID, name, description and timestamps.
- The repository's `workspace_for_member` query already obtains the membership role. The detail service returns only the workspace. The list query returns workspace records.
- `GET /api/v1/workspaces/{workspace_id}/members` requires owner permissions. An editor and a viewer both receive 403 for that operation. The roster provides user UUID, role and creation time. It provides no global user lookup or invitation operation.
- `GET /api/v1/auth/me` provides a platform role. Platform role conveys no workspace privilege or bypass. A nonmember's workspace lookup returns 404.

The approved backend edits are in `app/api/v1/workspaces.py`, `app/repositories/workspaces.py`, `app/services/workspaces.py`, and `app/schemas/identity.py`. The response role comes from the joined membership query for reads, the assigned role for creation and the enforced role for update. Owner-only roster and mutation rules, nonmember 404s, and final-owner protection remain in place. PostgreSQL tests verify caller-specific and changing roles, revoked membership, retained response fields and rejection of client-supplied response fields.

## Confirmed endpoints and browser security

| Endpoint under /api/v1 | Verified source contract |
| --- | --- |
| POST /auth/register | 201. Email, display name and 15–128 character password. Duplicate account returns 409. |
| POST /auth/token | 200. Email and password. Returns bearer access token and expiry and sets the refresh cookie. Invalid credentials return 401. |
| POST /auth/refresh | 200. Cookie-only input and rotating refresh cookie with bearer response. Invalid, revoked or reused sessions return 401. Replay revokes the family. |
| POST /auth/logout | 204. Revokes the matching cookie family and clears the cookie. |
| GET /auth/me | 200 with bearer authentication and current account information. |
| POST /workspaces | 201. Name and optional description. Creator becomes owner. |
| GET /workspaces and GET /workspaces/{id} | Paginated authorized list and membership-checked detail. |
| PATCH /workspaces/{id} | 200. Owner-only metadata change. |
| GET and POST /workspaces/{id}/members | Owner-only roster and addition of existing users by UUID. Duplicate membership returns 409. |
| PATCH and DELETE /workspaces/{id}/members/{user_id} | Owner-only role change or removal. Final owner conflict returns 409. |

The default refresh cookie is host-only, HttpOnly, Secure, SameSite Strict and scoped to `/api/v1/auth`. Login, refresh and logout require one exact configured Origin, with mismatch returning 403. Credentialed CORS requires explicit allowed origins. Same-origin HTTPS reverse proxying preserves the simplest production cookie path. A cross-origin same-site setup requires matching credentialed CORS and auth origin. Cross-site authentication would need a separate cookie and CSRF design review under the current Strict/Lax contract. Errors use `code`, `message` and `request_id`.

## Implementation and verification

- Backend regression passed **101 tests** with one inherited Starlette TestClient deprecation warning. App statement coverage was **83.21%** (1,863/2,239) and branch coverage **72.68%** (298/410), measured in the Windows regression suite. No Linux inference worker was run.
- TypeScript, ESLint, production build and the existing public/workspace Chromium suites passed. Both legacy suites covered 14 viewport sizes each. Seven legacy axe scans returned zero violations. Firefox and WebKit were unavailable.
- Five new Vitest tests and two existing unit tests passed. Account implementation coverage was **47.88% statements** and **33.45% branches** in the initial targeted Vitest run.
- Initial public JavaScript is **68.64 kB gzip**, up **0.24 kB** from 68.40 kB. Public CSS is **5.49 kB gzip**. The lazy account JS and CSS are **29.91 kB** and **1.02 kB gzip**.
- The production account browser suite passed against real loopback FastAPI and disposable PostgreSQL/PostGIS. It verified registration, invalid and successful login, refresh on reload, workspace creation and switching, a live editor-to-viewer role change after focus revalidation, membership revocation, cross-workspace denial, two concurrent tab restorations and logout across both tabs. Chromium confirmed the HttpOnly cookie path and found only the theme preference in browser storage. Single-tab deduplication and stale-response rejection were also covered by isolated tests.
- Login and the owner members view passed all 14 viewport configurations, including three landscape sizes. Five additional axe scans passed for login, invalid credentials, onboarding, the workspace switcher and role-change confirmation. Light, dark and system preferences were exercised. Registration and account settings have representative captures, with no separate full-width matrix for those pages.

## Session and workspace design

`src/account/session.ts` keeps the bearer token in a module closure. The session model covers initializing, anonymous, authenticating, authenticated, refreshing, expired and unavailable. Passwords and tokens bypass Redux actions and caches. `store.ts` uses Redux Toolkit and RTK Query for workspace data with DevTools disabled. A shared promise coordinates refresh per tab. Web Locks serialize cookie operations across tabs that share an origin and storage partition. BroadcastChannel sends logout and account-change signals without credentials. A session generation excludes stale responses. A rejected refresh and a service outage produce distinct states.

```mermaid
sequenceDiagram
  participant Tab
  participant Lock as Browser Web Lock
  participant API as FastAPI
  Tab->>API: Authorized request
  API-->>Tab: 401
  Tab->>Lock: Serialize refresh
  Lock->>API: POST /auth/refresh with HttpOnly cookie
  API-->>Tab: Rotate cookie and return bearer
  Tab->>API: GET /auth/me and retry eligible request once
```

Workspace URLs bind cache keys to the requested UUID. Account changes reset the full RTK Query cache. Unsubscribed workspace and roster entries have zero retention. Focus, reconnect, route changes and mutations revalidate membership. Backend authorization is immediate. The UI updates on revalidation. Owners can edit metadata and manage memberships. Editors and viewers can read workspace information. Existing orchestration allows owners and editors to submit analyses, with submission UI deferred.

The account route uses `page.tsx`, `account.css` and allowlisted hash navigation in `navigation.ts`. `schema.d.ts` is generated by openapi-typescript 7.10.1 from the FastAPI factory using `scripts/export-account-schema.py`. Dependencies include Redux Toolkit 2.10.1, React Redux 9.2.0, Vitest 4.0.18, React Testing Library 16.3.0 and jsdom 27.0.1.

Full local browser captures are in [Phase 45.6C screenshots](screenshots/phase-45-6c/). Public hosting still requires HTTPS, deployment-specific Origin and cookie checks, production security review, manual assistive technology testing and representative browser/device verification. Browsers without Web Locks can still race during rotation and may require sign-in. BroadcastChannel and Web Locks cannot coordinate across different origins or browser storage partitions. Phase 45.6D requires approval.
