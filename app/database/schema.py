"""Versioned SQLite migrations."""

MIGRATIONS = {1: ('CREATE TABLE exercises (id INTEGER PRIMARY KEY, stable_id TEXT NOT NULL UNIQUE, display_name TEXT NOT '
     "NULL, equipment TEXT, load_increment REAL NOT NULL DEFAULT 2.5, units TEXT NOT NULL DEFAULT 'kg', "
     "tracking_mode TEXT NOT NULL DEFAULT 'weighted', created_at TEXT NOT NULL DEFAULT "
     "(strftime('%Y-%m-%dT%H:%M:%fZ','now')))",
     'CREATE TABLE exercise_aliases (id INTEGER PRIMARY KEY, exercise_id INTEGER NOT NULL REFERENCES '
     'exercises(id) ON DELETE CASCADE, historical_name TEXT NOT NULL, source_key TEXT, UNIQUE(exercise_id, '
     'historical_name))',
     'CREATE TABLE split_templates (id INTEGER PRIMARY KEY, name TEXT NOT NULL, is_active INTEGER NOT NULL '
     'DEFAULT 0 CHECK(is_active IN (0,1)), effective_at TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT '
     "(strftime('%Y-%m-%dT%H:%M:%fZ','now')))",
     'CREATE TABLE split_days (id INTEGER PRIMARY KEY, split_id INTEGER NOT NULL REFERENCES '
     'split_templates(id) ON DELETE CASCADE, day_name TEXT NOT NULL, day_order INTEGER NOT NULL, phase_kind '
     "TEXT NOT NULL DEFAULT 'normal', UNIQUE(split_id, day_order))",
     'CREATE TABLE template_exercises (id INTEGER PRIMARY KEY, split_day_id INTEGER NOT NULL REFERENCES '
     'split_days(id) ON DELETE CASCADE, exercise_id INTEGER NOT NULL REFERENCES exercises(id), '
     'exercise_order INTEGER NOT NULL, target_sets INTEGER NOT NULL DEFAULT 3 CHECK(target_sets >= 1), '
     'target_reps_min INTEGER NOT NULL DEFAULT 1, target_reps_max INTEGER NOT NULL DEFAULT 1, tempo TEXT, '
     'rest_seconds INTEGER, effort_target TEXT, UNIQUE(split_day_id, exercise_order))',
     'CREATE TABLE sessions (id INTEGER PRIMARY KEY, stable_id TEXT NOT NULL UNIQUE, name TEXT NOT NULL, '
     "split_day_id INTEGER REFERENCES split_days(id), status TEXT NOT NULL DEFAULT 'in_progress' "
     "CHECK(status IN ('in_progress','completed','cancelled')), planned_at TEXT NOT NULL, started_at TEXT "
     "NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')), completed_at TEXT, notes TEXT)",
     'CREATE TABLE performed_sets (id INTEGER PRIMARY KEY, stable_id TEXT NOT NULL UNIQUE, session_id '
     'INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, exercise_id INTEGER NOT NULL REFERENCES '
     "exercises(id), set_order INTEGER NOT NULL, set_kind TEXT NOT NULL DEFAULT 'work' CHECK(set_kind IN "
     "('warmup','work','drop','failure')) , reps REAL NOT NULL CHECK(reps >= 0), load REAL CHECK(load >= 0), "
     'units TEXT NOT NULL, rpe REAL CHECK(rpe BETWEEN 1 AND 10), is_timed INTEGER NOT NULL DEFAULT 0 '
     'CHECK(is_timed IN (0,1)), duration_seconds REAL CHECK(duration_seconds >= 0), idempotency_key TEXT NOT '
     "NULL, completed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')), deleted_at TEXT, "
     'UNIQUE(session_id, idempotency_key))',
     'CREATE INDEX idx_performed_sets_session ON performed_sets(session_id, set_order)',
     'CREATE INDEX idx_performed_sets_exercise ON performed_sets(exercise_id, completed_at)',
     'CREATE TABLE goals (id INTEGER PRIMARY KEY, title TEXT NOT NULL, goal_type TEXT NOT NULL, target TEXT, '
     'starts_at TEXT NOT NULL, review_at TEXT, active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)), '
     "created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))",
     'CREATE TABLE philosophies (id INTEGER PRIMARY KEY, name TEXT NOT NULL, version INTEGER NOT NULL, '
     "method TEXT NOT NULL CHECK(method IN ('hypertrophy','powerlifting','triphasic')), rules_json TEXT NOT "
     'NULL, examples TEXT, effective_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1 CHECK(active IN '
     '(0,1)), UNIQUE(name, version))',
     'CREATE TABLE coaching_proposals (id INTEGER PRIMARY KEY, stable_id TEXT NOT NULL UNIQUE, '
     'context_snapshot TEXT NOT NULL, rationale TEXT NOT NULL, change_json TEXT NOT NULL, validation_state '
     "TEXT NOT NULL DEFAULT 'pending' CHECK(validation_state IN "
     "('pending','valid','invalid','accepted','declined','edited')), created_at TEXT NOT NULL DEFAULT "
     "(strftime('%Y-%m-%dT%H:%M:%fZ','now')), resolved_at TEXT, resolved_json TEXT)",
     'CREATE TABLE videos (id INTEGER PRIMARY KEY, stable_id TEXT NOT NULL UNIQUE, local_path TEXT NOT NULL, '
     'original_name TEXT, format TEXT, size_bytes INTEGER CHECK(size_bytes >= 0), created_at TEXT NOT NULL '
     "DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')), session_id INTEGER REFERENCES sessions(id) ON DELETE "
     'SET NULL, set_id INTEGER REFERENCES performed_sets(id) ON DELETE SET NULL, deleted_at TEXT)',
     'CREATE TABLE imports (id INTEGER PRIMARY KEY, source_record_key TEXT NOT NULL UNIQUE, batch_id TEXT '
     'NOT NULL, record_type TEXT NOT NULL, original_json TEXT NOT NULL, normalized_json TEXT, unresolved '
     "TEXT, imported_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))"),
 2: ('CREATE TABLE body_weight_entries (id INTEGER PRIMARY KEY, weight REAL NOT NULL CHECK(weight > 0), '
     "units TEXT NOT NULL DEFAULT 'kg', measured_at TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT "
     "(strftime('%Y-%m-%dT%H:%M:%fZ','now')))",
     'CREATE INDEX idx_body_weight_measured_at ON body_weight_entries(measured_at)'),
 3: ('CREATE TABLE set_effort (performed_set_id INTEGER PRIMARY KEY REFERENCES performed_sets(id) ON DELETE '
     'CASCADE, rpe REAL CHECK(rpe BETWEEN 1 AND 10), rir REAL CHECK(rir BETWEEN 0 AND 10), updated_at TEXT '
     "NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))",
     'CREATE TABLE exercise_substitutions (id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES '
     'sessions(id) ON DELETE CASCADE, original_exercise_id INTEGER NOT NULL REFERENCES exercises(id), '
     'substitute_exercise_id INTEGER NOT NULL REFERENCES exercises(id), created_at TEXT NOT NULL DEFAULT '
     "(strftime('%Y-%m-%dT%H:%M:%fZ','now')), UNIQUE(session_id, original_exercise_id))",
     'CREATE TABLE goal_entries (id INTEGER PRIMARY KEY, title TEXT NOT NULL, goal_type TEXT NOT NULL, '
     'target_value REAL NOT NULL, units TEXT, exercise_id INTEGER REFERENCES exercises(id), starts_at TEXT '
     'NOT NULL, target_at TEXT, active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)), created_at TEXT '
     "NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))",
     'CREATE TABLE session_totals (session_id INTEGER PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE, '
     'set_count INTEGER NOT NULL DEFAULT 0, work_set_count INTEGER NOT NULL DEFAULT 0, total_reps REAL NOT '
     'NULL DEFAULT 0, total_volume REAL NOT NULL DEFAULT 0, duration_seconds INTEGER, updated_at TEXT NOT '
     "NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))",
     'CREATE INDEX idx_session_totals_updated ON session_totals(updated_at)'),
 4: ('CREATE TABLE coaching_chat_messages (id INTEGER PRIMARY KEY, role TEXT NOT NULL CHECK(role IN '
     "('user','assistant','system')), content TEXT NOT NULL, context_json TEXT, created_at TEXT NOT NULL "
     "DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))",
     'CREATE INDEX idx_coaching_chat_created ON coaching_chat_messages(created_at)')}

