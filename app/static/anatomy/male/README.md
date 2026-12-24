# Male muscle recency artwork

The runtime uses the transparent, grayscale `front.webp` and `back.webp` images. The matching 768 x 1024 PNG sources are retained in this folder. Inline SVG overlays are in `app/templates/anatomy/male/`, and approximate selectable workout regions are described in `regions.json`.

These masks are simplified UI regions, not anatomical segmentation. Keep each SVG paired with its base image at the same size and aspect ratio. Preserve the original viewBoxes, especially the back view's x origin at 360. Keep paths stroke-free and put any larger transparent hit area in a separate target.

The base image alone uses the `muscle-base-art` class and grayscale treatment. Keep the colored SVG overlay separate and unfiltered so recency colors and grayscale texture both remain visible. Region IDs map to the app's primary muscle groups; several displayed regions can share one logical group.

The illustrations are fitness tracking visuals, not diagnostic or instructional anatomy plates. The earlier source notes describe the reference artwork and its license history.

Reference: "Muscles front and back.svg" by OpenStax, Tom Kebert and umimeto.org, via Wikimedia Commons, under CC BY-SA 4.0: https://commons.wikimedia.org/wiki/File:Muscles_front_and_back.svg. Retain source credit and the license for distributed adaptations.
