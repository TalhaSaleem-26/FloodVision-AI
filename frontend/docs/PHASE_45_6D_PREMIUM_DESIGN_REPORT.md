# Phase 45.6D premium design checkpoint

## Blue Marble integration

The Wikimedia alternative supplied the 1280×640 JPEG rendition of Land shallow topo 2048. The file page credits Reto Stöckli/NASA GSFC and Robert Simmon and identifies the image as public domain in the United States. The original JPEG and both local WebP derivatives were decoded and verified for format and dimensions. The globe uses a 30,198-byte 640×320 WebP on small screens or reduced-data settings and a 112,202-byte 1280×640 WebP otherwise. No external request is needed at runtime. [Wikimedia asset and license](https://commons.wikimedia.org/wiki/File:Land_shallow_topo_2048.jpg) · [NASA media guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/)

The existing lazy WebGL renderer now samples the equirectangular texture on a sphere with directional sunlight, limb scattering and a synthetic cloud effect. It renders on demand, uses capped resolution and retains the static image on failure. The public landing page also exposes verified validation IoU, independent test IoU and model-only CPU forward time.

The initial visual review covered the existing desktop landing, login and dashboard captures. The landing headline dominated the composition, the authentication illustration and form appeared disconnected, and the dashboard's repeated card hierarchy and controls needed stronger grouping.

The first visual pass shortened the landing headline, joined the login and registration split panels, aligned the dashboard KPI row, and added pointer rotation to the lazy procedural globe. Keyboard rotation, static fallback and WebGL context-loss handling remain available. The interactive canvas now uses a transparent backing. The existing generated static WebP remains in place.

NASA's Blue Marble is a candidate for a realistic texture. Direct download requests to NASA and alternate upstream hosts timed out, so the globe still uses the procedural continents. No third-party texture was added. [NASA imagery and credits](https://science.nasa.gov/earth/earth-observatory/the-blue-marble-true-color-global-imagery-at-1km-resolution/) · [NASA media guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/)

The missing-session API response is handled as anonymous on HTTP 401. An explicit origin denial now has a configuration-specific message, and service failure has an alert with retry. The original screenshot's exact network cause remains unconfirmed.

TypeScript, lint, production build, 14 frontend unit tests and the existing public and workspace browser suites passed after the first visual changes. The latest public suite also passed keyboard rotation, zoom, reset, and fallback checks. Initial public JS is 68.68 kB gzip, public CSS 5.66 kB, and the Earth chunk 2.24 kB. [Current landing capture](screenshots/phase-45-6b/desktop-hero.png) · [Interactive Earth capture](screenshots/phase-45-6b/interactive-earth.png).

The real-backend dashboard and account browser suites passed against the latest build, including responsive seeded extents, polling cleanup, widget persistence, role changes, membership revocation, session restoration, and logout. [Dashboard report](PHASE_45_6D_REPORT.md) · [Account captures](screenshots/phase-45-6c/)

Continue with the remaining workspace/account cache-isolation scenarios and a fresh combined backend run, then finish the full-route browser visual audit and design pass. Realistic globe textures, unified application navigation, complete before-and-after evidence and full-route authenticated checks remain open. Phase 45.6E is pending.

## Final-completion continuation checkpoint

- Verified a fresh full backend run with 102 passing tests, one inherited warning, 83.63% statement coverage and 73.13% branch coverage.
- Added the collapsible authenticated desktop sidebar and mobile navigation dialog. The existing account and seeded dashboard suites passed against the new shell. The dashboard suite additionally verified that a simulated hidden-document transition pauses polling across two scheduled intervals.
- Hardened dashboard preference reads and writes against denied access to localStorage and added a targeted regression test.
- The textured build passed lint, TypeScript, production build, all 15 unit tests, and both existing Chromium suites. Public JavaScript/CSS are 68.78/5.78 kB gzip, deferred Earth JavaScript is 2.31 kB gzip, account JavaScript/CSS are 30.76/1.35 kB gzip, and dashboard JavaScript/CSS are 4.92/0.76 kB gzip.
- The Wikimedia download resolved the texture blocker. Visual inspection caught a cyan rectangle caused by the alpha compositing mode, and a subsequent capture confirmed the atmospheric edge blends with the hero. The full-route redesign and visual evidence matrix remain open, along with delayed workspace responses and account-switch cache tests.
- The isolated dashboard and account suites passed after replacing dashboard polling with a route-owned timer. The browser asserted no summary fetches over 62 simulated seconds after logout and revocation. This build measures 68.77 kB gzip initial public JS and 4.95 kB gzip dashboard JS.
- A subsequent isolated browser run held a real populated workspace response until the user switched to an empty workspace. The empty dashboard remained isolated and the populated counts were available after switching back. Same-browser account switching and a deliberately delayed response across logout remain separate test cases.
- The landing now includes a methodology preview linking to the real workflow. The final public build and both existing frontend browser suites passed with 15 unit tests. Latest public JS/CSS are 68.91/5.83 kB gzip, and deferred Earth JS remains 2.31 kB gzip. The authenticated suites passed on the preceding build, before this public-only addition.

## Acceptance review package

The latest build passed TypeScript, ESLint, production build, 15 unit tests, and the public, workspace, account and dashboard Chromium suites. The suites collectively reported 17 passing axe scans. The Earth interaction and fallback checks passed. Public JS/CSS measured 68.91/5.96 kB gzip, deferred Earth JS 2.31 kB, account JS/CSS 30.76/1.41 kB, and dashboard JS/CSS 4.95/0.84 kB. The textures remain 30,198 and 112,202 bytes. One loopback mobile sample showed a 26 ms load event and zero observed layout-shift sum. This was not a field measurement.

The review covered the landing, Earth, research comparison, methodology, About, demo, sign-in and registration, workspace onboarding and switcher, members, account settings and the dashboard. The acceptance pass added workflow sequencing, clearer benchmark rows and documentation links, a grouped account details layout, and sticky dashboard table headers. The linked captures include sampled light and dark views and representative mobile, tablet, desktop and ultrawide layouts. [Screenshot index](PHASE_45_6D_VISUAL_REVIEW.md)

Visual acceptance remains subject to review. Screenshot coverage is representative rather than every route in every theme and viewport. Firefox and WebKit were unavailable. Manual assistive-technology testing, production performance, and independent mobile touch verification remain open.