MIGRATIONS[5] = (
    "ALTER TABLE exercises ADD COLUMN source_page TEXT",
    "ALTER TABLE exercises ADD COLUMN source_label TEXT NOT NULL DEFAULT ''",
    "CREATE UNIQUE INDEX exercise_source_page ON exercises(source_page) WHERE source_page IS NOT NULL",
    "CREATE TABLE muscle_groups (id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, kind TEXT NOT NULL CHECK(kind IN ('group','focus')), UNIQUE(name,kind))",
    "CREATE TABLE exercise_muscles (exercise_id INTEGER NOT NULL REFERENCES exercises(id) ON DELETE CASCADE, muscle_id INTEGER NOT NULL REFERENCES muscle_groups(id), PRIMARY KEY(exercise_id,muscle_id))",
    "CREATE TABLE notion_batches (id TEXT PRIMARY KEY, filename TEXT NOT NULL, imported_at TEXT NOT NULL, metadata TEXT NOT NULL)",
    "CREATE TABLE notion_sources (id TEXT PRIMARY KEY, title TEXT NOT NULL, raw_json TEXT NOT NULL)",
    "CREATE TABLE notion_pages (id TEXT PRIMARY KEY, title TEXT NOT NULL, raw_json TEXT NOT NULL)",
    """CREATE TABLE notion_records (source_key TEXT PRIMARY KEY, batch_id TEXT NOT NULL REFERENCES notion_batches(id),
        source_id TEXT NOT NULL REFERENCES notion_sources(id), raw_json TEXT NOT NULL,
        normalized_json TEXT NOT NULL DEFAULT '{}', review_reason TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE notion_history (source_key TEXT PRIMARY KEY REFERENCES notion_records(source_key),
        exercise_id INTEGER NOT NULL REFERENCES exercises(id), recorded_at TEXT, reps INTEGER, load REAL,
        units TEXT NOT NULL, original_reps TEXT, original_load TEXT, review_reason TEXT NOT NULL DEFAULT '')""",
    "CREATE INDEX notion_history_exercise_date ON notion_history(exercise_id,recorded_at)",
)

