# Workout Server Implementation Worklog

> Read this file before starting work. Update it before and after each coding session. This project may be edited concurrently by GitHub Copilot and Codex.

## Status
- **Current milestone:** Active workout flow and navigation/Overview integration finalized and validated for local Git commit
- **Last updated:** 2026-12-17
- **Active owner:** Unassigned; final review complete, files released
- **Blocking issues:** Three PostgreSQL integration tests require a disposable TEST_POSTGRES_URL; physical iPhone/Safari and authenticated cloud acceptance remain pending. Normal local pytest now runs without import stubs. No production data was changed or deployment performed.

## Collaboration Rules
1. Claim one task in **In Progress** with owner and timestamp before editing it.
2. Keep edits scoped to one feature and record all changed files.
3. Re-read this file immediately before beginning any edit.
4. Do not edit a file another model currently owns unless it is explicitly marked as shared.
5. Leave the shared files `WORK.md`, `pyproject.toml`, and `app/main.py` untouched while claimed by another model.
6. Record completed work, validation commands, diagnostics, and the next safe handoff.
7. Use transactions for database writes and immutable completed-set history.
8. Keep secrets, real Notion exports, media, and database files out of Git.

## In Progress
- None.
- Codex - 2026-12-17 - Completed approved landing and speed pass; checklist updated in `agentplan.md`. Progress has deferred visual stats, an exercise search immediately below and a horizontal history rail. Workout prioritizes Today's plan. Calendar is a seven-day swipe rail with a larger detailed Today card; drag moves POST asynchronously, show the existing loading veil after 500 ms and refresh in place. Overview renders its shell without the synchronous history scan, computes coverage in the deferred response and no longer preloads heavy analytics on unrelated pages. Validation: Python compileall, JavaScript syntax, six Jinja template compilations, and `git diff --check` passed. Automated tests were not run. Browser viewport interaction was not available. No data changes or deployment. Files: `app/main.py`, `app/static/app.css`, `app/static/calendar.js`, `app/static/charts.js`, `app/templates/calendar.html`, `overview.html`, `overview_heavy.html`, `progress.html`, `training_stats.html`, `workout_picker.html`, `app/workout_calendar.py`, `tests/test_dashboard.py`, and `tests/test_workout_calendar.py`.
- Codex - 2026-12-17 - Completed active workout banner and local shell caching, empty workout blank slate, compact workout tools, seven-day calendar and transparent muscle artwork; updated `agentplan.md`. Validation: full pytest (125 passed, 3 skipped), JS syntax checks, Python compileall, and `git diff --check`. Browser viewport checks unavailable. No deployment or data changes. Files released: `app/main.py`, `app/static/app.css`, `app/static/charts.js`, `app/static/workout.js`, `app/templates/layout.html`, `app/templates/nav.html`, `app/templates/overview.html`, `app/templates/resume_workout_bar.html`, `app/templates/today.html`, `app/templates/workout_picker.html`, `app/workout_calendar.py`, `tests/test_workout_calendar.py`, and `tests/test_workout_picker.py`.
- Codex - 2026-12-17 - Completed cream/suede/red/brown reference palette and initial page preloading; files released. Navigation warms main tabs and Program, History, Videos and Coaching using two background requests at a time after load. Overview details share a deferred request. Private HTML stays in memory; full POST navigation resets it. Entry shells include calendar behavior; prefetched styles load for correct tab rendering. Node syntax and diff checks passed; targeted dashboard/workout/calendar tests recorded in session. No browser visual verification or deployment.
- Codex - 2026-12-17 - Requested visual refresh complete; files released: app/static/app.css, app/static/workout.css, app/templates/theme_meta.html. Linen #E6E5DB page surfaces, cherry #E21251 actions, taupe #806B60 supporting contrast with darker taupe text for readability. Removed card fills/borders/shadows, flattened nested sections and resume bar, retained recognizable form controls. Dashboard/muscle-recency tests: 11 passed; git diff --check passed. No visual browser validation or deployment this session.
- Codex - 2026-12-17 - Final review of Copilot active workout/navigation implementation complete; files released. Fixed deferred Overview initialization after URL changes, restored-tab listener binding, pending Overview reloads, and stale active-workout restoration via browser Back. Pending set retries retain the original exercise; exercise switches preserve draft keys; edit/undo are blocked during uncertain saves. Extended endpoint authentication/idempotency coverage and corrected extra-exercise assertions for the new card UI. Validation and rollback details are recorded below.
- GitHub Copilot - 2026-12-17 - Integrated navigation commit `2b8ad2bd647dcde93ae262332e666a8d443b7371` into `perf/live-workout` (no push). Active workout implementation includes CSRF-protected explicit POST start, read-only picker GETs, server-timestamp elapsed timer, preserved exercise drafts, swipe/tap navigation, async set save/retry with session-scoped idempotency, finish guard, and active-session set editing. Shared Resume Workout bar is included on picker/standard shell and suppressed only when already viewing that active session. Overview shows summary/map before authenticated deferred heavy content; private responses remain `no-store`. Changed files: `app/main.py`, `app/training.py`, `app/templates/{today.html,workout_picker.html,layout.html,overview.html,overview_heavy.html,resume_workout_bar.html}`, `app/static/{workout.js,workout.css,charts.js,app.css}`, related workout/Overview tests, and `WORK.md`. Checks: full SQLite suite via local in-process psycopg import stub: **123 passed, 3 skipped**; Node syntax checks, Python `compileall`, and `git diff --check` passed. Native psycopg import fails under Windows Application Control, so this is not PostgreSQL validation. Browser on a copied synthetic DB: explicit start, GET does not start, resume/refresh clock and draft continuity, swipe/tap/reduced-motion, duplicate save, uncertain save retry, pending-save finish block, edit/undo, Resume bar, deferred Overview, tab URL/back, and narrow 320px no-overflow verified. Three-run local medians vs baseline (390×844, unthrottled loopback): start **314 ms vs 302 ms**, save **241 ms vs 296 ms**, exercise switch **138 ms vs 105 ms**; warm Overview click-to-content **216 ms vs 205 ms** (one post-change run). Final commit and rollback note remain.
- GitHub Copilot - 2026-12-16 - Added 1.25rem of separation after the calendar grid so the following plan card no longer touches it. Validation: `pytest tests\test_workout_calendar.py -q` (7 passed) and `git diff --check`. Files released: `WORK.md`, `app/static/app.css`.
- DEFERRED TO CODEX - 2026-12-16 - User requested that cleanup of both databases be handled by Codex. Scope confirmed: blank/whitespace/placeholder exercise names with no references. No database rows were changed because neither target was accessible from this workspace.
- GitHub Copilot - 2026-12-16 - Added type-to-filter controls to the Workout picker, Today, Program, and Coaching exercise selectors; existing Calendar/Progress searches remain. Search filtering preserves exercise option metadata. Validation: full pytest 116 passed, 3 skipped; JavaScript syntax and `git diff --check` passed. No database rows changed. Files released: `app/static/charts.js`, `app/templates/workout_picker.html`, `today.html`, `program.html`, `coaching.html`, `tests/test_workout_picker.py`, and `tests/test_dashboard.py`.
- GitHub Copilot - 2026-12-16 - Calendar now renders nine consecutive dates in a 3×3 grid with improved spacing and anchored workout-action popups that do not resize the grid. Validation: `pytest tests\test_workout_calendar.py -q` (7 passed); browser verified nine cells, three columns, no horizontal overflow at 320px, 390px, and 768px, and unchanged grid height with the popup open. Isolated preview stopped and cleaned; no deployment or user-data changes. Files released: `WORK.md`, `app/workout_calendar.py`, `app/static/app.css`, `app/templates/calendar.html`, and `tests/test_workout_calendar.py`.
- GitHub Copilot - 2026-12-16 - Calendar now displays four days horizontally at mobile widths, with compact month-day labels and full dates retained in `datetime`/`title`. Validation: `pytest tests\test_workout_calendar.py -q` (7 passed); browser verified four columns and no horizontal overflow at 320px, 390px, 520px, and 768px, including expanded workout actions at 320px. Isolated preview stopped and cleaned; no deployment or user-data changes. Files released: `WORK.md`, `app/static/app.css`, `app/templates/calendar.html`, and `tests/test_workout_calendar.py`.
- GitHub Copilot - 2026-12-16 - Overview now leads with Training consistency, uses compact centered visualizations, and hides explanations/point values in disclosures that collapse when changing slides. Muscle groups stay nested behind dropdowns. Calendar uses L1/U1/SA/L2/U2 labels, places Edit split in its header and Move the whole plan below the calendar; the original rotation is unchanged. Workout landing recommends today's calendar entry and reflects date moves; Program day reordering remains available. Validation: 109 pytest passed, 3 skipped; JavaScript syntax, Python compilation, and `git diff --check` passed. Browser verified equal visualization-card heights and no overflow at 320px, 390px, and desktop width; disclosures collapse on slide change; Calendar editor toggles. Temporary preview stopped and cleaned. No deployment or live-data changes. Files released: `WORK.md`, `app/main.py`, `app/workout_calendar.py`, `app/static/app.css`, `app/static/calendar.js`, `app/static/charts.js`, `app/templates/overview.html`, `app/templates/calendar.html`, `app/templates/workout_picker.html`, `tests/test_dashboard.py`, `tests/test_split_editing.py`, `tests/test_workout_calendar.py`, and `tests/test_workout_picker.py`.
- GitHub Copilot - 2026-12-16 - Overview stat cards remain equal in height across slides; muscle-volume wheel subgroups use related category shades; Calendar supports adding library exercises and creating fully specified exercises for a split day; Progress search filters blank/placeholder exercises. Validation: 107 pytest passed, 3 skipped; JavaScript syntax, Python compilation, and `git diff --check` passed. Isolated browser checks verified responsive card sizing, wheel colors, Progress filtering, Calendar search/editor, and creating an exercise directly from Calendar. No commit, push, deployment, or live-data changes. Files released: `WORK.md`, `app/analytics.py`, `app/main.py`, `app/static/app.css`, `app/static/charts.js`, `app/templates/calendar.html`, `app/templates/progress.html`, `tests/test_dashboard.py`, `tests/test_muscle_volume.py`, and `tests/test_workout_calendar.py`.
- GitHub Copilot - 2026-12-16 - Standalone set logging and empty workouts complete; files released. Workout picker offers a CSRF-protected one-set quick log, saved as a completed one-set history entry with idempotent retry handling, plus a separate action to start a fresh unassigned workout. Empty workouts resume from the picker and allow the normal exercise logger without a split. Existing split flow and no-session-on-picker-GET behavior preserved. Validation: full pytest suite 97 passed, 3 skipped; Python compilation and diff whitespace check passed. No deployment or live data changes.
- GitHub Copilot - 2026-12-16 - Warm cloud tab navigation optimization implemented and pushed as abbc20c. Batched Progress/Overview set reads, in-browser tab shell caching and pointer prefetch. JavaScript and Python compilation passed; full pytest remains blocked locally by Windows Application Control blocking psycopg's binary DLL. Authenticated live before/after timing remains pending.
- Codex - 2026-12-16 - Account spacing and cloud navigation performance implementation complete; files released. Compact Account toolbar, lifecycle-managed HTTPX transport, bounded PostgreSQL pool, one Overview phase lookup and Server-Timing are in place. Removed the inherited 7rem bottom-nav reserve from the Account shell. Authentication remains per-request and private responses remain no-store.
- Codex - 2026-12-16 - Cloud cutover complete; files released. User-saved DATABASE_URL and confirmed Supabase Auth owner configured in Render. Consistent SQLite/media backup retained at data/cloud-cutover-20261216T164357Z; local dashboard and supervisor paused. Through Supabase tools, initialized private schema from existing app migrations, staged 37 batches and atomically promoted records with all counts and full-row comparisons checked across 27 populated tables; identity sequences advanced, staging removed. Preserved 11 sessions, 110 performed sets, 1,186 imported history entries and all included provenance/configuration; no cloud videos. Every gymtracker table has RLS; anon/authenticated have no schema access. Revoked public API execution of existing public.rls_auto_enable event-trigger function following advisors; verified. Render deploy dep-dchc1prl550s739nk0eg of 43bcd83 is live at https://gymtracker-pgoo.onrender.com; startup database connection succeeded, external GET /health 200, / 303 to /login, /login 200. Free plan retained, auto-deploy off. Owner login/workout/phone acceptance remains user-side; optional PC worker not configured. Log new workouts in cloud only: original local SQLite/video library remains a snapshot, not synchronized; existing Windows startup entry unchanged. Remaining Supabase advisor: leaked-password protection disabled. No secrets committed or retrieved from Render.
- Codex - 2026-12-16 - Live cloud configuration checked; operational handoff recorded, files released. User confirmed Render My Workspace. Existing Free service srv-dcgo6hbncjis739fnbag now uses pip build, single-worker Python uvicorn start, /health, and manual deploys. Saved APP_MODE, APP_URL, DISPLAY_TIMEZONE, SUPABASE_URL and publishable key through Render; verified keys and service settings. Supabase dashboard access established and public signups disabled. Remaining: private DATABASE_URL, owner Auth user/OWNER_USER_ID, history cutover and live acceptance. No deployment or data transfer triggered. Local verification: 90 tests passed, 2 disposable-PostgreSQL tests skipped. Read-only transfer preview: 11 sessions, 110 performed sets, 1,186 imported history rows; videos excluded. No credentials recorded in repository.
- Codex - 2026-12-15 - Quick return login complete; files released. Valid remembered owner sessions skip login and expired access tokens refresh securely. Missing cookies on external navigation no longer erase remembered sessions; Account restores its CSRF cookie after browser restart. Improved Apple Password AutoFill form hints and added Face ID setup guidance. Validation: 16 auth/access tests passed, including wrong owner, expiry, outages and return-visit logout. Actual iPhone Face ID verification remains pending HTTPS deployment; no native passkey enrollment or live account changes.
- Codex - 2026-12-15 - Cloud implementation complete; files released. PostgreSQL/private schema, owner-only Supabase Auth, optional outbound PC coaching worker, cloud video restrictions, preview-first transfer and Render Free configuration delivered in atomic commits. Final local validation: 85 passed against SQLite and disposable PGlite/PostgreSQL; wheel build and packaged assets verified. GitHub CI uses PostgreSQL 17. Pending: live environment values, reviewed real-data cutover, deployment and actual Supabase/phone acceptance. No real data, PC process, videos, or remote schema changed during implementation.
- Codex - 2026-12-15 - Initial source publication prepared for phoenixMCode/gymtracker; WORK.md released. Initialized main and configured origin after confirming empty remote. Reviewed source inventory and common secret patterns; databases, imports, media, logs, and environment secrets excluded by .gitignore. Validation: 70 tests passed using .venv/Scripts/python.exe -m pytest -q --basetemp=.pytest_cache/push-check (short temporary path avoids Windows path-length failures). No application changes, real-data migration, remote schema changes, or deployment. Cloud requirements remain pending: free plans only, Supabase tracking/auth, optional PC-based AI and videos with no cloud video storage.
- Ultron - 2026-12-06T21:31:56+00:00 - Red, black and charcoal theme shipped; files released: app/static/app.css, app/templates/theme_meta.html, workout_picker.html, today.html, layout.html, program.html, coaching_chat.html, history.html, imports.html. Live palette verified across seven app pages at phone width; key text contrast checked, minimum 6.40:1. All 70 automated tests passed. No restart or workout data changes.
- Ultron - 2026-12-06T21:15:12+00:00 - Compact Program rows shipped; files released: app/templates/program.html, app/templates/program_exercise_row.html, app/static/app.css, tests/test_split_editing.py. Each exercise shows its targets in one disclosure row; day actions are under Day settings. 70 tests passed. On disposable data, tested add, expand, save, and remove at 320px, with six 51-52px rows and no horizontal overflow. Confirmed live Program and CSS serve the change without restart. No workout records changed.
- Ultron - 2026-12-06T21:10:06+00:00 - Edit Split fix complete and files released: app/main.py, Program/Overview/workout picker templates, tests/test_split_editing.py. 70 tests passed; touch-enabled Chromium verified both entry points, rename, custom exercise, and target save using disposable data. Updated private server restarted with existing allowlist; live Program and Overview verified HTTP 200. No workout records changed.
- Ultron — 2026-12-06T20:52+00:00 — Direct create-and-add shipped in source; files released: app/main.py, app/templates/program.html, tests/test_custom_exercises.py, pyproject.toml. 69 tests passed; temporary loopback Program verified. No real data changed. Existing private server was not restarted; its Tailscale status could not be read from this session.
- Codex — 2026-11-25 — Button links and phase targets complete; files released: app/phases.py, app/main.py, Today/Program templates, app/static/app.css, tests/test_phases.py. All content links styled as touch buttons while preserving navigation semantics. Phase selector previews app default sets/reps by compound/accessory/explosive role. Saving a dated phase automatically derives Today and Overview targets; phase reps override historical rep suggestions, fixed sets win, custom/no-phase retains manual targets. No template or performed-set rewriting. New session phase snapshots include prescription defaults; sessions with logged sets retain their phase. Working loads remain history-based. Validation: 51 tests passed including scheduled route targets, template immutability, fixed counts, custom behavior and explosive rep limits. Live Today/Program/Overview/CSS 200 and inline JS syntax verified after restart (launcher 26888). Safari visual confirmation remains user-side.
- Codex — 2026-11-25 — Workout focus complete; Today/Overview templates, app/main.py, app/static/app.css released. Today opens with current day and lift logger; selected lift persists in sessionStorage per workout with last-logged fallback. Sticky return-to-lift shortcut; date/phase details collapsed below logger. Overview contains all four days with exercise order, classification, targets and open-day links. Existing substitutions remain collapsed. Validation: 49 tests passed; restarted live server (launcher 29352); Today/Overview HTTP 200, lift-first HTML and four full split days verified, inline JS passes node --check. No database edits. Actual iPhone visual check remains pending.
- Codex — 2026-11-25 — Mobile cleanup complete; app/static/app.css and app/templates/today.html released. Responsive single-column mobile forms, nested-grid sizing, text wrapping, larger spacing, checkbox sizing, safe-area navigation clearance, readable exercise order. Substitution is a closed native disclosure, loads on opening, and disables submission during loading/errors/no matches. Short option names with match reasons on selection. Validation: 49 pytest tests passed; live Today/Program/Overview/Progress/Videos/CSS HTTP 200, correct freshness headers, closed disclosure verified from HTML, inline JavaScript passed node --check. No database changes. Actual Safari visual acceptance remains with user (browser host unavailable); reload existing page.
- Codex — 2026-11-25 — Safari freshness verified; claim released. Restarted latest app and confirmed live Today/Program/CSS HTTP 200. Workout pages now send Cache-Control no-store; static assets no-cache. Four approved days, phase controls, row exercise and fixed counts visible in server HTML. Current resumed workout is Lower 2; preserved user session. iPhone tab itself cannot be remotely refreshed here; user should reload once. Launcher 35780; logs/safari.*.log.
- Codex four-day baseline complete; affected files released for handoff.
- Codex dated phases complete; files released for handoff. User can schedule phases in Program.
- Codex exercise deduplication complete; files released for handoff.
- Codex handoff complete: Notion import and muscle-group files released for the next owner to claim.
- No active implementation claim. User can test the latest app on iPhone Safari.

