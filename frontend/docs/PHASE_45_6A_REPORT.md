# Phase 45.6A frontend foundation

The local frontend provides Workspace overview, Research, Preferences and About routes. The preview scene is fictional. Analysis Studio and GIS Explorer are labelled as planned. The research page explains that surface-water segmentation includes permanent water and requires additional evidence to establish new inundation.

## Run locally

From `frontend`, run `npm.cmd ci` and `npm.cmd run dev` on Windows. Run `npm.cmd run build` followed by `npm.cmd test` for production-build verification. The browser suite starts and stops a loopback Vite preview on port 4173. It uses installed Chrome or Edge on Windows, or the Chromium executable specified by `BROWSER_EXECUTABLE`. The check used Node 22.22.3 and Chromium 158.0.8127.38.

## Layout and navigation

- Below 40rem the shell uses a single-column layout, compact header and modal navigation drawer. At 40rem it adds room for breadcrumbs and horizontal layouts. At 64rem it switches to the collapsible desktop sidebar and multi-column workspace. At 100rem it increases the content allowance. The capability card also adapts to its own container width.
- CSS tokens in `src/styles.css` cover theme and semantic colors, typography, spacing, elevation, radius, focus, motion, chart and overlay palettes. Media and container queries define breakpoint thresholds. The shell uses logical sizing, mobile safe-area padding and dynamic viewport units.
- Navigation links share one route registry across the sidebar, drawer and quick navigation dialog. Keyboard users can skip to main, open quick navigation with Ctrl or Command + K, and dismiss dialogs with Escape. The native modal manages background inertness. Preference storage contains only the browser's appearance choice.
- The shell, route outlet, surface styles and modal primitives provide extension points for public and workspace navigation, a future mega menu, workspace selector and account menu. Feature routes can compose these for widget grids, split panes, inspectors, fullscreen workspaces and bottom sheets. Tables and charts should retain readable static equivalents, and large data virtualization can be introduced inside the feature route when measured demand warrants it.
- English is the initial locale. Navigation strings are centralized and logical CSS provides a starting point for right-to-left layouts. Urdu translations, direction switching and localized number/date formatting remain future work.

## Performance and API boundaries

Overview, Research and About are separate lazy chunks. Suspense supplies a loading indicator, and a route error boundary handles chunk load failures. The map frame reserves its size and loads optimized local WebP. The generated asset is `public/scene.webp` (321,224 bytes), produced with built-in ImageGen and converted to WebP. Its generation brief was a top-down, realistic satellite-style view of a fictional meandering river and agricultural floodplain in dark teal and forest green, with no text, UI or geographic location.

| Production output | Raw | Gzip |
| --- | ---: | ---: |
| HTML | 0.57 kB | 0.34 kB |
| JS entry | 200.80 kB | 63.26 kB |
| CSS | 10.78 kB | 3.21 kB |
| Overview | 2.54 kB | 0.86 kB |
| Research | 1.28 kB | 0.53 kB |
| About | 0.46 kB | 0.30 kB |

Keep MapLibre, deck.gl, 3D Earth and chart libraries inside future lazy feature routes, with a static image or accessible tabular fallback where appropriate. Saved views, customization, notifications and SSE belong in their feature and transport layers. LCP at most 2.5 s, INP at most 200 ms and CLS at most 0.1 are production targets requiring field measurement.

`src/api.ts` provides an isolated transport seam. Future integration should generate endpoint types from the FastAPI OpenAPI snapshot, keep access tokens in memory, and send HttpOnly refresh cookies via credentialed requests. The API base URL is public configuration. Backend authorization remains responsible for workspace isolation. Phase 45.6A has no live frontend sessions or API requests.

## Browser verification

| Viewport group | Actual Chromium viewport sizes | Result |
| --- | --- | --- |
| Mobile portrait | 320×844, 375×844, 390×844, 430×844 | Pass |
| Tablet portrait | 640×1024, 768×1024 | Pass |
| Desktop and ultrawide | 1024×900, 1280×900, 1440×900, 1920×900, 2560×900 | Pass |
| Additional landscape | 667×375, 844×390, 1024×600 | Pass |

The suite verified all four routes at each size, including heading visibility, horizontal overflow, preview image decode and primary control height. It also checked skip navigation, dialog focus and Escape, focus restoration and route focus, desktop collapse, theme persistence, system dark mode, reduced motion, an unknown route and a blocked lazy chunk. Three axe scans returned zero violations for the selected WCAG A/AA rules on light and dark mobile Overview and the mobile drawer.

Screenshots are available for [mobile](screenshots/mobile.png), [tablet](screenshots/tablet.png) and [desktop](screenshots/desktop.png).

WCAG 2.2 AA is the design target. Automated scans cover representative states. Manual assistive technology, real-device safe-area behavior, cross-engine comparison and field performance are still unverified. Responsive tables, resizing, WebGL fallback, internationalization, and connected workflows are deferred to their feature phases.
