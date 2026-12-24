# Workout Tracker polish

## Simple private accounts (2026-12-23)
- Scope: fewer than five users, manually created accounts/password changes in Supabase; separate private trackers. No public signup, invitation email service, coach access to other users, or reset UI.
- [x] Add explicit `ADDITIONAL_USER_IDS` allowlist alongside the unchanged owner UUID.
- [x] Preserve owner history in `gymtracker`; provision independent schemas, restricted runtime roles, RLS, and default programs for added accounts.
- [x] Bind request database access to verified Supabase identity and reset role/schema on pool return. Bind stored schema ownership to prevent accidental reassignment.
- [x] Scope drafts and invalidate retained browser content when accounts change. Keep PC video/coaching routes owner-only.
- [x] Document manual onboarding/removal in `docs/private-users.md`.
- [x] Final verification: 156 Python tests passed with disposable PostgreSQL 17 (no skips), 18 JavaScript tests passed; syntax and diff checks clean. Results recorded in WORK.md.
- [ ] Deploy to the currently active host; keep public signup disabled. Add real user UUIDs only after the owner creates their accounts. Never change `OWNER_USER_ID` to onboard someone.
- [ ] Verify two real accounts on the deployed app and shared-device Safari switching. Never run disposable-database tests against Supabase production.


## Mobile screenshots and reliability overhaul (2026-12-17) - implementation complete; device checks pending
- [x] Restore volumetric muscle diagrams: diagnosed missing artwork/colors and front/back switching; inspect all related assets, route markup, and interaction code.
- [x] Fix Progress training stats, which currently show "Training stats cannot be loaded. Reopen Progress to try again"; make retry/reopening actually recover and identify the root cause.
- [x] Keep the active workout timer in one place while Workout is open; verify one timer remains with the shared banner.
- [x] Fix Calendar weekday labels so names such as THU remain on one line on mobile.
- [x] Make split rest days editable and split-day ordering easy to change with drag and drop; persist the chosen order and rest pattern safely.
- [x] Add an Account action to refresh the app so it can pick up updates; clear browser Cache Storage when available while preserving workout data and preferences.
- [x] Add a small version label at the bottom of app pages, starting at 2.7; increment manually for each deployment (2.8, 2.9, 3.0, and onward).
- [x] Make Overview retain loaded content after the first successful load instead of fetching/rendering it again on every visit.
- [x] Give each Recent progress exercise its own distinct compact box.
- [x] Audit app reliability, loading speed, stale caches, mobile layout, and training-detail/volumetric-coverage issues; implement and track fixes below.
- [x] Review the user's mobile screenshots and capture affected page, viewport, and visible state as a reference.

### Diagnoses and implementation
- Overview's deferred `/overview/heavy` response failed to render because `overview_heavy.html` called `display_weight(...)` as a global while the helper was registered only as a Jinja filter. The failed response prevented muscle recency data and deferred Overview details from arriving; front/back controls were also initialized only after that data arrived. Exposed the helper as a template global, initialize view/swipe controls before data arrives, and add an Overview retry.
- `/progress/stats` failed when recent workout data existed: `overview_summary()` omitted `exercise_id` from the `recent_win` object, while `progress_visual_stats()` used it to build the featured chart. Added the field to both query paths, added server exception logging, and an in-place retry with the failing HTTP status/message.
- Re-encoded the transparent source muscle artwork as WebP at quality 88. Front: 413,904 to 118,678 bytes; back: 394,255 to 112,690 bytes. Alpha remains transparent; removed the matte JPEG derivatives. The existing no-legend design stays in place.
- Split order/rest cadence is stored per active split in migration 13. The Calendar editor supports pointer drag, keyboard reordering, adding/removing rest days, and validates that every workout remains in the cycle. Existing scheduled dates are preserved; new or deleted split days are reconciled into the saved pattern.
- Added a cache-clearing Account refresh action and a shared v2.7 footer. No service worker exists in this app; reload refreshes the versioned assets and drops in-memory page caches.
- The browser access host was unavailable in this session. Automated layout checks at 320 px, modern iPhone width, and desktop, plus live slow-network and real-device swipe/drag checks, remain pending below.

### Checks completed
- Full suite: 127 passed, 3 skipped. Added persistence coverage for edited split order/rest slots and Account version/refresh UI; updated older expectations to the currently approved Workout/Calendar/Overview layouts.
- Python compileall, JavaScript syntax checks, template rendering through the test suite, static route checks, and `git diff --check` passed.
- No production database was changed. No commit, push, or deployment was performed.
- [x] Review the user's mobile screenshots and capture affected page, viewport, and visible state as a reference.