## Current Scope
- Add body-weight tracking, recommendations, overview dashboard, and progress charts.
- Real Notion ZIP imported with user-confirmed lb units. Source records/pages are preserved; ambiguous values are never invented. Continue import review before using historical entries in coaching/statistics.

## Completed
- GitHub Copilot - 2026-12-16 - Targeted performance cleanup complete: Overview and selected Progress reuse one joined set-history read; active split plans are fetched in one joined query for Overview and coaching context; current content-versioned static assets are immutable-cached in cloud while dynamic pages remain `no-store` and stale/local assets revalidate. Tests prove query reuse and unchanged cancelled-session history semantics. Validation: full pytest 115 passed, 3 skipped; Python compilation and `git diff --check` passed. Tracked-file review found no files demonstrably safe to remove. No speculative indexes or schema changes: the request provided no concrete SQL query, live query plan, or workload metrics. No production load test or live data changes. Files released: `WORK.md`, `app/main.py`, `app/progress.py`, `app/analytics.py`, `app/baseline.py`, `app/templates/coaching_chat.html`, `history.html`, `imports.html`, `layout.html`, `login.html`, `program.html`, `today.html`, `workout_picker.html`, and `tests/test_app.py`, `test_baseline.py`, `test_cloud_auth.py`, `test_overview.py`, `test_progress.py`.
- Codex: migration 5 adds normalized muscle groups/focus relationships and Notion provenance/history tables without changing migrations 1–4. Imported all 1,445 rows, 188 source descriptions, and 312 pages; 178 distinct exercise pages and 1,186 linked historical entries. 30 group/focus tags populated.
- Codex: Program supports searchable library, editable muscle tags/equipment, and suggestions while creating exercises. Today substitutes by shared specific muscles/groups, explains matches, and excludes same-name copies and conflicting specific-muscle targets.
- Codex: `/imports` browses original history and review issues; `/imports/source` exposes original and normalized values. All imported text remains data (escaped); no source SQL or embedded instructions executed.
- Added migration 2 for body-weight history.
- Added Today recommended reps/load based on recent comparable sets and RPE.
- Added `/overview` with recent win, best estimated 1RM, active programs, body-weight entry/history, and local SVG progress charts.
- Converted bottom navigation to icon-only links with accessible labels/tooltips across all pages.
- Restarted the dashboard process and verified `/health` plus `/overview` return HTTP 200.
- 26 pytest tests pass; no Pylance diagnostics across `app` and `tests`.
- Core workout logging, session resume/complete/edit/undo, exercise library, splits, template assignment, progress, video upload/playback, rules coaching, proposal accept/decline, and workout-history CSV export.
- Deferred `/import/csv` and historical CSV/Notion import implementation intentionally remain out of scope.
- Added `scripts/Backup-WorkoutServer.ps1`, `scripts/Restore-WorkoutServer.ps1`, and README startup/recovery instructions.
- Final validation: 23 pytest tests passed; Pylance reported no errors across `app` and `tests`.
- **Approved implementation complete:** Completed-session history/totals, RPE/RIR, goals, Ollama proposals with rules fallback, and exercise substitutions.
- **Skipped per user:** Rest timer, sport calendar, and adherence metrics.
- Created local Ollama model `gym-coach:1` from `config/Modelfile.gym-coach`.
- Saved the supplied powerlifting/hypertrophy knowledge excerpt in `config/coaching-knowledge-v1.txt`.
- Updated app and Tailscale launcher defaults to use `gym-coach:1`.
- Verified the model is registered and returned a strict JSON proposal in a focused test.
- 29 pytest tests pass; app and Ollama integration have no Pylance errors.
- Added migration 4 for persistent coaching chat messages.
- Added `/coaching/chat` with bounded access to recent sets, goals, active session, and prior chat turns.
- Added Safari chat bubbles and a local Ollama fallback message.
- 32 pytest tests pass and the `/coaching/chat` route returns HTTP 200.
- Mobile split and overflow pass complete. Seeded split: Upper / Lower — Upper 1, Lower 1, Upper 2, Lower 2. Program supports renaming/reordering/deleting days and renaming the split; completed sessions remain intact.

