# Phase 45.6G GIS Explorer implementation and acceptance

## Architecture

The Explorer is a lazy workspace route at `#/app/{workspace}/explorer/{analysis}`. The workspace home, dashboard, Studio and analysis history link to it. MapLibre GL JS drives a WebGL canvas with a bundled worker. A route-local protocol requests the existing Phase 45.6F PNG tiles through the authenticated session client. Each map is limited to two active tile requests and 32 awaiting requests across primary and comparison views. HTTP storage credentials are omitted from tile URLs.

The Explorer verifies the analysis belongs to the selected workspace before loading its raster manifest. Switching analysis, workspace or account unmounts the previous map, aborts its requests and releases the protocol and rendered imagery. Manifest polling checks live membership every eight seconds in steady state. Authorization failures remove the map. The static WebGL fallback requests one authorized coverage tile and revokes its object URL on exit. Tile cache entries are scoped to a map instance, and protected HTTP responses use the Phase 45.6F no-store policy. [MapLibre custom protocol](https://maplibre.org/maplibre-gl-js/docs/API/functions/addProtocol/).

## Scientific display

The Explorer provides visibility, ordering, opacity, fit-to-extent, reset and a synchronized swipe view for the four raster layers. The mask uses nearest-neighbor display sampling and the canonical threshold remains 0.5. Probability is uncalibrated model output. The current scientific area limitation to unrotated north-up EPSG:4326 inputs still applies.

Vector overlays use the signed artifact download contract following API authorization. An 8 MiB byte limit, 4,000 feature cap and 250,000 vertex cap bound loading. The client checks SHA-256 and rechecks API authorization before rendering. The geometry and canonical area properties are retained for both variants. Geographic measurement uses GeographicLib's WGS 84 inverse and polygon routines. Session-local drawings allow a point, rectangle, polygon or distance path with at most 64 vertices. The polygon guard rejects degenerate, self-crossing and antimeridian-crossing drawings. [GeographicLib geodesic algorithms](https://geographiclib.sourceforge.io/html/js/tutorial-1-geodesics.html).

## Basemap policy

Only the local neutral MapLibre style is enabled. It requires no external requests, keys, attribution or billable infrastructure. Other basemaps can be added as separately named style configurations after their provider terms and deployment credentials are reviewed. OSM Foundation street tiles require visible attribution, compliant caching and referer behavior, and provide best-effort availability. The ArcGIS styles evaluated for satellite, streets and terrain require authenticated usage, provider and source attribution, and billable access under the documented service models. Each external provider would also see the geographic extent requested by the browser. [OSMF tile policy](https://operations.osmfoundation.org/policies/tiles/), [ArcGIS style and attribution terms](https://developers.arcgis.com/documentation/mapping-and-location-services/mapping/basemaps/introduction-basemap-styles-service/).

## Numeric pixel-sampling API

`GET /api/v1/analyses/{id}/raster-layers/{layer}/sample?longitude={lon}&latitude={lat}` takes finite WGS 84 coordinates in longitude, latitude order. FastAPI checks live membership, resolves the sealed SAR source or committed prediction GeoTIFF, and rechecks membership before returning private, no-store JSON. The renderer accepts server-derived keys in the canonical namespace and never uses display PNGs for sampling.

The renderer transforms to EPSG:4326 or EPSG:3857, applies the inverse affine transform and floors the fractional row and column to the containing native pixel. Indices are zero-based. At exact boundaries, raster index space is half-open, including its origin and excluding its far edges. Reads are non-interpolated. A dataset mask or non-finite sample produces `nodata`. Results use `valid`, `nodata`, `outside_coverage` or `unavailable`. Missing values are null. Rows and columns are returned for valid and nodata cells. A recognized explicit SAR band unit is reported as dB. The API reports native stored samples without rescaling. Valid mask classes are 0 and 1 and probability is uncalibrated on [0, 1]. The canonical model threshold remains 0.5.

The API has a per-process limit of 32 sample requests per authenticated user per 10-second window. The private renderer admits one concurrent sample, applies a five-second read deadline and limits input pixels, bytes read, and decoded block size. The Inspector sends requests sequentially, retries a capacity response once and aborts on coordinate, analysis, workspace or account changes.

## Tile and outage investigation

The tile renderer distinguishes admission saturation with HTTP 429 and a retry hint. Unexpected render or storage failure still returns a sanitized 503. Internal logging records the capacity event or exception type, without object keys or coordinates. Browser limits remain two active and 32 queued tile requests with one bounded retry. Successful cached tiles retain the existing no-store authorization check at the public endpoint.

The autonomous mission exercised actual API and renderer interruption and storage pause, followed by numeric sampling recovery and map controls. The browser held populated manifest, PNG tile, vector and sample responses while switching to another authorized workspace and verified the previous map and inspector remained cleared. The focused test passed in 124.11 seconds with one inherited TestClient warning.

A four-request cold EPSG:3857 VV burst returned two successes (1,828 and 1,922 ms) and two intentional 429 responses (735 ms each). The matched repeat returned four successes (531, 609, 1,906 and 1,875 ms), including two tiles populated by that repeat. No 503 was observed in those eight requests. Matched multi-run distributions and request coalescing measurements carry forward to Phase 45.6L.

## Verification and production gates

- **Final numeric sampling:** The full EPSG:3857 run reported **112 passed**. A separate live EPSG:4326 integration test passed. Both used actual PostgreSQL, Redis, S3-compatible storage and the private renderer. The tests compared canonical VV, mask and probability against fixture values at row 272, column 272, verified nodata, outside coverage, invalid coordinates and authorization, and rechecked the prediction artifacts' SHA-256 digests. The browser also displayed the VH sample.
- **Final browser isolation:** The harness delayed a successful populated sample response from the real API while changing to another authorized workspace. The old canvas detached and its inspector stayed cleared after releasing the response. Logout, account switching, populated viewer revocation, and static fallback also passed. Delayed populated metadata, tile and vector responses still need dedicated browser coverage.
- **Final regression and budget:** ESLint, TypeScript, production build, 27 unit tests and the two existing Chromium suites passed. The authenticated Explorer passed 14 viewport configurations and its scoped axe scan. Initial public JavaScript measured **68.92 kB gzip**, and the lazy Explorer measured **314.06 kB gzip**. The numeric fixture measured a cold and warm tile at **2.547 s / 0.328 s** for EPSG:3857 and **1.296 s / 0.234 s** for EPSG:4326. These are separate local samples.

- ESLint, TypeScript, production build, 27 frontend unit tests, and existing public and workspace Chromium suites passed. Firefox and WebKit browser binaries were unavailable.
- Initial public JavaScript remained **68.91 kB gzip**. The lazy Explorer route measured **313.34 kB gzip** for JavaScript and **11.29 kB gzip** for CSS. Its separately bundled worker measured **162.43 kB gzip**. Vite emitted the large lazy chunk advisory and inherited prerender shutdown warning.
- The first authenticated tile was observed in **2,879 ms** for EPSG:4326 and **3,448–5,125 ms** across the completed EPSG:3857 scenarios. Measurements include route loading and API calls. In the final EPSG:3857 run a direct tile took **1.344 s** cold and **0.297 s** warm.
- The full backend suite passed **112 tests**, with 33 inherited TestClient and PNG georeferencing warnings. Isolated PostGIS, Redis, private storage, raster worker and renderer backed both Explorer runs.
- The authenticated browser exercised original vector download and region inspection, visibility, opacity, ordering, fit, swipe selection, coordinate-based distance, logout cleanup, and a static fallback with WebGL disabled. The scoped axe scan and the 14 Explorer overflow checks passed. Synthetic georeferenced fixtures supplied the imagery and vectors, and the prediction raster hashes were rechecked in private storage.
- API tests exercised viewer write denial, cross-workspace denial, revoked membership and concurrent cached reads. The final Chromium run also passed same-browser owner-to-viewer switching and live membership revocation with a populated map. Workspace switching with a deliberately delayed populated response and an Explorer-specific service interruption remain unverified.
- Some cold tiles returned 503 during rapid viewport and layer changes. The Explorer retries throttled or unavailable tiles once and exposes a manual retry control. Cold comparison throughput and browser memory under sustained navigation remain unmeasured.
- Independent full COG conformance, hard worker-kill recovery, managed-cloud compatibility and multi-replica load testing remain outstanding from Phase 45.6F. Sustained mobile performance, large-vector stress and cross-browser WebGL behavior require dedicated verification.

## Screenshot gallery

These captures use a synthetic EPSG:3857 fixture through the real service. The swipe shows the fixture's probability and SAR layers. The cyan outline is a separate synthetic vector fixture.

- [Desktop](screenshots/phase-45-6g/desktop.png)
- [Tablet](screenshots/phase-45-6g/tablet.png)
- [Mobile](screenshots/phase-45-6g/mobile.png)

### Numeric pixel inspector

- [Desktop](screenshots/phase-45-6g/pixel-inspector/desktop.png)
- [Tablet](screenshots/phase-45-6g/pixel-inspector/tablet.png)
- [Mobile](screenshots/phase-45-6g/pixel-inspector/mobile.png)