MIGRATIONS[6] = (
    """CREATE TABLE exercise_merge_archive (old_id INTEGER PRIMARY KEY,
        canonical_id INTEGER NOT NULL REFERENCES exercises(id), original_json TEXT NOT NULL,
        merged_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))""",
    """CREATE TABLE exercise_source_pages (source_page TEXT PRIMARY KEY,
        exercise_id INTEGER NOT NULL REFERENCES exercises(id), source_label TEXT NOT NULL DEFAULT '')""",
    "INSERT INTO exercise_source_pages SELECT source_page,id,source_label FROM exercises WHERE source_page IS NOT NULL",
)

MIGRATIONS[7] = (
    """CREATE TABLE training_phases (id INTEGER PRIMARY KEY, name TEXT NOT NULL,
        kind TEXT NOT NULL, starts_on TEXT NOT NULL, ends_on TEXT NOT NULL,
        review_on TEXT NOT NULL, tempo TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
        CHECK(ends_on>=starts_on))""",
    "ALTER TABLE sessions ADD COLUMN workout_date TEXT",
    "ALTER TABLE sessions ADD COLUMN phase_id INTEGER REFERENCES training_phases(id)",
    "ALTER TABLE sessions ADD COLUMN phase_snapshot TEXT",
    "ALTER TABLE sessions ADD COLUMN date_timezone TEXT",
)

