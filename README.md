# Private workout server

Local, single-user workout dashboard specified in `Workout_Server_Plan.md`.

Cloud tracking setup (Vercel + Supabase, optional PC coaching, PC-only videos):
see [docs/cloud-setup.md](docs/cloud-setup.md). Local mode stays the default.

## Development

Python 3.12 is required.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/health` and the dashboard at `/`.

## Test

```powershell
python -m pytest
```

## Tailscale startup

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-TailscaleDashboard.ps1 -PhoneIP 100.74.51.19
```

Verify `/health` through the laptop Tailscale address on iPhone. The launcher binds only to the Tailscale address and allowlists the phone/laptop addresses. Keep Ollama loopback-only.

## Backup and restore

```powershell
.\scripts\Backup-WorkoutServer.ps1 -Destination D:\GymBackups
.\scripts\Restore-WorkoutServer.ps1 -BackupRoot D:\GymBackups\gymserver-<timestamp>
```

Run restore only while the app is stopped.

## Automatic startup

Install hidden startup for the current Windows user and start it now:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\Install-DashboardStartup.ps1 -PhoneIP 100.74.51.19
```

The dashboard starts at Windows sign-in. A background supervisor retries every 15 seconds if Tailscale is not ready or the server exits. Logs are in `logs/startup.log`. Keep this project at its installed path. Re-running the installer updates the startup entry; the supervisor prevents duplicate instances.

To disable future automatic starts, remove `GymServer.vbs` from the folder opened by `shell:startup`. This does not stop the currently running server. The PC must be awake and the user signed in; this does not install a pre-login Windows service.

## Reboot

1. Confirm Tailscale is running and signed in.
2. Sign into Windows; the installed startup entry starts the dashboard automatically.
3. Verify `/health` on the laptop and iPhone.
4. Verify the iPhone fails to reach the app with Tailscale disabled.

## Historical imports

CSV/Notion historical imports are deferred until a real export and field mapping are available.

## Coordination

Before implementation work, read and update `WORK.md`. It records task ownership and handoffs for simultaneous Copilot/Codex development.

## Dashboard features

- Workout stays in the center of the navigation. Choose a split day before logging.
- Progress: choose an exercise, then expand chart options for estimated 1RM, load, reps, working sets or volume; change date range and lb/kg units.
- Overview: recent training stats, 14-day muscle coverage, and a weekly review generated on the first visit each week. Reviews use logged sets and refresh when their source records change; they do not send notifications or change your program. Missing muscle tags are flagged in coverage gaps.
- Attach a video from a logged set in the workout or History. Videos requires a set selection and retains attachment details if that workout is later deleted.
- Coach suggestions have readable Save/Dismiss actions. Saving records the suggestion for reference; it does not apply program changes.


- Extra exercises: inside a workout, expand Add an extra exercise, search the library and choose Add to this workout. These additions remain with that session only.
- Muscle coverage now separates primary-target sets from supporting/stabilizing sets. Specific muscles and their roles can be reviewed or edited in Program. Unnamed imported placeholders remain flagged until identified; archived exercises retain their past records.

# Repository map

See [docs/repository-structure.md](docs/repository-structure.md) for the module, test and asset locations.
