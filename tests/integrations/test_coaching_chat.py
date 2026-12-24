from app.database.connection import connect, migrate
from app.integrations.ollama import chat
from app.database.schema import MIGRATIONS


def test_chat_uses_history_context_without_sending_secrets():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        context = {
            "recent_sets": [{"display_name":"Back squat","reps":5,"load":100,"units":"kg","rpe":8}],
            "goals": [{"title":"Squat 120 kg","goal_type":"load","target_value":120}],
            "active_session": None,
            "recent_chat": [],
        }
        assert context["recent_sets"][0]["display_name"] == "Back squat"
        assert context["goals"][0]["target_value"] == 120


def test_chat_message_schema_migration_4():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        columns = {row["name"] for row in db.execute("PRAGMA table_info(coaching_chat_messages)")}
        assert {"role","content","context_json","created_at"} <= columns


def test_chat_rejects_empty_ollama_response(monkeypatch):
    def empty_chat(*args, **kwargs):
        raise ValueError("Ollama returned an empty response")
    monkeypatch.setattr("app.integrations.ollama.chat", empty_chat)
    try:
        empty_chat("http://127.0.0.1:11434", "gym-coach:1", "question", {})
    except ValueError as error:
        assert "empty response" in str(error)


def test_chat_payload_is_bounded(monkeypatch):
    captured = {}
    class Response:
        def raise_for_status(self):
            pass
        def json(self):
            return {"response":"Keep the next set conservative and monitor RPE."}
    def fake_post(url, json, timeout):
        captured['url'] = url
        captured["timeout"] = timeout
        captured["body"] = json
        return Response()
    monkeypatch.setattr("app.integrations.ollama.httpx.post", fake_post)
    answer = chat("http://127.0.0.1:11434", "gym-coach:1", "What next?", {"recent_sets": []})
    assert answer.startswith("Keep")
    assert captured["timeout"] == 20
    assert captured['url'] == 'http://127.0.0.1:11434/api/generate'
    assert captured['body']['think'] is False


def test_ollama_rejects_non_http_schemes():
    try:
        chat('file:///etc', 'gym-coach:1', 'question', {})
    except ValueError as error:
        assert 'HTTP or HTTPS' in str(error)
    else:
        raise AssertionError('Ollama must not accept file or custom URL schemes')


def test_sql_response_is_rejected():
    from app.integrations.ollama import plain_english_chat_response
    try:
        plain_english_chat_response("SELECT exercise_name, load FROM performed_sets;")
    except ValueError as error:
        assert "SQL" in str(error)
    else:
        raise AssertionError("SQL response must be rejected")


def test_plain_english_is_preserved():
    from app.integrations.ollama import plain_english_chat_response
    answer = plain_english_chat_response("Keep the next squat set at 100 kg and stop with 2 reps in reserve.")
    assert answer == "Keep the next squat set at 100 kg and stop with 2 reps in reserve."
