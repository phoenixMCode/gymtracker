# Repository structure

The app keeps its ASGI entry point at `app.main:app`. Internal Python modules, tests and anatomy resources are grouped by responsibility. Public routes and existing static URLs remain supported.

| Location | Contents |
| --- | --- |
| `app/main.py` | FastAPI routes, middleware and application startup |
| `app/accounts/` | Authentication, account configuration, tenancy and saved preferences |
| `app/workouts/` | Workout sessions, set logging and calendar scheduling |
| `app/programs/` | Program templates, split planning, phases and muscle catalog |
| `app/analytics/` | Progress summaries, charts, recency and workout analytics |
| `app/database/` | Database connections, schema migrations, PostgreSQL adapter and transfer utility |
| `app/integrations/` | Coaching, model clients, Notion import, video and PC worker integrations |
| `app/templates/` | Jinja pages and shared page fragments |
| `app/templates/anatomy/{male,female}/` | Inline SVG overlay templates |
| `app/static/` | App CSS, JavaScript, icons and web manifest |
| `app/static/anatomy/{male,female}/` | Base artwork, region metadata, source notes and licenses |
| `tests/{accounts,workouts,programs,analytics,database,integrations,app}/` | Feature-grouped Python and JavaScript tests; shared fixtures remain in `tests/conftest.py` |
| `docs/` | Operations, account, anatomy and repository guides |
| `.github/workflows/` | CI configuration |

Keep local databases, real workout data, credentials, test output and generated builds out of the repository. Put future maintenance commands under `scripts/` and reusable synthetic files under `tests/fixtures/`; neither directory currently contains tracked files. Python modules moved into packages should be imported from their new package path. Jinja templates and static resources are bundled by the patterns in `pyproject.toml`.