MIGRATIONS[8] = (
    """CREATE TABLE template_exercises_new (id INTEGER PRIMARY KEY, split_day_id INTEGER NOT NULL REFERENCES split_days(id) ON DELETE CASCADE,
        exercise_id INTEGER NOT NULL REFERENCES exercises(id), exercise_order INTEGER NOT NULL,
        target_sets INTEGER CHECK(target_sets>=1), target_reps_min INTEGER CHECK(target_reps_min>=1),
        target_reps_max INTEGER CHECK(target_reps_max>=target_reps_min), tempo TEXT, rest_seconds INTEGER, effort_target TEXT,
        classification TEXT NOT NULL DEFAULT '', fixed_sets INTEGER CHECK(fixed_sets>=1),
        label TEXT NOT NULL DEFAULT '', UNIQUE(split_day_id,exercise_order))""",
    "INSERT INTO template_exercises_new(id,split_day_id,exercise_id,exercise_order,target_sets,target_reps_min,target_reps_max,tempo,rest_seconds,effort_target) SELECT * FROM template_exercises",
    "DROP TABLE template_exercises",
    "ALTER TABLE template_exercises_new RENAME TO template_exercises",
    "CREATE TABLE program_baselines (key TEXT PRIMARY KEY, split_id INTEGER REFERENCES split_templates(id), rules_json TEXT NOT NULL, installed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))",
    "CREATE TABLE exercise_details (exercise_id INTEGER PRIMARY KEY REFERENCES exercises(id), movement TEXT NOT NULL, primary_muscles TEXT NOT NULL, secondary_muscles TEXT NOT NULL, tracking TEXT NOT NULL)",
)

MIGRATIONS[9] = (
    "CREATE TABLE weekly_reviews (week_start TEXT PRIMARY KEY, as_of TEXT NOT NULL, source_hash TEXT NOT NULL, content_json TEXT NOT NULL)",
    "ALTER TABLE videos ADD COLUMN set_snapshot TEXT",
)

MIGRATIONS[10] = (
    "ALTER TABLE exercises ADD COLUMN archived_at TEXT",
    "CREATE TABLE session_exercises (session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, exercise_id INTEGER NOT NULL REFERENCES exercises(id), added_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')), PRIMARY KEY(session_id,exercise_id))",
    "CREATE TABLE exercise_tag_reviews (exercise_id INTEGER PRIMARY KEY REFERENCES exercises(id), status TEXT NOT NULL, notes TEXT NOT NULL, sources_json TEXT NOT NULL DEFAULT '[]', reviewed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))",
)

MIGRATIONS[11] = (
    "CREATE TABLE pc_worker (name TEXT PRIMARY KEY, last_seen REAL NOT NULL, ready INTEGER NOT NULL CHECK(ready IN (0,1)))",
    "CREATE TABLE coaching_jobs (id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('chat','proposal')), context_json TEXT NOT NULL, question TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('queued','running','succeeded','failed')), created_at REAL NOT NULL, deadline REAL NOT NULL, lease TEXT, error TEXT)",
    "CREATE INDEX coaching_jobs_pending ON coaching_jobs(state,created_at)",
)

MIGRATIONS[12] = (
    "CREATE TABLE training_calendar_state (split_id INTEGER PRIMARY KEY REFERENCES split_templates(id) ON DELETE CASCADE, next_position INTEGER NOT NULL, next_sequence_index INTEGER NOT NULL, next_date TEXT NOT NULL)",
    "CREATE TABLE training_calendar_entries (split_id INTEGER NOT NULL REFERENCES split_templates(id) ON DELETE CASCADE, position INTEGER NOT NULL, sequence_index INTEGER NOT NULL, planned_date TEXT NOT NULL, split_day_id INTEGER NOT NULL REFERENCES split_days(id) ON DELETE CASCADE, PRIMARY KEY(split_id,position))",
    "CREATE INDEX training_calendar_date ON training_calendar_entries(split_id,planned_date)",
)

MIGRATIONS[13] = (
    "CREATE TABLE training_calendar_patterns (split_id INTEGER PRIMARY KEY REFERENCES split_templates(id) ON DELETE CASCADE, pattern_json TEXT NOT NULL)",
)

MIGRATIONS[14] = (
    "CREATE TABLE session_exercise_completions (session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, exercise_id INTEGER NOT NULL REFERENCES exercises(id), completed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')), PRIMARY KEY(session_id,exercise_id))",
)

MIGRATIONS[15] = (
    "CREATE TABLE cardio_entries (id INTEGER PRIMARY KEY, stable_id TEXT NOT NULL UNIQUE, cardio_date TEXT NOT NULL, minutes INTEGER NOT NULL CHECK(minutes BETWEEN 1 AND 1440), activity TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))) ",
)

MIGRATIONS[16] = (
    "CREATE TABLE account_preferences (singleton INTEGER PRIMARY KEY CHECK(singleton=1), diagram_model TEXT NOT NULL CHECK(diagram_model IN ('male','female')), display_units TEXT NOT NULL CHECK(display_units IN ('lb','kg')), completed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))",
)
