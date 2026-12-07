# Phase 45.6F implementation and acceptance

## Architecture and lifecycle

The approved Alembic revision `0005_raster_layers` provides tenant-consistent layer rows with a composite foreign key to the analysis, deterministic source and rendering identities, state constraints and a recovery index. FastAPI resolves immutable inputs from sealed uploads and committed scientific artifacts. The transactional outbox dispatches `raster.derive` to a dedicated Celery queue. The API process has no Rasterio or GDAL dependency.

An owner or editor requests a layer. Repeated requests for the same identity share a row. The worker claims the current outbox event under a row lock, verifies source length and SHA-256, builds a single-band COG in bounded scratch space, uploads conditionally and verifies the stored bytes. A fenced transaction publishes the ready descriptor. A worker with an expired or replaced claim cannot publish readiness. Pending rows are recoverable, automatic dispatch/generation is bounded and terminal results can be retried subject to admission and cooldown. The dispatcher reconciles old attempt objects using recorded outbox events and preserves the active or committed object. Derived failures leave the scientific analysis intact.

The isolated raster worker and private renderer share a Rasterio image. The renderer opens one declared storage object through a read-only GDAL opener, verifies HTTP range responses, and uses explicit byte, response, concurrency and I/O limits. A 32-entry, 60-second in-process cache uses immutable tenant-scoped object identity and XYZ. FastAPI authorizes before hitting the renderer or its cache and rechecks membership after rendering. PNG responses use `Cache-Control: private, no-store`.

## API and Studio

| Contract | Behavior |
| --- | --- |
| `GET /api/v1/analyses/{id}/raster-layers` | Lists `vv`, `vh`, `water_mask`, and `water_probability`. Includes availability, readiness, bounds, zoom range and legend. |
| `POST /api/v1/analyses/{id}/raster-layers/{layer}` | Owner/editor generation and retry. Returns 202 with the layer record. |
| `GET /api/v1/analyses/{id}/raster-layers/{layer}/tiles/{z}/{x}/{y}.png` | Authorized 256-pixel PNG. Valid zooms are 0–22, and each coordinate must fall within the zoom grid. Valid tiles outside the raster footprint are transparent. |

The Studio uses the generated API schema and lazy-loads its preview. It fetches a bounded grid of tiles through the authenticated client, displays availability and scientific legends, and cancels requests and releases object URLs when the view changes. Live manifest polling clears displayed imagery if access is lost. The preview provides a fitted extent, layer selection, generation, recovery and coordinates. Pan, zoom, AOI editing and layer composition are deferred to Phase 45.6G.

## Scientific rendering

- **VV and VH.** The sealed upload must match the model's verified band description convention. The preview linearly stretches raw samples from −30 to +5 for VV and −35 to 0 for VH. These ranges are intended for dB inputs. The pipeline does not infer input units, convert linear power or apply the model's preprocessing.
- **Surface-water mask.** Nearest-neighbor overview and tile resampling preserves classes. Cyan denotes predicted surface water and slate denotes other valid pixels. Invalid pixels are transparent. The canonical scientific threshold remains 0.5.
- **Water probability.** Average overviews and bilinear tile warping use nodata-aware GDAL operations. Valid inputs are checked against [0, 1] and use a fixed blue-to-teal legend. The display identifies these values as uncalibrated model output.
- **Geography.** Derivation preserves the source affine and EPSG:4326 or EPSG:3857 CRS. Tiles use an EPSG:3857 XYZ grid. Manifests express bounds in geographic west/south/east/north order. Source bounds outside the supported lon/lat envelope are rejected. The protected AreaAnalyzer remains limited to north-up, unrotated EPSG:4326 inputs.