### Screenshot observations (IMG_5378 to IMG_5381; iPhone captures)
- Calendar (IMG_5378): Thursday wraps as "TH" / "U"; the date and Today badge crowd the weekday. Friday's 7-exercise label wraps to a lone "s" and SA is ambiguous. The split preview cards are tall and uneven, with a partial third card; Move the whole plan sits far below the split controls.
- Workout (IMG_5379, rest day): substantial blank vertical space above Rest day and before Log an individual set; the date appears in multiple places; the recovery caption repeats the rest-day message. Screenshot is idle and does not confirm timer duplication.
- Progress (IMG_5380): stats error is visible while search and recent entries remain available. Exercise label is stranded below the search controls; View progress wraps into a tall button; Recent progress items clip at the right edge; the chart note has a large gap above it.
- Overview (IMG_5381): gray anatomy masks cover fine muscle detail and include angular shoulder regions; map/caption crowd the bottom navigation; Front and Back controls dominate; no legend is visible. Only Front is pictured, so Back alignment/switching still needs a live check.
- These images establish visual symptoms only; they do not identify the Progress request failure or measure loading time.

### Attached review document (reference, not independent authorization)
- `Gym-Tracker-Mobile-Review.zip` contains `Styling-and-Loading-Review.md` and four original PNG screenshots. Its proposed fix order and detailed design suggestions are recorded as reference material, not additional instructions from the user.
- In particular, confirm proposed changes such as renaming Volumetric Coverage, recency color thresholds/legend semantics, changing Recent progress to a vertical list, and altering navigation layout against the user's stated goals before treating them as requirements.

## Calendar, caching, workout controls and global weight units (2026-12-17)
- [x] Show today and the next two days in Calendar; add a compact active-split overview below, with Edit split beside it.
- [x] Diagnose and fix the apparent extra rest days after Shoulders & Arms without changing the intended workout order or rewriting planned dates.
- [x] Improve Workout landing space use and remove the clipped decorative circle.
- [x] Diagnose and fix Progress training-stat loading; retain Progress and Overview data in the in-memory page cache across tabs and invalidate analytics after writes.
- [x] Add a centered first-exercise action only for a blank empty workout; keep Logged sets as a useful disclosure summary.
- [x] Remove the nested interaction from Delete Workout so the delete action is reachable with one disclosure.
- [x] Add a saved global display unit preference (lb/kg) in Account, default to pounds, and convert displayed/input values while preserving stored values and their units.
- [x] Run syntax, template and whitespace checks, plus a read-only Progress stats route check. No automated test suite or browser viewport checks run.

## Approved horizontal landing page and speed pass (2026-12-17)
- [x] Move Visual training stats into Progress and place an exercise search directly below; keep detailed charts available when an exercise is chosen.
- [x] Rework Workout landing around a prominent Today's plan, a clearer primary action, and balanced mobile spacing.
- [x] Make the seven-day Calendar horizontal-first, feature Today with the full workout-day name and more detail, and update drag moves asynchronously with the delayed loading veil and in-place result.
- [x] Reduce Overview startup work and avoid duplicate history scans when loading deferred analytics.
- [x] Apply coherent horizontal browsing, responsive styling, and loading/performance improvements across the three landings.
- [x] Python compilation, JavaScript syntax, Jinja template compilation and `git diff --check` pass. The automated test suite was not run.

## Active workout persistence and compact navigation request (2026-12-17)
- [x] Show a sticky current-workout banner throughout the app with workout name, live elapsed time and Resume Workout; use a cream/gum midpoint tint.
- [x] Route the Workout tab back to the live workout and preserve the active workout shell in memory while switching tabs; eagerly warm the daily workout when one is scheduled.
- [x] Keep the loading veil as a fallback only when a required navigation/update exceeds 500 ms.
- [x] Start empty workouts with no exercises; add exercises only when requested.
- [x] Condense Add exercise, Replace exercise and Logged sets controls into a more compact horizontal tools area.
- [x] Change the schedule to seven days and fit it cleanly on mobile.
- [x] Remove the white matte behind volumetric muscle artwork with transparent PNG artwork.
- [x] Verify targeted route/session behavior and run automated checks; browser viewport verification is unavailable in this environment.

