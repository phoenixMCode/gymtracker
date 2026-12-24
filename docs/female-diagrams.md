# Gym Tracker female muscle map asset kit

Ready-to-integrate, grayscale-only front/back base illustrations plus separately colorable traced SVG paths. These are simplified workout visualization illustrations, not clinical anatomy.

## Source and license

Source: Jsplice / MuscleMap contributors, https://github.com/Jsplice/MuscleMap/tree/170cfacda79376dd59ac0cf2f7dfab8ff9f4443a — original generated/hand-traced reference art and paths, explicitly MIT licensed (see their ASSET_PROVENANCE.md and LICENSE, copied here). Adaptations: grayscale conversion, transparent silhouette, centered uniform scaling, semantic group remapping, omission of front knee paths, and inline SVG templates. Retain anatomy/female/LICENSE-MuscleMap.txt in the app or third-party notices.

## Repository locations

- Female bases, region metadata and the copied license live together in `app/static/anatomy/female/`.
- Female SVG overlays live in `app/templates/anatomy/female/`.
- Male bases, source PNGs, region metadata and overlay templates are grouped under the corresponding `male` directories.
- Runtime URLs use `/static/anatomy/female/front.webp` and `/static/anatomy/female/back.webp`; older static asset URLs remain available through compatibility aliases.
- Preserve the direct stage child image and SVG. Each has the same 768 x 1024 aspect ratio; SVG viewBox is 0 0 360 480; both axes are 180. No independent offset, crop or stretch. Normalized front and back silhouettes extend from pixel y17 to y1006, leaving head/toe clearance, centered at x384.
- The exact SVG paths are already normalized by identical affine transforms to their base art. Do not strip transforms, mirror already-paired paths or re-trace with generic shapes.
- The data-muscle IDs match current chart aliases where available. In charts.js add side_delts -> Side delts. Keep shins and abductors untinted/unavailable when there is no tracked group; only enable them if the backend has a real corresponding group. Front lateral thigh is quads and medial thigh adductors. The front source knee/patella paths have intentionally been omitted. Front shins are not labeled calves. Serratus anterior is not a standalone region in this source; no invented path. Rear upper_back is approximate scapular/upper-back representation. Do not claim individual deep muscles are directly visible.
- Keep grayscale filter applied to image only, not SVG; set overlay opacity around 0.50–0.65 with stroke none and keep existing keyboard/touch targets separate. Preserve recency interpolation and neutral state. Avoid CSS rules targeting both base image and masks incorrectly. Never recolor head, hands, patella or feet.
- JSON is separately supplied for reference/tests. regions entries have source-space d plus their exact transform; paths field is raw source geometry, not normalized. Inline SVG is the render source of truth. Use matching data-muscle group logic; verify all IDs.
- For iPhone 14 test both light/dark modes, front/back swipe, both full figures in view, coherent size/centering, no layout shift and each selectable group color. Confirm male/female model persists per account and weights remain independent; don't touch real workout data.
- Preview is a QA composite using illustrative colors, not actual recency scores. Not a runtime asset.

## Asset check

56 paths retained (26 front, 30 back), 12 front + 14 back region groups. Source outlines were traced with less than 0.16% of each source region area outside the silhouette in the raster check. Preview was inspected front/back and light/dark at identical display height, with clear uncolored knee and foot regions. Both bases are genuinely grayscale RGBA and transparent. Some muscle anatomy is a group approximation. Integration and app tests are Codex's responsibility.
