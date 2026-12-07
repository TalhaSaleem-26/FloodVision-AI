# Phase 45.6H analytics and batch processing

## Local implementation checkpoint

The lazy analytics route `#/app/{workspace}/analytics` reads the workspace summary and paginated analysis list. The summary reports totals, status counts, terminal rates and activity by UTC day. Users can compare up to three analyses on the current page. Missing scientific measurements remain unavailable, and numeric zero remains visible. The interface links to source analyses and identifies the limits of overlapping mapped water areas.

The summary and table now use the same server-side date, status, and model filters. Distributions show sample counts, extrema, and quartiles across the filtered database rows. Geographic cells count eligible footprint centers using source bounds in EPSG:4326 and EPSG:3857. They do not represent unique areas or jurisdiction counts. Quality indicators include analyses with recorded warnings and the valid and invalid pixel distributions.

TypeScript, ESLint, the frontend build, and the isolated PostGIS analytics test passed. Chromium covered the analytics filters, comparison, accessibility and delayed-workspace behavior.

## Durable batch contract

The analytics contract adds status and model-version filters to the existing workspace summary and a model-version filter to the existing analysis list. Summary distributions use PostgreSQL aggregates over the authorized date range and filters. Numeric JSON measurements come only from succeeded analyses. Queue time measures the interval from recorded queue entry to first start, including zero when these events share a timestamp. The existing processing duration measures first start through terminal completion, which can include recovery delays. This is a read-only change with no schema migration. Both endpoints continue to require current workspace membership.

A persistent grouping record is needed because a retry or browser restart must recover the same batch and its children. Existing analysis idempotency identifies one analysis submission and carries no batch membership, position, or batch history.

Use a single additive migration with a batch table and an ordered batch-child table. The batch has a workspace, creator, request fingerprint and idempotency key. Enforce uniqueness by workspace, creator and idempotency key. Child records identify a verified upload and resulting analysis through composite tenant-scoped foreign keys. Constrain ordering and prevent duplicate attachment of one analysis within a batch. Keep scientific job state authoritative on the existing analysis table.

Reads are `GET /api/v1/workspaces/{workspace_id}/batches` and `GET /api/v1/workspaces/{workspace_id}/batches/{batch_id}`, scoped by current membership. Creation is `POST /api/v1/workspaces/{workspace_id}/batches` with ordered verified uploads, analysis options, and an idempotency key. Owners and editors can submit batches. The client retains verified uploads and the idempotency key while the page is open. Batch history persists after submission.

The first batch API transaction accepts an ordered set of distinct completed upload IDs. Uploads that never verified remain in the upload flow. The transaction reserves capacity for the entire request and writes the grouping, children, analysis records, audit entries, and outbox events together. Each child inherits its upload relationship from its authoritative analysis record. A composite workspace foreign key protects both links. Revision `0006_analysis_batches` adds only grouping tables and their index. Its downgrade drops the grouping tables and retains the underlying analyses and jobs.

The child retry endpoint allows a single manual redispatch when delivery was exhausted or lost before inference started. Owners and editors can retry within the existing queue quotas. The child stores the retry timestamp, while the replacement event points to the same analysis and verified upload. Worker-managed retries continue to cover transient execution failures under the existing worker policy.

## Local evidence

- Backend regression used disposable PostgreSQL/PostGIS, Redis and private storage and reported 104 passed, 2 skipped and 1 inherited warning. Tests covered migration upgrade, downgrade, re-upgrade and drift, workspace and viewer restrictions, concurrent replay, child retry and revocation.
- Authenticated Chromium staged two test inputs, recovered an interrupted PUT and rejected a disallowed filename. The actual worker completed the two-band synthetic EPSG:4326 input and rejected the malformed GeoTIFF. The result recorded threshold 0.5 and 36,864 valid pixels. Separate delayed populated analytics and batch requests were held through a workspace switch.
- The final focused suite reported 10 passed and 1 inherited warning in 86.70 seconds. It paused the disposable object store during actual inference, asserted a persisted `storage_unavailable` attempt, then verified recovery to the expected partial terminal state. The visual rerun captured and checked desktop, tablet and mobile layouts. [Phase screenshots](screenshots/phase-45-6h/)
- The full frontend `npm test` passed, with 23 demo and unit tests and Chromium verification over the 14 established public and demo viewports. Playwright reported unavailable Firefox and WebKit binaries. The standard test command refreshed legacy demo and public images in their existing default screenshot folders. Future runs can redirect both folders with `FLOODVISION_DEMO_SCREENSHOTS` and `FLOODVISION_PUBLIC_SCREENSHOTS`.

Phase 45.6H passed local acceptance. Deployment-scale capacity, additional browser engines and hard worker termination are tracked in the later verification phases. Upload staging recovery was exercised in the same browser page. Batch history and job state persist after successful submission.