## Next Priorities
1. Finish a consistent backup that includes SQLite, configuration, and media metadata/path data.
2. Document Tailscale startup and reboot commissioning.
3. Run final tests and Pylance diagnostics.
4. Review the 328 flagged import rows and workout grouping before promoting historical entries to live stats/coaching. ZIP contains attachment references but no downloaded videos or referenced tempo CSV; these are recorded in batch metadata.

## File Ownership
| Area | Owner | Status | Files |
|---|---|---|---|
| Coordination | Unassigned | Ready | `WORK.md` |
| FastAPI app shell | Unassigned | Planned | `app/main.py`, `app/config.py`, `app/dependencies.py` |
| Database infrastructure | Unassigned | Complete; available for integration | `app/database.py`, `tests/test_database.py` |
| Domain schema | Unassigned | Awaiting plan | `app/models.py`, `app/migrations/**` |
| Templates/static assets | Unassigned | Planned | `app/templates/**`, `app/static/**` |
| Tests | Unassigned | Planned | `tests/**` |
| Operations | Unassigned | Planned | `README.md`, `scripts/**`, `.gitignore`, `.env.example` |

## Conventions
- Python: modern Python 3.12-compatible syntax.
- Data: SQLite foreign keys enabled, explicit transactions, UTC timestamps for storage and explicit timezone display.
- HTTP: server-rendered HTML with limited JavaScript and anti-CSRF for writes.
- Network: bind through configuration; safe scaffold default is loopback only.
- Dependencies: FastAPI, Uvicorn, Jinja2, python-multipart, HTTPX, pytest, pytest-asyncio, Alembic or built-in versioned migrations.
- Never expose Ollama, SQLite, media, configuration, or logs publicly.

