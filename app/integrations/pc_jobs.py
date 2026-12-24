"""Bounded coaching jobs. Only the PC runs inference; tracking never waits for it."""
import json
import secrets
import time

from app.database.connection import transaction
from app.integrations.ollama import plain_english_chat_response, validate_proposal


def online(db):
    row = db.execute("SELECT last_seen,ready FROM pc_worker WHERE name='coach'").fetchone()
    return bool(row and row['ready'] and row['last_seen'] > time.time() - 90)


def expire(db):
    db.execute("UPDATE coaching_jobs SET state='failed',error='PC did not respond. Try again when it is online.' WHERE state IN ('queued','running') AND deadline<?", (time.time(),))


def enqueue(db, kind, context, question=''):
    with transaction(db):
        expire(db)
        if not online(db):
            raise ValueError('PC coach is offline. Workout tracking is still available.')
        if db.execute("SELECT 1 FROM coaching_jobs WHERE state IN ('queued','running')").fetchone():
            raise ValueError('The PC coach is answering a request. Please wait for it to finish.')
        job_id = secrets.token_urlsafe(24)
        now = time.time()
        db.execute("INSERT INTO coaching_jobs(id,kind,context_json,question,state,created_at,deadline) VALUES(?,?,?,?,'queued',?,?)",
                   (job_id, kind, json.dumps(context), question, now, now + 90))
        if kind == 'chat':
            db.execute('INSERT INTO coaching_chat_messages(role,content,context_json) VALUES(?,?,?)',
                       ('user', question, json.dumps(context)))
        return job_id


def poll(db, ready):
    with transaction(db):
        expire(db)
        now = time.time()
        db.execute("INSERT INTO pc_worker(name,last_seen,ready) VALUES('coach',?,?) ON CONFLICT(name) DO UPDATE SET last_seen=excluded.last_seen,ready=excluded.ready", (now, int(ready)))
        if not ready:
            return None
        job = db.execute("SELECT * FROM coaching_jobs WHERE state='queued' ORDER BY created_at LIMIT 1").fetchone()
        if not job:
            return None
        lease = secrets.token_urlsafe(24)
        db.execute("UPDATE coaching_jobs SET state='running',lease=?,deadline=? WHERE id=?", (lease, now + 90, job['id']))
        return {'id': job['id'], 'lease': lease, 'kind': job['kind'],
                'question': job['question'], 'context': json.loads(job['context_json'])}


def finish(db, job_id, lease, result, failed=False):
    with transaction(db):
        expire(db)
        job = db.execute('SELECT * FROM coaching_jobs WHERE id=?', (job_id,)).fetchone()
        if not job or not job['lease'] or not secrets.compare_digest(job['lease'], lease):
            raise ValueError('Unknown job or lease')
        if job['state'] == 'succeeded':
            return  # A retried result must not create duplicate messages/proposals.
        if job['state'] != 'running':
            raise ValueError('Job is no longer running')
        context = json.loads(job['context_json'])
        if failed:
            db.execute("UPDATE coaching_jobs SET state='failed',error='PC coaching failed. Check Ollama on your PC and try again.' WHERE id=?", (job_id,))
            return
        if job['kind'] == 'chat':
            if not isinstance(result, str) or len(result) > 8000:
                raise ValueError('Invalid coaching response')
            answer = plain_english_chat_response(result)
            db.execute('INSERT INTO coaching_chat_messages(role,content,context_json) VALUES(?,?,?)',
                       ('assistant', answer, job['context_json']))
        else:
            if not isinstance(result, dict):
                raise ValueError('Invalid proposal')
            result = validate_proposal(result, context)
            db.execute("INSERT INTO coaching_proposals(stable_id,context_snapshot,rationale,change_json,validation_state) VALUES(?,?,?,?,'valid')",
                       (job_id, job['context_json'], result['reasoning'], json.dumps(result)))
        db.execute("UPDATE coaching_jobs SET state='succeeded' WHERE id=?", (job_id,))


def status(db):
    with transaction(db):
        expire(db)
    jobs = db.execute("SELECT kind,state,error FROM coaching_jobs ORDER BY created_at DESC LIMIT 1").fetchall()
    return {'online': online(db), 'pending': bool(jobs and jobs[0]['state'] in {'queued','running'}),
            'error': jobs[0]['error'] if jobs and jobs[0]['state'] == 'failed' else None}
