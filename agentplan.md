# Workout Tracker polish

## Request
- [ ] Match the provided shoe image: warm cream/ivory, suede beige/gray, bold athletic red, dark brown/charcoal; readable contrast and spacing.
- [ ] Compress front/back muscle artwork for faster download.
- [ ] Remove the legend below the muscle diagram.
- [ ] Let users swipe horizontally between front and back muscle views in either direction, with a restrained animation.
- [ ] Fix calendar touch drag so the workout card tracks the finger; show the target while hovering.
- [ ] Dropping a workout where it started should not submit or reload.
- [ ] For every page request taking over 500 ms, blur/darken the interface and show a centered rotating barbell plate. Clear it after success or failure.
- [ ] Eagerly preload every app page possible on initial open to make switching fast.
- [ ] Disable text selection across the app, preserving usable inputs and accessible controls.
- [ ] Add motion where it helps taps, swipes, loading, and navigation.

## Work log
- [x] Inspect current theme, assets, calendar drag/drop, muscle views, navigation and project instructions.
- [x] Implement palette and contrast improvements (warm cream, suede taupe, deep red, dark text, clearer control/calendar borders).
- [x] Compress the muscle art to JPEG (front 413,904 -> 74,339 bytes; back 394,255 -> 70,497 bytes) and remove the legend.
- [x] Add front/back swipe in either direction and an animated transition; reduced-motion preference is honored.
- [x] Add floating card that follows pointer/touch, target highlight, and same-date no-op.
- [x] Add shared loading veil after 500ms with darkening, blur and rotating barbell plate for cached page requests, deferred Overview, and calendar move submissions.
- [x] Eagerly prefetch all known tabs and app links after initial load, up to three background requests concurrently; requests remain same-origin/authenticated and POST clears the shell cache.
- [x] Disable text selection/long-press throughout app while preserving editable input/textarea/contenteditable fields.
- [x] Review changes; full suite 123 passed, 3 skipped; Node syntax and diff whitespace checks passed. HTTP smoke confirmed Overview, Calendar and both optimized muscle assets return 200. Physical-device drag/swipe feel remains pending.

## Decisions and findings
- Existing muscle PNGs are about 394 KB and 414 KB. Pillow is not installed in the repo venv; use another available image tool or install nothing, and measure source/output bytes.
- Page cache is in-memory HTML; writes and active workout pages need fresh server state.
- Keep requests authenticated, same-origin, and private/no-store.

## Progress
- [x] Checklist implemented and full suite passed; see completed items above.