## Validation
- Configure a Python 3.12 environment before use.
- Run `python -m pytest` for tests.
- Run `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` for local development.

## Handoff Record
### 2026-11-25 — Athlete-approved four-day baseline
- Installed and activated Default four-day split (ID 2), preserving prior split and all workout history. Day sizes/order: Upper 1 strength (6), Lower 1 squat (5), Upper 2 hypertrophy (6), Lower 2 deadlift (5). All 22 labels and classifications match the supplied plan. Pec deck/chest fly uses the generic Pec Deck entry; no equipment-specific alternatives silently selected.
- Explicit counts only: Upper 1 pec deck 1, Lower 1 leg extension 1, Upper 2 pec deck 2. Other sets and all rep targets are NULL, not default prescriptions. Migration 8 makes template targets nullable and adds classification/fixed count/label fields. Changing a fixed count requires an explicit approval checkbox; user-requested template edits remain possible. Phase switching does not reorder or replace exercises.
- Registered `chest_supported_machine_row` with Machine equipment, Horizontal pull, primary Lats/Rhomboids/Middle trapezius and secondary Biceps/Rear deltoids; weight/reps/sets/RPE/RIR metadata. Added missing generic Lateral Raise, Triceps Extension, Incline Biceps Curl and Hang Clean entries, reused exact existing exercise identities elsewhere.
- Today defaults to/resumes an active split day and offers the day's exercises in planned order (honoring recorded substitutions). Program shows classification and unset targets. Ollama requests include baseline rules and active program; peaking is available as a phase type. Olympic proposals reject failure-level RPE and fallback asks about bar speed/technique/fatigue. Sport/recovery input is requested through coaching rather than invented; unreviewed imports remain excluded from verified stats.
- Changed schema, baseline module, training/main/phases/coaching/Ollama, Today/Program templates, baseline tests and existing muscle test. 49 tests passed. Live health/Program/Today HTTP 200; verified six Upper 1 choices, fixed counts and blank rep targets. Database integrity ok and no FK violations.
- Backup: `data/backups/before-default-split-20261125T174333Z.sqlite3`. Restarted verified Uvicorn process; launcher 28552. `install_baseline` is idempotent and will not overwrite subsequent user modifications. Existing generic split remains inactive; no workout/session data removed. No actual dated phase schedule or working weights were assigned.

### 2026-11-24 — Date-based phasic training
- Added migration 7 and `app/phases.py`: dated phases (eccentric/isometric/concentric plus hypertrophy/strength/power/deload/custom), inclusive boundaries, overlap rejection, review dates and tempo/instructions. No actual training schedule seeded without user's chosen dates.
- Today shows Toronto date, current phase/week/day, review due and upcoming phase. Program schedules phase blocks. Session workout date and JSON phase snapshot are stamped before logging, then locked after any set; resumed workouts retain their original date. History displays saved date and phase. Existing completed workouts are not rewritten or assigned invented phases.
- Local Ollama proposals and chat receive current training calendar context. This adds phase scheduling/context; it does not automatically prescribe phase-specific loads or overwrite templates.
- Validation: 45 tests pass (Toronto UTC/daylight-offset date boundaries, phase transition, overlap rejection, immutable logged snapshot, CSRF/routes). Live `/health`, `/`, `/program`, `/history` return 200; schema 7 and integrity check ok. Backup: `data/backups/before-phases-20261125T041154Z.sqlite3`. Hidden launcher 31448 started; no router changes.
- Changed `app/schema.py`, `app/phases.py`, `app/training.py`, `app/main.py`, Program/Today/history templates, `tests/test_phases.py`, WORK.md.

