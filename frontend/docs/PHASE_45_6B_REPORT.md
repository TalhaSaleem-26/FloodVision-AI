# Phase 45.6B public frontend

## Executive summary

FloodVision-AI now has separate public Home, Research, Methodology and About pages. The original workspace routes remain available as development previews. The public site explains what the existing local backend can do, provides an interactive synthetic radar comparison, and presents archived performance alongside geographic uncertainty.

## Component and design architecture

`src/main.tsx` selects the public site at clean paths and the existing workspace at root hash routes beginning with `#/`. `src/public/site.tsx` provides the public route layout, navigation, figures, research table, workflow and footer. The public palette extends the workspace's shared theme and motion tokens with navy surfaces and cyan accents. Emerald and amber status labels include text. System fonts avoid web-font requests.

The public navigation uses the shared native dialog for the desktop product menu and mobile/tablet drawer, with Escape and focus restoration. The desktop shell starts at 64rem, while the public layout introduces two-column content at 40rem. Smaller layouts stack controls and content. The research table has its own labelled horizontal scroll region and chart values are available as text. Layout width incorporates safe-area insets. The workflow and system nodes use native disclosure elements.

Vite prerenders each public page and React hydrates when JavaScript loads. The workflow disclosures work with JavaScript disabled. The build creates descriptive title, description and Open Graph metadata per page. `VITE_PUBLIC_ORIGIN` optionally adds canonical and Open Graph URLs. See the [static hosting contract](../README.md#static-hosting-contract).

## Earth and demonstration

The Earth hero starts with a responsive WebP of a generated orbital view. The optional Earth chunk uses native WebGL and a procedural sphere with approximate continents, lighting and a geographic grid. It needs no additional runtime package, map tiles or tracking feed. A labelled slider rotates the model using keyboard or touch. Rendering is event-driven, offscreen or hidden redraws are suppressed, the backing buffer is capped at 720 pixels per side with DPR at most 1.5, and resources are disposed on exit. Lost or unavailable WebGL returns to the hero image. A failed chunk leaves the static image visible alongside a reload state.

The optional demonstration chunk draws deterministic radar-like intensity and a synthetic likelihood field into local canvases. Controls alter layer visibility, opacity and the comparison split. A text legend describes the selected layer. No acquisition, training or production prediction contributed to this fixture, and the demonstration does not contact the API.

## Research evidence and permissions

| Item | Source and interpretation |
| --- | --- |
| Parameter counts and validation IoU | [Architecture comparison CSV](../../research/experiment-results/architecture_comparison.csv). EXP007 has 1,034,057 parameters and 83.46% validation IoU. |
| Independent test IoU | [Independent test comparison CSV](../../research/experiment-results/independent_test_comparison.csv), field `test_iou`. EXP007 reports 51.76%. The ResNet18 archive value remains 0.4552895558, with the pooled historical recomputation 0.4552893807. Both round to 45.53%. [Phase 44 resolution record](../../docs/PHASE_44_FINAL_REPORT.md) |
| Latency | [Inference benchmark CSV](../../research/experiment-results/inference_benchmark.csv). EXP007 averaged 71.99 ms on CPU and 9.35 ms on GPU for model-only forward passes at batch size one. Service latency includes other work. |
| Threshold and limits | [Model card](../../docs/model-card.md) and [evaluation report](../../research/EVALUATION.md). The fixed threshold is 0.5. Observed geographic performance varied. Surface-water predictions include permanent water and require additional evidence for newly flooded extent. |
| System implementation | [Phase 45.5 report](../../backend/docs/PHASE_45_5_REPORT.md). The architecture describes the verified local backend and a future cloud deployment boundary. |

| Visual asset | Provenance and permission |
| --- | --- |
| `public/earth-hero.webp`, `public/earth-hero-small.webp` | Original generated illustration, created with built-in ImageGen from a prompt for a realistic Earth centered on Africa and the Indian Ocean, a cyan atmospheric rim, deep midnight navy background, and no labels or logos. Converted to 720px and 400px WebP. No external texture or satellite image was supplied. |
| `public/floodvision.svg` | Original repository-local favicon markup. |
| Earth shader, radar demonstration, CSS benchmark chart | Code-generated in the frontend. The chart uses the rounded numeric values above. |
| `public/scene.webp` | Original Phase 45.6A workspace illustration, retained in place. |

No copied notebook panels, manuscript files, trained weights or Sen1Floods11 imagery are included in this site's assets. The project root license is still empty. Granting a project-wide release license and clearing exact dataset-derived and manuscript redistributions remain separate decisions. [Phase 44 asset disposition](../../docs/PHASE_44_FINAL_REPORT.md)

## Baseline and production bundle

Before implementation, the Phase 45.6A production build passed TypeScript and Vite. The existing Chromium suite passed four workspace routes at 14 viewport sizes, with three passing axe scans. The baseline had no ESLint or standalone unit-test script. Phase 45.6B added ESLint for JavaScript and TypeScript plus two Node tests for the synthetic field.

| Output | Raw kB | Gzip kB |
| --- | ---: | ---: |
| Phase 45.6A JS entry | 200.80 | 63.26 |
| Phase 45.6B JS entry | 219.03 | 68.40 |
| Phase 45.6B CSS | 21.36 | 5.49 |
| Interactive Earth chunk | 4.24 | 2.06 |
| Synthetic demonstration chunk | 3.11 | 1.37 |
| Workspace chunks, About / Research / Overview | 0.46 / 1.28 / 2.54 | 0.30 / 0.53 / 0.86 |

The initial JS grew by 5.14 kB gzip and remains below the 100 kB target. Each public page shares the entry. The Earth module loads only on request and the demo module loads near the viewport. The WebP variants are 34,930 and 101,940 bytes. The favicon is 322 bytes. The workspace illustration remains 321,224 bytes and is used by the workspace overview.

## Verification

| Viewport group | Chromium production sizes |
| --- | --- |
| Mobile portrait | 320×844, 375×844, 390×844, 430×844 |
| Tablet portrait | 640×1024, 768×1024 |
| Desktop and ultrawide | 1024×900, 1280×900, 1440×900, 1920×900, 2560×900 |
| Additional landscape | 667×375, 844×390, 1024×600 |

Checks ran on Windows with Node 22.22.3 and Chromium 158.0.8127.38. The development suite exercised all four public routes at 390×844 and 1440×900, alongside product and mobile navigation, theme persistence, keyboard-adjustable demo controls, shader startup, archived figures, and visible limitations.

- ESLint, TypeScript, Vite production build and all four prerender outputs passed. The two Node unit tests passed.
- Production Chromium passed all four public and four workspace routes at each of the 14 viewport sizes, with no horizontal page overflow.
- The production suite verified keyboard menu focus and dismissal, 44px mobile controls, theme reload, reduced motion, slider and layer behavior, shader rotation, forced WebGL absence, a failed Earth chunk, archived metric labels and visible scientific limitations. The clean methodology URL rendered the interactive native disclosure workflow with JavaScript disabled.
- Seven axe scans returned zero violations in the selected rule sets. Four covered the public product dialog, dark landing and demo, research page and mobile drawer. Three covered the existing workspace. This covers sampled states.
- Firefox and WebKit binaries were absent. Lighthouse was unavailable. One unthrottled loopback mobile navigation sample recorded a 23 ms load event, an observed layout-shift sum of 0 and a 34,930-byte hero resource. The sample does not measure production Core Web Vitals.

## Local screenshots

- [Desktop hero](screenshots/phase-45-6b/desktop-hero.png) and [full desktop landing](screenshots/phase-45-6b/desktop-full.png)
- [Tablet](screenshots/phase-45-6b/tablet.png) and [mobile](screenshots/phase-45-6b/mobile.png)
- [Light theme](screenshots/phase-45-6b/light.png) and [dark theme](screenshots/phase-45-6b/dark.png)
- [Interactive demonstration](screenshots/phase-45-6b/demonstration.png) and [WebGL fallback](screenshots/phase-45-6b/webgl-fallback.png)

## Remaining limits and Phase 45.6C

The site is a local frontend. Workspace identity, live uploads, job progress and GIS tools remain separate phases. Geographic transfer still needs independent evaluation, and the prototype provides no operational warning or confirmed hazard product. Public deployment requires separate approval and an HTTPS origin. Static hosting should prioritize prerendered HTML before the SPA fallback. Manual assistive technology verification, real-device checks and production field measurements remain open. Production targets remain LCP ≤ 2.5 s, INP ≤ 200 ms and CLS ≤ 0.1.

The frontend is ready for local Phase 45.6B review. Phase 45.6C requires approval. Work was confined to the frontend on `backend/phase-45`. The Git index is empty.
