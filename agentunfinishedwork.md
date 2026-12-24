# Gym Tracker continuation checkpoint

## Original objective
Continue `codex/private-users-and-diagram-preferences`: complete and verify the private accounts, first-login preferences, per-account diagram/weight units and female diagram integration; then reorganize code/tests/assets, audit redundancy, and run the full Python/JavaScript/syntax/deployment checks. Preserve `main`, existing history, routes, data formats and user changes. Do not deploy or merge.

## Current checkout
- Separate worktree: branch `codex/organize-private-users`, based on pushed commit `283fdaf` from `origin/codex/private-users-and-diagram-preferences`.
- `main` checkout remains untouched, including its existing untracked files.
- The pushed branch contains the private account and preference implementation, female grayscale assets, 56 SVG overlay paths, feature tests and two focused docs. Its existing modules and test files are flat; anatomy assets are split between static files and templates.

## Work completed this turn
- Fetched the named branch and created an isolated worktree and local continuation branch.
- Moved modules under `app/accounts`, `workouts`, `programs`, `analytics`, `database` and `integrations`; grouped templates and tests by feature.
- Grouped male/female artwork, metadata and the female license under `app/static/anatomy`; moved inline overlays under `app/templates/anatomy`.
- Updated imports, Jinja references, static URLs, package data, tests and CI discovery. Kept `app.main:app` and legacy anatomy static URL aliases.
- Added `docs/repository-structure.md`, `docs/code-audit.md`, and organization entries in `WORK.md` and `agentplan.md`.
- In separate cleanup commit `0d70e87`, consolidated duplicate loading/plate and recency CSS declarations, duplicate keyframes and a redundant reduced-motion rule. Normalized `app.css` shrank by 1,065 bytes.
- Readiness review after the organization commit found stale `from app import ...` paths for tenancy, auth, PC jobs and workout calendar in the relocated code/tests. Updated those imports in `app/database/postgres.py` and the affected tests. Local import-target scan and all 18 JavaScript tests pass.

## Verification so far
- All 18 JavaScript tests passed; all app JavaScript files passed `node --check`.
- A filesystem audit verified all Jinja `include`/`extends`, route template names and template static asset references.
- `git diff --check` passed.
- The CSS cleanup changes only repeated declarations; its normalized before/after size is 86,527/85,462 bytes. Re-run JavaScript tests and syntax after final edits.
- Python test launch via `uv run --offline python -m pytest -q --tb=short` is blocked by Windows Application Control (`Failed to spawn: python`, OS error 4551). uv created `.venv` (ignored) and built the editable package before the block.
- A wheel build attempt is blocked by the same policy while uv inspects `.venv/Scripts/python.exe`; wheel contents are not verified.

## Existing owner data impact review
- `origin/main` has migrations 1–15. This branch adds migration 16, which only creates `account_preferences`; it does not update, copy or delete workout rows.
- Startup maps the configured existing owner ID to the existing `gymtracker` schema. Additional IDs map to separate `gym_<uuid>` schemas.
- Deployment startup also creates/binds an `account_owner` row and changes database permissions/RLS through `secure_tenant()`. These are production database changes and require the documented database role privileges. The live schema version, grants, backup and host branch auto-deploy settings were not inspected.
- A branch push by itself does not execute application startup; GitHub Actions run tests. A hosting provider may create branch previews, and its project settings are not in the checkout.

## First-login split builder
- Added an optional split name and one-workout-day-per-line builder to onboarding. Blank fields preserve the current/starter split; valid custom input creates a new active split in the same transaction as first-login preferences.
- Existing split rows and day definitions remain stored when a custom split is activated. Rest days and exercise assignment continue through Program.
- Added regression coverage for blank-builder preservation, custom split activation and invalid partial input. Python execution remains blocked here, so these tests still need a permitted run.

## User-specific first-login preset
- Added deployment-configured, exact verified-email matching so one first-login account sees a prefilled split; the target email is not stored in the repository.
- The preset preselects the female diagram and the five requested workout labels. Rest slots follow workout days 2 and 5, creating a seven-slot rotation. The onboarding note prioritizes hip thrusts, leg press and RDL and tells her to assign exercises in Program; no exercise prescription or sets/reps were invented.
- Extended synthetic tests to check email matching, onboarding prefill, save behavior and the persisted rotation. JavaScript suite: 18/18 passed; JS syntax and `git diff --check` passed. Python execution remains blocked by Windows Application Control (OS error 4551).
- The deployed app still needs the four `ONBOARDING_SPLIT_*` settings and the code branch deployed before Serenity sees the preset. Neither was changed here; no push, deploy or live account/database mutation occurred.

## Remaining work
- Run Python tests, Python compile/lint and wheel-content checks in an environment where Python can start; these import corrections have not yet been runtime-tested.
- No unused assets, functions or dependencies were confirmed for deletion; the audit explains retained runtime/source files.
- Run Python tests, compile/lint and wheel inspection in a permitted environment; these import corrections have not been runtime-tested.
- Verify production schema version, backup/restore, database grants and branch deployment behavior before a production deployment.
- Mobile iPhone 14 visual acceptance, production DB permissions/backup, two-real-account behavior and Safari account switching remain unverified; do not use production workout data during local verification.
- Merge/deploy and live verification remain out of scope for this local continuation; nothing was pushed, merged or deployed.

## Next action
Run Python verification in a permitted environment. Before deployment, set the account-specific preset environment values and confirm Serenity's Supabase user ID is allowlisted; then verify iPhone onboarding and production schema/backup/permissions. No deployment or live account/database mutation has occurred.