### 2026-11-24 — Exercise duplicates combined
- User requested combining duplicate exercises. Migration 6 adds source-to-canonical mapping and an archive of merged exercise metadata. `app/merge_exercises.py` merges case/whitespace-equivalent names and clear BB Squat/Barbell Squat and barbell flat bench/Bench Press aliases, unions muscle tags, and repoints history, sets, goals, templates and applicable proposal references transactionally. Conflicting equipment/modes or session substitution choices are not silently merged.
- Applied: 178 library entries reduced to 92 (86 duplicates merged). Distinct machine/location variants and unnamed placeholders remain separate. Every one of 1,186 history entries and 1,445 original source rows preserved byte-for-byte except canonical exercise pointers in normalized data. Integrity check ok; foreign-key check empty.
- Backup: `data/backups/before-exercise-merge-20261125T040428Z.sqlite3`. Audit: `data/exercise_merge_report.json` and exercise_merge_archive SQL table. All original source-page identities retained in exercise_source_pages, so re-import does not recreate merged entries.
- Validation: 40 tests passed, including merge preservation and re-import-after-merge. Live Program page shows 92 library entries. Changed schema, importer, new merge module/tests, import-page explanation and WORK.md. Database-only library changes are immediately visible without server restart.

### 2026-11-24 — Codex Notion import and muscle recommendations
- **User request:** Import `C:\Users\minec\Downloads\Notion_Workout_Migration.zip`, add exercise muscle groups and matching substitutions/new-exercise suggestions. User confirmed all historical weights are pounds. Cellular page previously confirmed working; continued implementation explicitly authorized.
- **Changed:** `app/schema.py` (preserved 1–4; appended 5), `app/import_notion.py`, `app/muscles.py`, `app/main.py`, `app/templates/program.html`, `app/templates/today.html`, `app/templates/imports.html`, `tests/conftest.py`, `tests/test_notion_muscles.py`, WORK.md. Test fixtures now isolate app database/media from real user data.
- **Database:** consistent SQLite backup at `data/backups/before-notion-20261125T035531Z.sqlite3`; exact ZIP archived by SHA256 in `data/import_archive/`; row-level exception report at `data/import_report.json`. All locations ignored by Git. No deletion or rewriting of existing workout records.
- **Verification:** 37 tests passed including migration preservation, rollback, re-import deduplication, source fidelity, unknown values, CSRF and substitution specificity. Every original JSON row and page compared against live SQL; integrity_check ok and foreign_key_check empty. Second real import added zero exercises/history, skipped 1,445 existing rows. Routes `/`, `/health`, `/program`, `/imports`, `/overview` return 200; live squat suggestions checked. Inline JavaScript syntax checked with Node. Browser host unavailable; no visual Safari verification claimed.
- **Data semantics:** Exercise pages retain distinct source identity (180 exercise rows refer to 178 pages). Same-name histories are not merged. Strict numeric parsing; tempo/load annotations and missing values remain original strings with null normalized fields and review reasons. Numeric history is stored in notion_history; no artificial workout grouping, set classification or training mode is inferred. Imported history does not yet feed live progress/coaching calculations. Existing body-weight/program rows are queryable originals under notion_records and shown in Other preserved records.
- **Operation:** restarted only verified Uvicorn process; hidden launcher 28812 serves Tailscale IP. Import CLI: `py -3.13 -m app.import_notion ZIP --unit lb` previews in memory; add `--apply --database data/gymserver.sqlite3` to apply transactionally. Re-import preserves prior rows and user-edited muscle tags.

### 2026-11-24 — Live Tailscale test dashboard
- Both devices online; Tailscale ping to phone succeeded. Laptop 100.88.206.102, phone 100.74.51.19.
- Changed `app/main.py`, added `tests/test_access.py` and `scripts/Start-TailscaleDashboard.ps1`. Host validation and source-IP allowlist protect all HTTP routes. Launcher disables proxy-header trust and access logging, binds only to laptop Tailscale IPv4, and allows phone plus laptop addresses.
- Validation: 10 pytest tests passed, including rejected hosts/sources and spoofed forwarded-header rejection. Live health GET returned ok; listener scoped to 100.88.206.102:8000.
- Running hidden PowerShell launcher process 19276; logs under ignored logs/. This is a temporary process, not reboot-persistent startup. No Windows firewall or tailnet policy changes made (current process is non-admin); application allowlist enforces phone-only remote HTTP access. Tailnet-wide isolation remains unverified.
- Next: user opens http://100.88.206.102:8000/ on iPhone cellular with Tailscale on, then verifies fresh requests fail with Tailscale off. Do not claim cellular/reboot acceptance yet. Copilot may claim next task without overwriting running access controls.

### 2026-11-24 — Tailscale replaces router setup
- **User decision:** Tailscale and its hosted account approved; no router changes. Supersedes previous WireGuard/public-WAN gate.
- **Completed:** Installed official Tailscale 1.104.7 via winget; installer hash verified. Windows Tailscale service is Running with Automatic startup. CLI reports Logged out.
- **Changed:** Added overriding decision to `Workout_Server_Plan.md` and active Tailscale instructions to `docs/private-access.md`; original direct-WireGuard instructions explicitly superseded.
- **Next:** User signs in on laptop and iPhone using the same account. Then inspect actual Tailscale IPs, restrict phone access to dashboard port, bind app to laptop Tailscale IP, and run real cellular and reboot acceptance tests. No router/firewall/app-binding changes made this turn. No application code changed, so no repeated app tests needed.

### 2026-11-24 — Router information received
- User confirmed Rogers Internet and CGM4981SHW / XB8 gateway with port-forwarding support. This establishes a candidate configuration, not successful inbound reachability.
- Rogers official port-forwarding guide: https://www.rogers.com/support/internet/use-port-forwarding-with-rogers-xfinity . Use the Rogers Xfinity app for configuration. Planned Windows-hosted WireGuard uses only UDP 51820; dashboard and Ollama ports stay unforwarded. No bridge-mode change needed for this design.
- Next: confirm WAN/public IPv4 or inbound IPv6, then pair WireGuard and perform real cellular acceptance. Router settings have not been changed.

### 2026-11-24 — Codex private-access readiness
- **Changed:** `Workout_Server_Plan.md` (verbatim supplied attachment), `docs/private-access.md`, `scripts/Test-PrivateAccessReadiness.ps1`, shared `WORK.md`.
- **Validation:** Read-only inventory completed successfully using `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\Test-PrivateAccessReadiness.ps1`; normal invocation blocked by local execution policy. No persistent policy change. `py -3.13 -m pytest -q`: 7 passed after Copilot app-shell handoff.
- **Observed:** WireGuard absent; Wi-Fi gateway 10.0.0.1; global IPv6 and default IPv6 route present (not proof of inbound reachability); port 11434 listening on loopback; firewall profiles enabled; AC sleep disabled.
- **Pending:** Router model/ISP/WAN address, inbound reachability, actual WireGuard pairing, scoped firewall review, cellular/tunnel-off/unauthorized/home/reboot tests. User answered only that nothing was installed yet. No remote-access milestone claimed complete.
- **Copilot next action:** Read the saved full plan and guide. Preserve its private-access-first gate. Infrastructure files are released for claim; no domain schema or workout features implemented in this task.