## Earlier implementation request
- [x] Match the provided shoe image: warm cream/ivory, suede beige/gray, bold athletic red, dark brown/charcoal; readable contrast and spacing.
- [x] Compress front/back muscle artwork for faster download.
- [x] Remove the legend below the muscle diagram.
- [x] Let users swipe horizontally between front and back muscle views in either direction, with a restrained animation.
- [x] Fix calendar touch drag so the workout card tracks the finger; show the target while hovering.
- [x] Dropping a workout where it started should not submit or reload.
- [x] For page navigation and deferred page updates taking over 500 ms, blur/darken the interface and show a centered rotating barbell plate; clear it after success or failure.
- [x] Eagerly preload app pages possible on initial open with bounded same-origin requests.
- [x] Disable text selection across the app, preserving usable inputs and accessible controls.
- [x] Add motion where it helps taps, swipes, loading, and navigation.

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

## Workout tab redesign (2026-12-17)
- [x] Inspect Workout picker/logger, shared bottom navigation, theme variables and stored session timer before changing layout.
- [x] Build mobile-first Workout header with local date when idle and elapsed HH:MM:SS chip for a stored active session.
- [x] Show a single Resume action for planned and unplanned sessions; pair it with today's plan/next-up content and reduce competing actions.
- [x] Apply gum-tan hierarchy and accessible, equal-width Workout navigation styling; preserve focus indicators and safe-area spacing.
- [x] Verify planned/unplanned active, scheduled and rest-day states with focused picker tests; full suite: 125 passed, 3 skipped; Python compile, JS syntax and diff checks passed.
- [ ] Capture 320px, modern iPhone width and desktop visual checks for long names, focus, contrast, horizontal overflow, navigation/refresh/background timer. Browser host was unavailable, so live viewport inspection could not run.
- [x] Review final diff and report changed files/checks.

### Loading overlay timing follow-up
- [x] Start the loading timer when navigation begins and keep it active through the page-shell replacement; a slow update reveals the veil before the new content is installed.
- [x] Do not show the veil for background page prefetches. Keep Overview detail loading covered through its DOM update, and include the veil on the standalone Workout picker.
- [x] JavaScript syntax and `git diff --check` pass.
- [ ] Live slow-network browser interaction remains unverified because the browser host is unavailable.

### Active tab and muscle artwork polish
- [x] Enlarge the currently selected bottom-nav item for every tab and condense the neighboring items; use the shared gum pill treatment.
- [x] Use gum backgrounds on the active workout header and elapsed timer.
- [x] Blend the compressed grayscale muscle art into the page canvas so its JPEG white matte is not visible.
- [ ] Check these visual changes in a browser; the browser host is still unavailable.
# 2026-12-18 calendar and Overview polish
- [x] Render the full seven-day calendar rail and restore horizontal touch/mouse scrolling.
- [x] Add edge auto-scroll while dragging a scheduled workout or reordering split days.
- [x] Make recency colors paint SVG path geometry directly and apply them immediately when deferred Overview data arrives.
- [x] Warm deferred Overview data during startup page preloading; keep request deduplication and retry behavior.
- [x] Increase Workout landing hero height to use mobile viewport space.
- [x] Keep Render blueprint auto-deploy configuration aligned with the live service (`main`, commit deploys).
- [x] Extend calendar and Overview response regression checks.
- [x] Run security review and test suite; auth, CSRF, database permissions and secrets are unchanged. Live Render confirms owner-only app routes remain behind server-side authentication.
- [x] Validation: 127 tests passed, 3 PostgreSQL checks skipped, JavaScript syntax checks and `git diff --check` passed. One existing Starlette/httpx deprecation warning remains.
- [x] Commit and push `96e77ee` to `main`; Render auto-deployed that commit to live, and the `/health` check returned HTTP 200.
- [x] Security follow-up: ensure early auth/origin/worker responses also carry frame, content-type, referrer and cloud HSTS headers; regression check redirects.
- [x] Push `6c4c9d9` to `main`; Render deployed it live and the unauthenticated `/calendar` redirect now returns `no-store`, HSTS, frame, content-type and referrer headers.
### 2026-12-18 loading plate branding
- [x] Restyle the shared loading spinner as a powerlifting plate using the app red token, with white PHNX marks on opposite sides.
- [x] Pushed `1fe8a39` to `main`; Render auto-deployed it live.
- [x] Stop and reset the plate when the loading veil clears so PHNX is readable after loading.
- [x] Pushed `c26c657` to `main`; Render deployed it live.
- [x] Use a single shared overlay opacity for neutral and recency-colored muscle regions.
- [x] Pushed `b35f446` to `main`; Render auto-deployed it live.
- [x] Continue horizontal calendar auto-scroll while a workout day remains held near either edge; update the drop target as the rail moves.
- [x] Verify JavaScript syntax, `git diff --check`, and 127 tests (3 PostgreSQL checks skipped).
- [x] Pushed `4d12f64` to `main`; Render auto-deployed it live.

