"""Calendar-based phases; immutable session snapshots preserve training context."""
import json
import os
from contextvars import ContextVar
from datetime import UTC, date, datetime
from urllib.parse import unquote
from zoneinfo import ZoneInfo

KINDS = ('eccentric','isometric','concentric','hypertrophy','strength','peaking','power','deload','custom')

# App defaults: (sets, minimum reps, maximum reps), by movement role.
# Fixed set counts always take precedence. Custom phases retain manual targets.
PHASE_TARGETS = {
    'hypertrophy': {'compound': (3, 6, 10), 'accessory': (3, 10, 15), 'explosive': (3, 2, 3)},
    'strength': {'compound': (4, 3, 5), 'accessory': (3, 8, 12), 'explosive': (3, 2, 3)},
    'peaking': {'compound': (3, 1, 3), 'accessory': (2, 8, 12), 'explosive': (3, 1, 2)},
    'power': {'compound': (3, 3, 5), 'accessory': (2, 8, 12), 'explosive': (4, 2, 3)},
    'deload': {'compound': (2, 5, 6), 'accessory': (1, 8, 10), 'explosive': (2, 2, 3)},
    'eccentric': {'compound': (3, 4, 6), 'accessory': (2, 8, 12), 'explosive': (3, 2, 3)},
    'isometric': {'compound': (3, 3, 5), 'accessory': (2, 8, 12), 'explosive': (3, 2, 3)},
    'concentric': {'compound': (3, 3, 5), 'accessory': (3, 8, 12), 'explosive': (4, 2, 3)},
}


def phase_targets(items, phase):
    """Derive a plan without mutating templates or previously logged sets."""
    profile = (phase.get('prescription', PHASE_TARGETS.get(phase['kind'])) if phase else None)
    result = []
    for item in items:
        target = dict(item)
        if profile:
            classification = (target.get('classification') or '').lower()
            role = 'explosive' if 'explosive' in classification else ('compound' if 'compound' in classification else 'accessory')
            sets, low, high = profile[role]
            target.update(target_sets=target.get('fixed_sets') or sets, target_reps_min=low, target_reps_max=high)
        result.append(target)
    return result


_request_timezone = ContextVar('request_timezone', default=None)


def set_request_timezone(value):
    """Apply a validated browser timezone for the current request only."""
    try:
        normalized = unquote(str(value or ''))
        if not normalized or len(normalized) > 64:
            normalized = None
        else:
            ZoneInfo(normalized)
    except (TypeError, ValueError, KeyError):
        normalized = None
    return _request_timezone.set(normalized)


def reset_request_timezone(token):
    _request_timezone.reset(token)


def timezone_name():
    value = _request_timezone.get() or os.getenv('DISPLAY_TIMEZONE', 'America/Toronto')
    try:
        ZoneInfo(value)
    except (TypeError, ValueError, KeyError):
        return 'UTC'
    return value


def local_today(now=None):
    return (now or datetime.now(UTC)).astimezone(ZoneInfo(timezone_name())).date()


def phase_on(db, day):
    return db.execute('SELECT * FROM training_phases WHERE starts_on<=? AND ends_on>=? ORDER BY starts_on LIMIT 1',
                      (day.isoformat(),day.isoformat())).fetchone()


def phase_context(db):
    today = local_today()
    phase = phase_on(db,today)
    result = {'today':today.isoformat(),'timezone':timezone_name(),'current':dict(phase) if phase else None}
    if phase:
        elapsed=(today-date.fromisoformat(phase['starts_on'])).days
        result.update(day=elapsed+1,week=elapsed//7+1,days_remaining=(date.fromisoformat(phase['ends_on'])-today).days,
                      review_due=today>=date.fromisoformat(phase['review_on']))
    upcoming=db.execute('SELECT * FROM training_phases WHERE starts_on>? ORDER BY starts_on LIMIT 1',(today.isoformat(),)).fetchone()
    result['next']=dict(upcoming) if upcoming else None
    return result


def add_phase(db,name,kind,starts_on,ends_on,review_on='',tempo='',notes=''):
    start,end=date.fromisoformat(starts_on),date.fromisoformat(ends_on)
    review=date.fromisoformat(review_on) if review_on else end
    if not name.strip() or len(name)>120 or kind not in KINDS:
        raise ValueError('Enter a phase name and valid training method')
    if end<start or not start<=review<=end:
        raise ValueError('End must follow start; review date must fall within the phase')
    if db.execute('SELECT 1 FROM training_phases WHERE starts_on<=? AND ends_on>=?',(end.isoformat(),start.isoformat())).fetchone():
        raise ValueError('These dates overlap an existing phase. End dates are inclusive.')
    cursor=db.execute('INSERT INTO training_phases(name,kind,starts_on,ends_on,review_on,tempo,notes) VALUES (?,?,?,?,?,?,?)',
        (name.strip(),kind,start.isoformat(),end.isoformat(),review.isoformat(),tempo[:120],notes[:4000]))
    return cursor.lastrowid


def stamp_session(db,session_id,day=None):
    session=db.execute('SELECT * FROM sessions WHERE id=?',(session_id,)).fetchone()
    if not session or 'workout_date' not in session.keys() or session['status']!='in_progress':
        return
    # Never rewrite a workout's date or phase after its first set (even if undone).
    if db.execute('SELECT 1 FROM performed_sets WHERE session_id=?',(session_id,)).fetchone():
        return
    if day is None:
        day=date.fromisoformat(session['workout_date']) if session['workout_date'] else local_today()
    phase=phase_on(db,day)
    snapshot = dict(phase) if phase else None
    if snapshot:
        snapshot['prescription'] = PHASE_TARGETS.get(snapshot['kind'])
    db.execute('UPDATE sessions SET workout_date=?,date_timezone=?,phase_id=?,phase_snapshot=? WHERE id=?',
        (day.isoformat(),timezone_name(),phase['id'] if phase else None,json.dumps(snapshot) if snapshot else None,session_id))