### 2026-11-24 — GitHub Copilot
- **Changed:** Core app routes/templates, session/template workflows, coaching review, CSV export, backup/restore scripts, README, and `WORK.md`.
- **Deferred:** Historical data import; no real export mapping exists yet.
- **Validation:** `C:/Users/minec/AppData/Local/Programs/Python/Python313/python.exe -m pytest -q` — 23 passed. Workspace diagnostics: no errors.
- **Next:** Restart the Tailscale dashboard process, verify all five pages through iPhone, and begin imports later with a real source export.

### 2026-11-24 — Successful Safari-server launch and Tailscale readiness
- **Validation:** Server reachable at `http://100.88.206.102:8000/` from iPhone Safari. All tested routes returned expected results. Tailscale connectivity confirmed.
- **Next:** Proceed with acceptance testing steps.

### 2026-11-24 — Claim coaching chat milestone
- GitHub Copilot — 2026-11-24 — Claim coaching chat milestone: migration 4 for local chat history, history/context summarization, Ollama chat API, Safari chat UI, and tests. Editing `app/schema.py`, `app/ollama.py`, `app/main.py`, `app/templates/coaching.html`, `app/static/app.css`, `tests/test_coaching_chat.py`, and `WORK.md`.

### 2026-11-28 - Startup setup claim
- Codex owns scripts/ startup helpers and README.md for hidden Windows sign-in startup with restart supervision. Existing app and access controls preserved.

### 2026-11-28 - Windows startup complete
- Added scripts/Watch-Dashboard.ps1 and scripts/Install-DashboardStartup.ps1; documented setup/removal in README.md. Installed GymServer.vbs in current user's Windows Startup folder and launched hidden supervisor. Files released.
- Supervisor uses a named mutex, retries after 15 seconds, and writes rotated startup logs. Existing Tailscale binding and phone allowlist preserved.
- Verified live /health returned ok, terminated only the identified Uvicorn listener, and verified automatic recovery with a new PID and /health ok.
- Startup is at user sign-in, not before login; normal user session has no elevated administrator token. No reboot performed. PC must remain awake.

### 2026-11-28 - Visual formatting claim
- Codex owns app/static/app.css and templates for browser-based phone/desktop inspection and formatting fixes. Baseline: 51 pytest tests pass. Headless Chromium available; no live form submissions planned.

### 2026-11-28 - Visual formatting complete
- Reviewed actual headless Chromium and WebKit screenshots. Updated app/static/app.css, templates/today.html, templates/program.html, templates/coaching_chat.html. Files released.
- Paired numeric logger fields on mobile, aligned session header and removed stray question-mark separator. Program sections and individual day editors now expand on demand; phase deep links still open their section. Chat composer no longer covers replies. Desktop navigation constrained to content width; adjacent action links separated; buttons inherit font in WebKit.
- Validation: 51 pytest tests passed; nine live routes at 320/390/1440 widths all HTTP 200 without horizontal overflow or JS errors. Chromium and WebKit interaction checks passed for phase deep link/preview, library filter, day expansion, exercise selection, unobscured Save set and chat. No live forms submitted. Screenshots and audit scripts saved under ignored logs/visual and logs/.
- Program initial phone height reduced from 28,267 to 1,358 px. Changes verified live without server restart. Physical iPhone/keyboard behavior not directly tested.

### 2026-11-28 - Shoulders and arms day claim
- Codex: append day five to active split with existing library exercises and adjustable targets; back up first and preserve original days/history.

### 2026-11-28 - Shoulders and arms day complete
- Added Shoulders & Arms as day 5 (ID 9) in active split 2; renamed default four-day title to Five-day split. Exercises: DB Shoulder Press, Lateral Raise, Rear Delt Fly, Incline Biceps Curl, Triceps Extension. Sets/reps remain NULL and adjustable, no fixed counts.
- SQLite backup saved before transaction. Verified every existing day, template exercise, session and performed set unchanged; integrity and foreign-key checks pass. Live Overview and Program return 200 and show new day/exercises. No application code changes. Claim released.

### 2026-11-28 - Shoulders and arms revision claim
- Codex: apply user's seven-exercise order to day five; preserve adjustable targets and history.

### 2026-11-28 - Shoulders and arms revision complete
- Day five now follows user order: DB Shoulder Press (existing shoulder-press selection), Lateral Raise, Rear Delt Fly, Hammer Curl, Preacher Curl, JM Press, Triceps Extension. Targets remain adjustable. Backup saved before atomic update; other days and all sessions/performed sets verified unchanged. Integrity/FK checks and live Overview verification passed. Claim released.

### 2026-11-28 - Explicit workout selection claim
- Codex owns app/main.py, Today/picker/Overview templates and regression tests. Root page must show split choices without creating or selecting sessions; workout edits must return to chosen day.

### 2026-11-28 - Explicit workout selection complete
- Root Today page now renders workout_picker.html with all active split days and no session creation/resumption. Empty previously auto-created workouts are not labeled active; sessions with logged sets offer Resume. Explicit day selection validates membership in active split before opening the logger.
- Updated app/main.py redirects for saving/undoing sets, effort, workout dates and substitutions to stay on selected day. Today status now Ready/In progress; change-day link returns to picker. Overview link updated. Existing sessions/history preserved.
- Validation: 54 pytest tests pass including new tests/test_workout_picker.py (no root-page mutation, selected Lower day survives logging/undo/resume, completion creates no next workout, invalid day rejected). Phase route test now explicitly selects a day. Restarted verified Uvicorn listener through supervisor; health ok. Live Chromium/WebKit screenshots show all five choices without overflow, and repeated page visits leave all session rows unchanged. Files released.

### 2026-11-28 - Workout recovery controls claim
- Codex owns main/training, History/Today/picker templates and tests for confirmed workout deletion and reopening exact completed sessions. Preserve dates, phase snapshots and logged sets on reopen.

### 2026-11-28 - Workout recovery controls complete
- Added Continue workout on completed History cards and Resume on unfinished cards. Reopening changes only status/completed timestamp and clears cached totals; dates, phase snapshots, sets and effort remain intact. Exact session_id navigation prevents opening a newer workout on the same day. Workout mutations return to that exact session.
- Added shared delete confirmation UI to History and active workout, with required checkbox enforced server-side and CSRF protection. Permanent session deletion cascades sets/effort/substitutions/totals, excluding them from stats; video records/files remain with cleared links. History now shows unfinished workouts too and computes current totals with lb-to-kg conversion. Picker links to History.
- Validation: 56 pytest tests pass, including exact-session reopening with newer same-day session, preserving records, continuing and recompleting, CSRF/missing confirmation, cascading deletion, video retention and repeated submissions. Chromium/WebKit real click flows passed using isolated logs/recovery-browser.sqlite3; screenshots inspected. User workout data untouched by tests. Restarted live server and verified health and History controls. Files released.

### 2026-11-28 - Dropdown picker claim
- Codex owns workout_picker.html: replace day cards with required blank-default dropdown and explicit Open workout submit.

### 2026-11-28 - Dropdown picker complete
- Replaced day cards with native labeled dropdown, blank required placeholder, and Open workout button. All five days available; days with logged sets retain Resume workout hint. History link preserved.
- Validation: 56 tests pass. Live Chromium/WebKit checks verified blank default, required selection and correct Shoulders & Arms submission (navigation intercepted to avoid creating a session). Mobile screenshot inspected. Template update is live; no restart needed. File released.