Rasterio with the GDAL COG driver provides the reprojection, tiled compression, overviews and validation metadata used here. rio-tiler and TiTiler offer higher-level readers and endpoints. The fixed-layer service uses a narrower interface and the existing FastAPI authorization. [Rasterio WarpedVRT](https://rasterio.readthedocs.io/en/stable/api/rasterio.vrt.html), [GDAL COG driver](https://gdal.org/en/stable/drivers/raster/cog.html), [TiTiler COG API](https://developmentseed.org/titiler/endpoints/cog/).

## Verification ledger

| Requirement | Verification |
| --- | --- |
| Migration | Fresh disposable PostgreSQL/PostGIS. Upgrade, downgrade to inference schema, re-upgrade and Alembic drift check. Existing inference tables and sentinel outbox record persisted across the Phase 45.6F downgrade. |
| Scientific pixels and COG | Eight fixtures crossed the four layers and two CRSs. Tests checked COG layout metadata and internal overviews, source bytes, color samples, alpha and tiles outside coverage. Tests use synthetic georeferenced fixtures. |
| Storage and queue | Actual Redis dispatch, Celery worker, Versity S3-compatible storage and private HTTP renderer. Verified HTTP 206 and an exact 32-byte range. Verified sealed input identity, immutable generation and PNG delivery. |
| Tenant and cache boundary | Real PostgreSQL membership and authenticated API requests. Verified viewer reads and write denial, outsider and anonymous denial, live revocation, unauthenticated direct renderer denial, invalid XYZ rejection, six competing generation requests sharing one row, and four concurrent authorized warm tile reads. |
| Storage recovery | The disposable storage container was paused. A cold tile returned 503 and a derivation remained recoverable. After unpause, the tile succeeded and the subsequent generation event reached ready without changing the analysis's status. The test moved the retry clock forward in PostgreSQL. |
| Scientific artifact preservation | Derived and served both prediction layers from immutable synthetic artifact objects. Retrieved the original mask and probability bytes from private storage afterward and matched their SHA-256 digests. The synthetic analysis was seeded explicitly for raster testing. |
| Backend regression | 112 tests passed against disposable services. The 33 warnings consisted of the inherited TestClient deprecation and expected PNG georeferencing warnings. |
| Frontend regression | ESLint, TypeScript and production build passed. 23 unit tests and the two Chromium browser suites passed across 14 configurations. The established Vite prerender shutdown warning remained. Firefox and WebKit binaries were unavailable. |
| Authenticated Studio preview | Chromium signed in against the disposable API and loaded actual PNG tile responses. Desktop dark and mobile light passed overflow checks and two scoped axe scans. |
| Bundle | Initial public JavaScript 68.91 kB gzip against 100 kB. Lazy raster preview 1.94 kB JavaScript and 0.63 kB CSS gzip. |

## Preview evidence and performance

- [Desktop · dark · VV](screenshots/phase-45-6f/desktop.png)
- [Mobile · light · categorical mask](screenshots/phase-45-6f/mobile.png)

Both screenshots show rendered tiles from georeferenced synthetic fixtures. The mask fixture is a test input to the delivery pipeline and was generated independently of ML inference.

The 544 × 544 VV run took **4.796 s** from outbox dispatch through worker startup and readiness polling. A cold tile took **1.141 s** end to end and the same cached tile took **0.343 s**. Four concurrent warm reads reported **399–416 ms** at the API. The 2,371,325-byte dual-band source produced a 1,334,998-byte single-band VV COG, approximately 56% of the source. This is one local sample with an already-authorized viewer.

A separate focused live run measured **5.515 s** dispatch-to-ready, **1.297 s** cold, and **0.250 s** warm. The actual Windows Python child processes peaked at **111.0 MiB** for the renderer and **168.7 MiB** for the worker during the first-layer sample. The measurement includes runtime startup and excludes Docker services. Linux container capacity at production concurrency remains unmeasured.

## Cloud and next phase

Use private networking between API and renderer with a service credential and separate worker and renderer IAM scopes. Scope renderer reads to the derived raster namespace and use bounded container memory, CPU and scratch. The Compose renderer exposes only its internal service port. Managed storage, transport security, service identity, egress, and cross-replica scaling need target-environment validation. Local benchmarks are fixture measurements. Deployment and Phase 45.6G remain gated.

The COG checks covered GDAL layout recognition, overview metadata, georeferencing, readable source windows and HTTP byte ranges. An independent full COG conformance tool, load testing across replicas, and worker-kill fault injection remain unverified.
