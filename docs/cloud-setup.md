# Free cloud tracking with a PC coach

The default remains the private local SQLite app. `APP_MODE=cloud` enables
PostgreSQL and Supabase Auth; it refuses to start without required configuration.
The cloud app is single-user: only `OWNER_USER_ID` can read or change records.
Signing up for another Supabase account does not grant access.

## 1. Supabase

Use the existing project `lbtlofvhzhztqtegdhnn`, on the Free plan.

1. Under Authentication → Users, add your email/password user. Store the password
   privately. Copy its User UID into Render's `OWNER_USER_ID`.
2. Disable public signups in Supabase's Auth settings. There is no signup page in
   this app. Use Supabase's dashboard to manage/reset your user if needed.
3. Copy the **Session pooler** PostgreSQL URI from Connect. It supports IPv4;
   use the exact host and username Supabase gives you, not a guessed region.
   Replace the password placeholder privately, URL-encode special characters in
   the password, and add `?sslmode=require` (or `&sslmode=require` if it already
   has query parameters). Set it as Render's secret `DATABASE_URL`.
4. Set `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`. The publishable key is not a
   database password. No service-role key is needed.

The Python server connects to a private `gymtracker` schema. It creates numbered
migrations transactionally on startup. Tables have RLS enabled without browser
policies; the server's database role owns them and the server checks your Auth
identity. **Do not add this schema to the Supabase Data API's exposed schemas or
grant it to anon/authenticated roles.** The browser never receives database credentials.

## 2. Choose the initial data before deploying

If keeping existing history, transfer it **before the first successful cloud
startup**. Otherwise startup installs an empty copy of the approved split, and
the transfer tool will refuse to overwrite it.

The transfer utility is ready but no real history has been transferred:

```powershell
.\.venv\Scripts\python.exe -m app.cloud_transfer --source data/gymserver.sqlite3
```

This previews counts from a read-only snapshot, without contacting Supabase.
It excludes videos, their local paths, and transient PC jobs. Imported workout
history/provenance, exercise IDs, splits, sets, phases, and coaching history are
preserved. Existing PC videos remain in the original database/library.

For the actual cutover: back up the database with the existing backup script,
stop both dashboards from accepting writes, set `DATABASE_URL` privately in the
local process, then run the same command with `--apply`. The destination must be
empty. Writes are transactional; IDs and row counts are verified, and sequences
are advanced. The source file is never modified. Do not paste the URI into chat
or commit it. Do not run the apply step until the preview has been reviewed.

After cutover, log new workouts in the cloud app only. The old PC SQLite database
is a retained snapshot and video library, not a two-way sync replica. If cloud
setup fails, the untouched PC app remains available; once cloud workouts exist,
do not revert to separate local tracking without a data reconciliation plan.

## 3. Existing Render service

Keep the service on **Free**. Set these under Settings → Build & Deploy:

| Setting | Value |
|---|---|
| Branch | `main` |
| Root Directory | blank |
| Runtime | Python 3 |
| Build Command | `python -m pip install .` |
| Start Command | `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1` |
| Health Check Path | `/health` |
| Auto-Deploy | Off during setup; optionally enable after CI passes later |

This repository has no `requirements.txt`. Render's default command referring
to that file is incorrect here. Python 3.13 is selected by `.python-version`;
remove an incompatible `PYTHON_VERSION` override in Render, if present.

Set Environment values:

| Variable | Value |
|---|---|
| `APP_MODE` | `cloud` |
| `DATABASE_URL` | Secret session-pooler URI with TLS, from step 1 |
| `SUPABASE_URL` | `https://lbtlofvhzhztqtegdhnn.supabase.co` |
| `SUPABASE_PUBLISHABLE_KEY` | Your project's publishable key |
| `OWNER_USER_ID` | Your Supabase Auth user UUID |
| `DISPLAY_TIMEZONE` | `America/Toronto` |
| `APP_URL` | Optional: exact HTTPS origin; defaults to Render's `RENDER_EXTERNAL_URL` |