### 2026-11-28 - Workout-centered dashboard claim
- Codex owns analytics/progress/coaching/video routes, shared navigation/templates/static assets, appended schema migration and tests. Scope: drill-down charts, 14-day muscle coverage, automatic weekly overview review, central dumbbell workout tab, set-linked videos, readable proposals. Preserve history and fixed training prescriptions; use logged data with explicit coverage limitations.

### 2026-11-28 - Workout-centered dashboard complete
- Added app/analytics.py and migration 9 (weekly_reviews plus video attachment snapshots). Progress now opens exercise charts with estimated 1RM/heaviest load/reps/working sets/volume, 4-week/12-week/all-time ranges, lb/kg conversion, workout-date grouping, tap/keyboard point readout and data table. Chart first, controls expandable. Legacy progress comparisons now normalize units.
- Shared five-tab nav: Overview, Progress, larger central dumbbell Workout, Videos, Coach. Program remains accessible from Overview and picker. Overview shows 14-day stats, daily-set chart, muscle coverage comparing recent/prior seven days, latest-lift estimate, and weekly focus. Coverage deduplicates tags per group and discloses indirect involvement, untagged exercises and unreviewed import exclusion; no fabricated volume targets or program edits.
- Weekly review is generated from logged data on first Overview visit each local week, cached with source fingerprint and refreshed for corrected source records. Next due date visible. This is an in-app data-based review, not an external notification or unattended LLM call. No chat needed.
- New uploads require a valid set and save session/set IDs plus attachment snapshot. Active workout and History set lists link to attachments; Videos shows set/date/load/reps and filters selected set. Legacy/detached clips can be assigned; removed sets retain attachment details. Verified real MP4 upload, playback and HTTP byte ranges.
- Coach review cards show exercise, suggested load change, optional reps/RPE, reason and clear Save/Dismiss actions. Saved means reference only. Resolved decisions cannot be overwritten by repeated submissions. Missing RPE no longer defaults to permissive load progression.
- Validation: 61 pytest tests; JS syntax check; 48 page/viewport checks at 320/390/1440 in Chromium/Edge and WebKit; interactions for all chart metrics, point selection, suggestions, set logging/attachment and H264 playback in both engines. Test data stayed in copied logs/dashboard-preview.sqlite3. Screenshots inspected. Restarted live server; nine live routes return 200. Integrity/FK checks pass; snapshots confirm real sessions, sets, splits, videos and imported records unchanged.
- Backup: data/backups/before-dashboard-live-20261128T172420Z.sqlite3. Live migration version 9. Changed analytics/progress/coaching/main/schema, shared and feature templates, CSS/charts.js, new tests/test_dashboard.py. Files released.

### 2026-11-28 - Extra workout exercises and muscle audit claim
- Codex owns session-only exercise membership, Today UI/routes, muscle catalog/review data, analytics role separation and tests. Review all library entries; preserve unnamed placeholders rather than guess; preserve split/history. Back up before applying metadata.

### 2026-11-28 - Extra exercises and muscle audit complete
- Migration 10 adds session_exercises, exercise archival and tag-review metadata. Today has a searchable Add an extra exercise panel; additions join only the selected session, remain when resumed/reopened, and do not change template exercises or future workouts. CSRF, active-session/exercise validation, duplicate handling and archived/placeholder rejection included. Added exercise becomes selected automatically.
- Audited all 97 library entries. Applied specific muscle groups and anatomical primary/supporting roles to 80 named exercises via app/muscle_catalog.py. User requested removal of Torture Row and Single Arm Torture Row: archived both, preserving history. 15 unnamed imported placeholders flagged needs_name; no guessed anatomy. Active library contains no broad Legs/Back/Shoulders or movement-pattern muscle tags. Gym variants retain IDs and histories.
- Overview uses primary-target group counts with separate assisting/stabilizing counts; aliases normalize specific groups and supporting-only groups are not flagged as missing primary work. Weekly review fingerprint refreshes on role changes. Program displays and edits specific roles with derived group tags. Substitution ranking compares primary targets, not incidental stabilizer overlap. Catalog references NASM/ACE exercise guidance and NCBI anatomy; role labels are approximate movement interpretations, not measured stimulus.
- Validation: 66 pytest tests pass. Chromium/WebKit verified search/add/log extra, fresh same-day workout excludes it, editable tags, removed library entries and responsive specific volume at 320/390/1440. All test workouts stayed in logs/muscles-preview.sqlite3. Live health/routes return 200, schema 10, 80 detailed profiles/15 needs-name entries, no test session memberships. Primary-role and Overview screenshots inspected; FK/integrity checks clear.
- Backup before application: data/backups/before-muscle-tags-apply-20261128T180704Z.sqlite3. Audit report: data/muscle_tag_review.json. Verified sessions, performed sets, split templates/days/targets, videos, original Notion records/history and exercise identities unchanged. Changed schema/training/main/muscles/analytics, new muscle_catalog, Today/Program/Overview templates, dashboard test and new tests/test_workout_extras_muscles.py. Files released.

### 2026-12-15 - Cloud step 1: PostgreSQL compatibility
- Added private-schema PostgreSQL adapter, transactional migrations, explicit packaging and dual-database SQL fixes; retained SQLite defaults.
- Validation: existing 70 tests pass; 2 PostgreSQL adapter/integration checks pass against disposable local PGlite, including migrations, rollback, idempotent sets, baseline, RLS and primary pages. Added GitHub CI with PostgreSQL 17.
- Next: owner authentication and optional PC features. No real database or remote schema accessed.

### 2026-12-15 - Cloud step 2: owner authentication
- Added validated cloud configuration, owner UUID enforcement with Supabase Auth, secure HTTP-only session cookies, refresh/logout, CSRF and origin checks. Local network allowlist remains the default.
- Validation: 76 passed, 1 PostgreSQL integration test skipped in this local-only run; added login, unauthorized routes, wrong owner, refresh, logout and outage tests. PostgreSQL integration was validated in step 1.
- No credentials stored in source; no live service restarted.

### 2026-12-15 - Cloud step 3: optional PC features
- Added authenticated outbound PC coaching worker with bounded jobs, leases, expiry, validated results and duplicate-result protection. Tracking does not wait for Ollama; cloud UI shows PC availability.
- Cloud blocks all video uploads, mutation and file routes before reading upload bodies. Videos remain in the existing private PC library, optionally linked by PC_DASHBOARD_URL.
- Validation: full SQLite/PostgreSQL suite 82 passed; subsequent focused auth/video/worker tests 13 passed after adding worker-client coverage. No PC process or media file changed.

### 2026-12-15 - Cloud step 4: safe transfer utility
- Added read-only SQLite snapshot preview and explicit apply-to-empty-PostgreSQL transfer. Excludes video records/local paths and transient jobs; preserves IDs, checks foreign keys/counts and resets sequences. Refuses existing cloud data.
- Validation: 3 PostgreSQL tests pass, including synthetic transfer, unchanged source bytes, video exclusion, next-ID allocation and overwrite refusal. Real workout data was not read or transferred.

