# Saved splits

The Program page links to the saved-split library. Creating and duplicating a split leaves it inactive until explicitly activated. A cycle contains workout and rest slots. Empty workout days remain workouts and can be logged without assigned exercises.

## Calendar and history

Activation takes effect for new plans immediately. The selected cycle starts tomorrow in the requesting account's local time. Previously scheduled dates remain stored with their original day references. Existing sessions retain their day, name and exercise assignments, including sessions still in progress. Reactivating a split starts a fresh rotation tomorrow. Saving changes to an active cycle follows the same rule. Renaming alone leaves the schedule intact.

Edits create new day revisions. Retired days use negative day orders and archived calendar entries use negative positions. Live queries select positive values. This uses the existing schema and retains the old rows for session and calendar references. Split edits and activation run in a single transaction. The existing account-specific database schema and exercise library provide isolation.

## Verification

Run the Python and JavaScript suites as described in the repository. The optional mobile browser test requires a disposable local preview, Chrome, and DISPOSABLE_PREVIEW=1. It uses a 390 by 844 viewport and checks overflow, mouse and touch reordering, and saving. PostgreSQL isolation tests require a disposable local TEST_POSTGRES_URL.