### Initial landing and calendar split order (2026-12-18)
- [x] Make Overview the initial page on a bare app open; preserve the existing picker at `/workout` and workout session deep links.
- [x] Update Workout navigation and in-app workout entry links to use the dedicated picker route.
- [x] Render the saved calendar split in its exact order, including rest slots, in a horizontally scrollable overview.
- [x] Add regression coverage for the root landing, picker route, and persisted split order.
- [x] Validation: 127 passed, 3 PostgreSQL checks skipped; `git diff --check` passed.
- [x] Increment app footer version from 2.7 to 2.8 for this deployment.
- [x] Commit `34d0dc6` and push to `main`; Render auto-deployed it live and `/health` returned HTTP 200.

### Rest-day summary, Calendar zoom and codebase sweep (2026-12-18)
- [x] Make the rest-day Start empty workout action full-width and more prominent; show a compact summary of the latest completed workout from yesterday when available.
- [x] Add a clearer visual split-cycle overview above split editing controls, with ordered workout and recovery slots.
- [x] Add pinch-to-resize for Calendar day cards, accessible zoom buttons, saved sizing preference, and extra inset on the current day.
- [x] Add calendar drag cancellation during pinch gestures and honor reduced-motion preferences.
- [x] Harden page responses with a restrictive Content Security Policy; remove inline scripts and inline event handlers so only same-origin scripts run.
- [x] Move coach chat and Program behavior into versioned static assets; remove unused inline-script restoration from the page-shell cache.
- [x] Replace urllib Ollama requests with HTTP(S)-only `httpx` calls and validate malformed model responses before they reach workout logic.
- [x] Upgrade vulnerable pytest to 9.x and pytest-asyncio to 1.x; set function-scoped async fixtures explicitly.
- [x] Run Ruff safe fixes across app and tests; remove unused imports and obvious dead code while preserving the broader code structure.
- [x] Validation: 129 tests passed, 3 PostgreSQL tests skipped; JS syntax, Python compile, `git diff --check`, Bandit (no high-severity findings; remaining SQL warnings involve fixed/allowlisted identifiers), and pip-audit (no known vulnerabilities; editable app package skipped) passed.
- [ ] Check pinch behavior and visual spacing on a real mobile browser; device interaction was unavailable during this work.
- [x] Push `a28fb4e` to `main`; Render auto-deployed it live, `/health` returned 200, and live login headers confirmed CSP/HSTS/frame protection.
- [x] Increment the footer to 3.1 for the final plan-tracking deployment.
- [x] Push the synchronized plan/version update; Render auto-deployment and live health are verified after push.
# 2026-12-23 - Private account branch organization
- [x] Group Python code by accounts, workouts, programs, analytics, database and integrations.
- [x] Group templates, tests, and male/female anatomy assets, region metadata, overlays and female license by responsibility.
- [x] Update imports, static/template references, package data and recursive JavaScript CI test discovery; retain old anatomy static URL compatibility.
- [x] Add repository structure and code audit guides; document no unreferenced asset/dependency deletion.
- [x] JavaScript syntax checks, all 18 JavaScript tests, template/static reference audit and `git diff --check` pass.
- [x] Consolidate duplicate loading/muscle CSS and reduced-motion rules in a separate cleanup change; remove 1,065 normalized CSS bytes.
- [x] Fix stale module imports found in the update-readiness review and verify local import targets.
- [ ] Re-run Python tests, Python syntax/lint and wheel inspection; local Python execution is blocked by Windows Application Control.
- [ ] iPhone 14 visual test, real-account/Safari isolation test, production database permission/backup verification and release remain separate pending work. No merge or deployment.
# First-login split builder
- [x] Prompt first-login users with an optional split name and one workout day per line.
- [x] Preserve the current/starter split when blank; atomically save preferences and activate a custom split when supplied.
- [x] Keep existing split rows and day definitions. Add focused synthetic regression coverage.
- [ ] Run the Python preference tests and full suite in an environment where Python is permitted; verify mobile onboarding layout.
- [x] Add the user-targeted first-login preset by verified email with a female diagram default, five workout labels, two rest slots and editable fields.
- [x] Validate the preset through synthetic matching/render/save coverage; 18/18 JavaScript tests, JavaScript syntax and `git diff --check` passed.
- [ ] Configure the private deployment values and confirm the account is allowlisted; deploy only after Python tests, mobile onboarding, production backup and permission checks are resolved.