### 2026-12-15 - Cloud step 5: Render configuration and release checks
- Added Render Free blueprint, Python 3.13 selection, correct pip/uvicorn commands, environment examples and setup/cutover instructions. Existing manual Render services must update their settings; YAML alone does not change them.
- Render's service origin is auto-detected. Packaged HTML/CSS/JS are included and resolved relative to the app module.
- Validation: 85 tests pass including local regression, authentication, worker, PostgreSQL and transfer checks. Normal isolated wheel build passes and includes assets. Live Auth/Render verification requires user account settings and has not been performed.

### 2026-12-16 - Navigation, muscle volume and workout calendar
- Removed Videos and Coaching from bottom navigation, added Account information, and added a 30-day primary-target working-set volume wheel to Overview. Added a five-workout rolling calendar following the requested split order, with missed-workout shifting and whole-plan/individual date moves. Existing routes/data, workout history and owner-only/no-store behavior remain intact.
- Validation: 104 pytest tests passed, 3 skipped; Python compileall, JavaScript syntax checks and `git diff --check` passed. A disposable local browser preview verified 320px/390px layouts without horizontal overflow, the volume wheel, date-control plan moves and whole-plan/individual touch-style drag moves. Safari/iPhone acceptance remains pending. No live data, deployment, commit or push.
- Files released: `app/auth.py`, `app/analytics.py`, `app/main.py`, `app/schema.py`, `app/training.py`, `app/workout_calendar.py`, `app/static/app.css`, `app/static/charts.js`, `app/static/calendar.js`, Account/Overview/navigation/calendar/workout-picker templates, and focused app/dashboard/calendar/muscle-volume tests.

### 2026-12-16 - Overview deck and calendar interaction refinement
- Grouped muscle-volume details into collapsed Chest, Abs, Back, Arms, Shoulders and Legs sections. Overview now presents Resume, an accessible 10-second stats deck (muscle volume, training consistency and recent win), then the last-14-days summary. Added Calendar as a tab immediately after Workout.
- Calendar cards are compact and draggable as a whole; Open workout and date moves are in a collapsed actions menu. Replaced plain-text drag payloads and blocked off-date drops from navigating away. Preserved date controls and touch dragging.
- Validation: 105 pytest tests passed, 3 skipped; Python compileall, JavaScript syntax checks and `git diff --check` passed. Disposable Chromium checks verified 320px/390px without horizontal overflow, deck timing/pause/reduced-motion behavior, category disclosure, drag/drop after tab-cache navigation, cascading schedule moves and safe handling of off-date drops. Safari/iPhone acceptance remains pending. No live data, deployment, commit or push.
- Files released: `app/analytics.py`, `app/static/app.css`, `app/static/calendar.js`, `app/static/charts.js`, `app/templates/calendar.html`, `app/templates/nav.html`, `app/templates/overview.html`, and focused dashboard/calendar/muscle-volume tests.

### 2026-12-16 - Manual statistics and calendar card menus
- Removed automatic stats rotation and the visible timing note; added manual previous/next arrows. Removed calendar drag instructions and made each workout card open its Open workout/date options when clicked while retaining whole-card drag and touch moves.
- Validation: 105 pytest tests passed, 3 skipped; JavaScript syntax, Python compilation and `git diff --check` passed. Isolated Chromium preview verified 320px/390px layouts without horizontal overflow, manual slide navigation staying put after 10 seconds, click-to-open options, and native plus touch-style moves without opening the menu or leaving Calendar. Safari/iPhone acceptance remains pending. No live data, deployment, commit or push.
- Files released: `WORK.md`, `app/static/app.css`, `app/static/calendar.js`, `app/static/charts.js`, `app/templates/calendar.html`, `app/templates/overview.html`, `tests/test_dashboard.py`, and `tests/test_workout_calendar.py`.


### 2026-12-17 - Active workout final review and commit handoff
- Finalized Copilot implementation on `perf/live-workout`, based on `e6b2672`. Includes explicit POST workout start/resume, elapsed clock, exercise navigation/drafts, asynchronous idempotent saves, finish guard, last-set editing, shared Resume bar and deferred Overview details. No schema migrations.
- Review fixes: navigation updates the URL before dispatching page initialization; DOM listeners use element identity rather than cached HTML attributes; deferred loading restarts when a loading placeholder is restored and ignores detached responses. Active workouts reload fresh server state on browser Back. Pending retries use the saved exercise ID even if the URL requests another exercise; draft keys survive exercise switches; detached workout pages cannot overwrite current drafts; edit/undo wait for pending saves.
- Validation: `../gymtracker/.venv/Scripts/python.exe -m pytest -q --basetemp=.pytest_cache/final-check-2`: **123 passed, 3 skipped**, without psycopg import stubs. The skips require disposable PostgreSQL. After strengthening the extra-exercise assertions, its focused suite passed **5 tests**. One existing FastAPI/Starlette TestClient deprecation warning remains.
- JavaScript integration checks: `node logs/browser-check/check.cjs` passed against actual HTML rendered from a disposable synthetic SQLite fixture using local jsdom. Covered repeated/cached tab navigation and browser Back; Overview load, leave and return while pending; pending-save exercise identity; edit/undo/finish guards; exercise-switch draft/key continuity and explicit draft discard. These are DOM behavior checks, not new visual or physical-device validation. Local fixture/dependency files stay under ignored `logs/`.
- `node --check app/static/workout.js`, `node --check app/static/charts.js`, Python compileall, and `git diff --check` passed. Earlier Copilot mobile visual checks are recorded above; no new cloud performance claim.
- Release: local Git commit only. No push, merge to main, deployment, user database, media or secrets included. Existing CI provides PostgreSQL checks when the branch is later published; physical iPhone/Safari acceptance remains pending.
- Rollback: revert the single final active-workout commit with `git revert <commit>` on the branch containing it. This restores the pre-feature source behavior without changing workout data; no database restore or schema rollback is required. Redeploying would be a separate action.

### 2026-12-17 - Workout tab mobile-first refresh
- Reworked the Workout landing around one header/date-or-elapsed chip, one active-session Resume action, today’s plan/next-up and quiet empty workout action. Added matching timer header to the active logger and kept fresh server state on Workout navigation.
- Added reusable gum tint/chip tokens, accessible equal-width selected Workout tab, responsive card spacing, and cleared competing calendar shortcuts.
- Validation: 125 pytest passed, 3 skipped; `node --check` for workout.js/charts.js, Python compileall and `git diff --check` passed. Browser access host was unavailable, so requested viewport screenshots and live browser interactions remain unverified. No production data or deployment touched.
### 2026-12-17 - Loading veil timing correction
- Moved the 500 ms threshold from page fetch completion to the full navigation operation. The veil now remains active until the page shell is replaced; slow response parsing yields a paint before replacement so the veil can show over the old screen while the update happens.
- Background shell prefetches do not trigger the overlay. Overview detail loading remains covered through its DOM insertion; the standalone Workout picker now includes the shared veil.
- Validation: `node --check app/static/charts.js` and `git diff --check` passed. Browser host unavailable; slow-network visual behavior remains pending. No production data or deployment changed.
### 2026-12-17 - Active tab, gum, and muscle art polish
- Selected bottom-navigation item now expands and neighboring icons/labels condense for every tab; selected styling uses the shared gum pill. Active workout headers and timer chips now use gum backgrounds. The compressed muscle JPEGs blend into the cream canvas to hide their white matte.
- Validation: CSS/source review and `git diff --check`; browser visual inspection unavailable in this session. No data or deployment changes.
