# Workout server workspace instructions

- Read `WORK.md` before every coding session and update it before starting and after completing work.
- Coordinated implementation with Codex: claim one task and one file area before editing, and avoid shared-file edits during another model's in-progress task.
- Use FastAPI, Jinja2, SQLite, and mobile-first static CSS; keep server-rendered HTML and limited JavaScript.
- Use explicit UTC storage, explicit local display timezone, foreign keys, transactions, and stable source/import IDs.
- Keep app code, configuration, database/data, media, migrations, import archives, and logs separated.
- Bind to loopback or a configured private interface. Keep Ollama loopback-only.
- Never commit database files, videos, secrets, real Notion exports, or private keys.
- Add or update tests for every data-writing endpoint and migration.
