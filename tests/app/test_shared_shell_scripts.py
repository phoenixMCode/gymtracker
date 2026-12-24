from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "app" / "templates"
ENTRY_POINTS = ("shared/layout.html", "programs/program.html", "workouts/today.html", "workouts/workout_picker.html")
EXPECTED_SCRIPTS = (
    "units.js",
    "charts.js",
    "pointer-drag.js",
    "split.js",
    "workout.js",
    "calendar.js",
    "coaching-chat.js",
    "program.js",
)


def test_all_shell_entry_points_include_shared_scripts_once_in_order():
    for name in ENTRY_POINTS:
        template = (TEMPLATES / name).read_text(encoding="utf-8")
        assert template.count("{% include 'shared/app_shell_scripts.html' %}") == 1
        assert '<script src="/static/' not in template

    shared = (TEMPLATES / "shared/app_shell_scripts.html").read_text(encoding="utf-8")
    positions = [shared.index(f"/static/{script}?") for script in EXPECTED_SCRIPTS]
    assert positions == sorted(positions)
    assert sum(shared.count(f"/static/{script}?") for script in EXPECTED_SCRIPTS) == len(EXPECTED_SCRIPTS)