Leave `ALLOWED_CLIENT_IPS` unset in cloud mode; authentication replaces that
check. The Render hostname is included in trusted hosts automatically. Custom
domains require `APP_URL` to match the browser's origin.

`render.yaml` describes the same free service for Blueprint users. Adding this
file does **not** automatically update an existing manually created service.
Do not create a duplicate service or a Render Postgres database.

Once configuration and initial data are ready, manually deploy the latest commit.
Verify `/health`, unauthenticated redirects to login, owner login, a test workout,
history/progress, logout, and PC-off behavior. Never log real workouts in a cloud
SQLite instance: Render's local filesystem is temporary.

## 4. Quick return login on iPhone

The login form supports Apple's Password AutoFill. Save the **Render website's**
email/password login in Apple Passwords (not the Supabase dashboard login), then
select the saved login in Safari and approve with Face ID or the device passcode.
Enable AutoFill Passwords and Passkeys in iPhone Settings and select a password
provider if suggestions are missing. Safari controls the biometric prompt; this
app does not collect biometric information or enroll a separate passkey.

Secure session cookies persist for 30 days and are renewed when a Supabase token
refresh succeeds. Valid sessions skip the login page. Sign-out, cleared website
data, browser restrictions, or server-side session expiry can require another
login. Use Account → Sign out on shared devices. Actual Face ID behavior needs
verification on the user's iPhone after HTTPS deployment.

Reference: [Apple Password AutoFill](https://support.apple.com/en-ca/guide/iphone/iphf9219d8c9/ios).

## 5. Optional PC coaching

The worker makes outbound HTTPS requests to Render. It never exposes Ollama,
needs no database password, and cannot access general workout routes with its
worker token. Context is supplied per coaching job by the authenticated server.

Generate a long random `PC_WORKER_TOKEN` and store the same value privately in
Render and on the PC. Set local process variables `CLOUD_APP_URL`,
`PC_WORKER_TOKEN`, `OLLAMA_BASE_URL=http://127.0.0.1:11434`, and
`OLLAMA_MODEL=gym-coach:1`. Keep Ollama running with that model installed, then:

```powershell
.\.venv\Scripts\python.exe -m app.pc_worker
```

Keep that process running while coaching is wanted. Ctrl+C stops it. The worker
polls every 15 seconds, reports model readiness, and validates its cloud URL and
loopback Ollama address. Jobs expire rather than waiting forever. New coaching
requests are disabled when the worker is stale/offline; workouts, deterministic
weekly reviews and rules-based lift suggestions continue. No paid AI API is used.

## 6. Videos stay on the PC

Cloud video uploads, playback and mutation are blocked before upload processing.
Optionally set Render's `PC_DASHBOARD_URL` to the existing private Tailscale
dashboard URL. The cloud Videos page links to that local library. It requires an
awake PC, running local dashboard, and Tailscale on the phone. It is not a public
video proxy or automatic sync of new cloud set attachments. Existing video files
and local attachment records remain untouched. No Supabase Storage bucket is used.

## Free-plan boundaries and checks

Use one Free Render web service and Supabase Free only. Render may sleep and take
about a minute to wake. Supabase can pause an inactive project; usage quotas still
apply. The PC worker's legitimate polling consumes Render instance hours while
active. Do not add paid instances, paid disks, or paid AI providers. Phone internet
is required; offline phone tracking/sync is not implemented.

Run `python -m pytest -q` for local regression tests. GitHub CI additionally runs
against disposable PostgreSQL 17 via `TEST_POSTGRES_URL`. Integration tests refuse
remote hosts before resetting their private test schema. No production credentials
are used by CI.

References: [Render free limits](https://render.com/docs/free),
[Supabase connections](https://supabase.com/docs/guides/database/connecting-to-postgres),
[Supabase pricing](https://supabase.com/pricing).
