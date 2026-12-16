# Account layout and cloud performance

## Goal and constraints
Fix the large gap below Account on iPhone and improve warm navigation on the
existing free Render/Supabase deployment. Keep owner-only authentication, CSRF,
private HTML no-store, local SQLite support, and existing history unchanged.
Read WORK.md before editing; record claims and release them after validation.
No paid resources, region migration, data deletion, or keep-awake traffic.

## Findings
- nav.html wraps Account in `.shell`, whose bottom padding reserves 7rem plus
  the safe area for bottom navigation. A second shell wraps main content.
  Use a separate compact account toolbar; reserve bottom space only on main.
- Every PostgreSQL connection currently performs TCP/TLS/authentication plus
  two SET commands, then closes. Reuse a small bounded psycopg pool in the app
  lifespan, with rollback on return and broken-connection handling.
- Every protected request validates the owner with Supabase. Keep validation,
  but reuse an HTTPX client to avoid repeated TCP/TLS setup.
- Render is Oregon; Supabase is us-east-1. Each serial query crosses regions.
  Reduce repeated queries first. Moving regions is a separate infrastructure
  decision, not authorized by this plan.
- Overview repeats phase_context for every split day. Compute it once.
- Free Render cold starts remain; distinguish them from warm page timings.

## Implementation and validation
1. Compact right-aligned Account toolbar, 44px touch target, no extra bottom pad.
2. Lifecycle-managed auth HTTP client and PostgreSQL pool (1 idle, max 4).
   Do not cache authorization results or bypass token/owner validation.
3. Remove repeated phase reads; add Server-Timing for auth and app processing.
4. Run all existing tests and focused pooling/auth lifecycle checks. Exercise
   rollback and connection reuse with disposable PostgreSQL if available.
5. Inspect mobile layout at 390px and 320px. Check Account, headers and bottom nav.
6. Deploy tested commit to existing service; auto-deploy is off. Verify terminal
   live status, /health, login redirect, and compare warm timings. Do not claim
   authenticated performance gains without measured owner-session requests.

## Deployment context
Repository: phoenixMCode/gymtracker, main.
Render workspace: tea-dcgo59gn74is73feknv0 (confirmed by user).
Render service: srv-dcgo6hbncjis739fnbag.
Supabase project: lbtlofvhzhztqtegdhnn; private gymtracker schema.
App: https://gymtracker-pgoo.onrender.com
Secrets are already saved in Render; never print or commit them.
The local dashboard was paused at cutover. Do not resume local workout logging.

## Follow-up if still slow
Use Server-Timing and query counts for Overview, Workout, Progress and Program.
Profile remaining N+1 queries and repeated training_snapshot calls; batch reads
without changing weekly-review as-of semantics. Consider versioned static assets
and compression only after measuring payloads. Never cache private pages publicly.
Record measured before/after results and unresolved checks below.

## Status
Implemented compact Account toolbar, lifecycle-managed HTTPX transport reuse,
bounded PostgreSQL connection pool, one phase lookup per Overview, and
Server-Timing (auth/app/total milliseconds). Authorization still checks Supabase
on every protected request; no private response cache added.

Local validation: 92 passed, 3 PostgreSQL integration tests skipped because no
disposable PostgreSQL URL is configured. Added pool rollback/transport reuse
tests and a real PostgreSQL reuse/rollback test for CI. CI must pass before
deployment. Mobile visual acceptance and authenticated before/after timings
remain pending. No performance improvement percentage measured yet.

2026-12-16 follow-up: removed the 7rem bottom-navigation reserve from the
Account shell and added a compact-toolbar/Server-Timing regression assertion.

2026-12-16 latency follow-up: identified and fixed repeated Overview/Progress
query fan-out. Exercise history now batches all performed sets into one read;
Overview reuses one logged-set snapshot for training snapshot, featured chart
and weekly review instead of rebuilding it repeatedly. Added private browser
DOM caching and touch/pointer prefetch for primary tabs. Supabase owner
validation still runs once per protected server request. JavaScript syntax and
Python compilation pass. Full pytest is blocked locally by Windows Application
Control blocking the psycopg binary DLL; authenticated live measurements are
still required before claiming speed improvement.
