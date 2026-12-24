# Code and asset audit

## Organization cleanup

- Moved Python modules into account, workout, program, analytics, database and integration packages; updated internal imports while keeping `app.main:app` as the entry point.
- Grouped Jinja templates and shared fragments by feature, and grouped Python/JavaScript tests by feature.
- Put male and female base art, source/region metadata and overlay templates under anatomy-specific folders. Female license remains beside the female assets. Updated package-data patterns and template/static references.
- Kept legacy static anatomy URLs as aliases to the reorganized files so old links continue to resolve.

## Deletion and consolidation review

- No CSS file, script, image, dependency or function was deleted. The existing `muscle-monochrome.css` is included for Overview; workout styles and tools are linked by their templates; shared and page scripts have explicit template references. All icon files are referenced by the manifest or notification flow. The male PNGs are retained as source files, separate from runtime WebP assets.
- Consolidated duplicate loading-veil and loading-plate CSS, repeated plate keyframes, repeated muscle-recency declarations and a redundant reduced-motion override. Their final effective values remain in the shared rules; the repeated responsive/calendar overrides were kept because they apply in different contexts.
- No dependency was added or removed. The current dependency list corresponds to the app's FastAPI/Jinja/form handling, HTTP client, PostgreSQL adapter/pool, and Windows timezone support.
- No database query or event listener was consolidated in this pass; those paths require the blocked Python suite and runtime profiling to establish behavior and request counts.
- Source asset byte sizes are unchanged. Template/script inclusion is unchanged, so this reorganization adds no browser requests. A browser timing comparison was unavailable.
- The CSS cleanup reduced normalized `app.css` from 86,527 to 85,462 bytes (1,065 bytes, about 1.2%).

## Verification limits

- All 18 JavaScript tests and JavaScript syntax checks passed after relocating tests.
- Template include/extends, route template names and static file references were checked against the filesystem.
- Python tests, Python lint/compile, package wheel inspection, iPhone layout and real-account behavior could not be re-run in this environment because Windows Application Control blocks the Python executable. The CI workflow remains configured to run Python tests with PostgreSQL and recursively discover JavaScript tests.
