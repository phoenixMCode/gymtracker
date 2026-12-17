# Gym Tracker · Muscle Recency artwork

Use the two transparent PNGs as the base art at the top of the existing Overview. Each PNG is 768 × 1024. The two SVG layers and muscle-regions.json provide approximate, individually selectable workout-group regions. They are draft UI masks, not anatomical segmentation. Review the borders at phone size against the included anatomy reference before shipping. Alias the IDs to the app's existing primary-muscle tags, and use the same logical group across front and back when appropriate. One exercise can map to more than one visible region without counting as more than one workout.

Place each SVG on top of its matching image at the same size and aspect ratio. Preserve its viewBox, including the back overlay's x origin of 360. Inline the SVG so that styles and events can target data-muscle values. Use a partially transparent fill so the muscle texture stays visible. Drive colour by last completed working set: green at day 0, yellow at day 3, red at day 7 and beyond, grey if never logged. Interpolate between colours. Do not use separate PNGs for each colour or workout state. Keep the preview and original anatomy source out of the runtime bundle unless needed.

Artwork: new generated front/back illustrations based on the reference below. They're intended for fitness tracking, not as diagnostic or instructional anatomy plates.

Reference: “Muscles front and back.svg” by OpenStax, Tomáš Kebert and umimeto.org, via Wikimedia Commons: https://commons.wikimedia.org/wiki/File:Muscles_front_and_back.svg. The included reference SVG is unchanged and licensed CC BY-SA 4.0: https://creativecommons.org/licenses/by-sa/4.0/. The rendered illustrations, cropping and draft overlay paths are changes made for this kit; the artwork and its layers are provided under the same CC BY-SA 4.0 terms. Retain the source, credit, and licence for any distributed adaptations of the reference artwork.

## Monochrome base art

Include muscle-monochrome.css and apply the muscle-base-art class to the PNG image element only. Keep the coloured SVG overlay in a separate, unfiltered layer. The PNG geometry and alpha stay unchanged, so all existing overlay coordinates still line up as before. Open muscles-monochrome-preview.svg in a browser for a standalone grayscale preview.

## Traced overlays v2

The v2 front and back paths are traced against these unchanged base images. Keep the SVG paths and the `regions` entries in muscle-regions.json together; preserve both viewBoxes, especially the back origin at x=360. Center the body using `mirrorAxisX` by translating the base and overlay in the same stage. Keep the visible paths stroke-free; any expanded hit area must be a separate, transparent target.
