# Phase 45.6L performance and engineering hardening

## Baseline protocol

Local measurements use disposable PostgreSQL/PostGIS, Redis and S3-compatible storage on loopback. The raster test records separate 200 and 429 outcomes, uses three four-request bursts on identical cold tile keys, and checks byte equality for successful responses. Its distinct-coordinate burst exercises the existing capacity limit. The analytics test measures seven HTTP requests per mode after two warm-ups over 1,500 synthetic analyses and records SQL execution time for a scoped count.

Phase 45.6J observed a public entry size of 68.91 kB gzip and a single local synthetic report generation of 0.844 seconds. Both are fixture observations. Phase 45.6L baseline runs are in progress. No production throughput or latency is inferred.

The pre-change tile benchmark returned six HTTP 200 responses and six intentional HTTP 429 responses across 12 identical cold-key requests. Accepted requests took 1,203–2,907 ms. The 544 × 544 two-band input was 2,371,325 bytes and its derived VV COG was 1,334,998 bytes. The single cold and warm tile samples were 1.266 s and 0.234 s. Host CPU was AMD Ryzen 5 PRO 5650U with 12 logical processors, Windows NT 10.0.26300, Python 3.12.10 and Node 22.22.3.

The renderer change is process-local. Matching requests for the same canonical display key and tile coordinates share an in-flight result. Distinct keys retain independent bounded renderer slots and 429 capacity responses. The existing private API still checks access before and after the renderer call. The change requires no API or database migration.

The pre-change analytics benchmark measured a 109.86 ms median for the second seven-request sample and 117.77 ms for the first. The mode parameter had no pre-change effect. The scoped PostgreSQL count took 0.649 ms across 1,500 rows. The dashboard now explicitly requests `include_measurements=false`, preserving activity counts and duration while skipping detailed percentiles and geographic summaries. The analytics route keeps the default detailed response.

## Matched local results

| Observation | Before | After |
| --- | ---: | ---: |
| Identical cold-key HTTP 200 responses | 6 of 12 | 12 of 12 |
| Identical cold-key accepted request range | 1,203–2,907 ms | 1,421–1,812 ms |
| Distinct cold-key HTTP 429 responses | 2 of 4 | 2 of 4 |
| Dashboard summary median | 109.86 ms | 29.00 ms |
| Detailed analytics median | 117.77 ms | 160.68 ms |
| Scoped count execution | 0.649 ms | 2.446 ms |
| Raster dispatch and derivation | 5.375 s | 5.422 s |
| Single cold tile | 1.266 s | 1.718 s |
| Single warm tile | 0.234 s | 0.281 s |
| Renderer peak working set | 242,151,424 bytes | 204,398,592 bytes |

The detailed analytics mode keeps its existing calculation. Its timing and the other single measurements varied between runs. This comparison supports reducing duplicate renderer work and skipping unused dashboard aggregates. It does not establish a general latency or memory improvement. The matched post-change suite passed 3 tests with one inherited warning in 37.89 seconds.

## Recovery and integrity

- The actual inference worker was killed during an active attempt. The dispatcher marked the expired lease abandoned and a replacement worker completed the follow-up attempt. The browser observed the expected mixed terminal batch and the successful job retained the canonical 0.5 threshold.
- The private object store pause produced four HTTP 503 responses for a coalesced cold key. Once storage resumed, the tile request and pending VH derivation recovered. The source upload and canonical mask and probability fixture hashes matched their pre-render identities.
- Strict rio-cogeo validation passed for all four derived fixture layers in the corrected 34.93-second run. The initial harness invocation used a keyword unsupported by rio-cogeo 7.0.4. [rio-cogeo 7.0.4](https://pypi.org/project/rio-cogeo/7.0.4/)
- Each protected bundle file matched the SHA-256 and size in the bundle manifest. Research extract verification, backend `pip check`, and Git whitespace checks passed. `npm ls --depth=0` exited successfully and listed inherited extraneous test directories.
- The final frontend build, TypeScript, ESLint, 23 demo and unit cases, and the 14-viewport public and demo Chromium suites passed. Public entry size remains 68.91 kB gzip. Firefox and WebKit binaries were unavailable.

The final backend regression reported **116 passed and 33 warnings in 193.42 seconds**. It included migration drift, authenticated browser integration, hard worker termination, strict COG validation, and a second live renderer on a separate loopback port. Both renderer processes returned byte-identical results from the same private storage. The cache and coalescing remain process-local. The separate two-inference-worker test passed in 75.94 seconds with one warning. Two distinct workers claimed the first attempts for the two children, and the successful child's published objects matched all recorded SHA-256 digests and sizes.

One verification pass measured 3,500 ms to API availability, 46–47 ms for single analysis submission, 47 ms for batch submission, and 1.500 s for synthetic report generation. Chromium measured 473 ms for the dashboard data to appear, 441 ms to the GIS heading, 550 ms to analytics distributions, and 362 ms to the research heading. The one JavaScript heap sample was 23,601,392 bytes used. The GIS heading timing measures route arrival. Earlier Phase 45.6K captures verify actual map rendering. The repeated detailed and lightweight analytics medians were 114.32 ms and 25.26 ms. The two-worker fixture and local renderer processes do not exercise a managed cloud or a production load balancer.

Phase 45.6L passed local acceptance. Disposable test processes and services stopped at the end of verification.
