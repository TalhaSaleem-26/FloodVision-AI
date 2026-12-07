# FloodVision-AI frontend

The public site presents the research, synthetic layer comparison and local processing architecture. The original workspace preview remains at `/#/overview`. The site runs independently of the backend and model.

## Local development

Use Node 22.22.3 and npm. On Windows run these commands from `frontend`.

```powershell
npm.cmd ci
npm.cmd run dev
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
npm.cmd test
npm.cmd run test:public:dev
```

The browser tests use installed Chrome or Edge on Windows, or Chromium from Playwright. Set `BROWSER_EXECUTABLE` to select a local Chromium executable. The production public suite also detects installed Playwright Firefox and WebKit binaries and runs smoke checks where available. The suites use loopback ports 4173, 4174 and 4175 and stop their preview processes on exit.

## Routes

| Public route | Content |
| --- | --- |
| `/` | Earth hero, synthetic demonstration and capabilities |
| `/research` | Archived benchmark comparison and scientific context |
| `/methodology` | Ten-step workflow and local architecture |
| `/about` | Project scope, limitations and documentation |

Workspace fragments `/#/overview`, `/#/research`, `/#/settings` and `/#/about` retain the Phase 45.6A shell.

Live account routes are `/#/login`, `/#/register` and `/#/app`. They require the existing identity and workspace API. The default uses the same-origin `/api/v1/` path. For local verification set `FLOODVISION_LOCAL_API_PROXY` to the loopback FastAPI origin before starting Vite. Set backend `FLOODVISION_AUTH_ORIGIN` to the exact browser origin. Keep credentials and the signing key in backend configuration.

Regenerate the API types from the actual FastAPI factory after contract changes. In Windows PowerShell from `frontend` run:

```powershell
..\backend\.venv\Scripts\python.exe scripts/export-account-schema.py | npx.cmd --no-install openapi-typescript -o src/features/account/schema.d.ts
```

Build before `npm.cmd run test:account:browser`. Point its proxy at a disposable loopback API and use browser origin `http://127.0.0.1:4176`. The suite creates fictional accounts and workspaces.

## Static hosting contract

The build produces `dist/` with four prerendered HTML entries. Publish the contents at the root of a static host if deployment is later authorized. Serve real static assets first, resolve clean routes to their matching directory `index.html`, and use the root SPA entry as the document fallback for other application routes. Missing JS, CSS and image assets should keep a regular HTTP 404. The workspace fragment is interpreted by the browser. Unknown public application routes show a page-unavailable view, and root-fallback hosting can return HTTP 200 for that view.

Set `VITE_PUBLIC_ORIGIN` at build time only once an HTTPS origin is approved. It populates canonical and Open Graph URL metadata. Keep credentials and private configuration out of `VITE_*` variables. The public frontend makes no backend requests.

See the [Phase 45.6A report](docs/PHASE_45_6A_REPORT.md) and [Phase 45.6B report](docs/PHASE_45_6B_REPORT.md).

The protected Intelligence Dashboard is linked from workspace details at `/#/app/{workspace_id}/dashboard`. Build the frontend and use the same disposable API proxy as the account browser suite to run `node tests/dashboard-browser.mjs`. See the [Phase 45.6D report](docs/PHASE_45_6D_REPORT.md) for verification and remaining work.

See the [design system](docs/DESIGN_SYSTEM.md) and [premium design checkpoint](docs/PHASE_45_6D_PREMIUM_DESIGN_REPORT.md).

The interactive Earth loads local Blue Marble WebP assets only after activation. The premium design report lists their source, credits and transfer sizes.

Review the [Phase 45.6D screenshot gallery](docs/PHASE_45_6D_VISUAL_REVIEW.md) with the dashboard and premium design reports.

See the [Phase 45.6E Analysis Studio report](docs/PHASE_45_6E_REPORT.md) for local inference evidence and screenshots.
