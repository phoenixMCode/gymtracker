import csv
import hashlib
import io
import json
import logging
import math
import os
import secrets
import subprocess
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
from time import perf_counter
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, StrictBool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool

from app.accounts import auth, tenancy, preferences
from app.integrations import pc_jobs
from app.analytics.workouts import (
    METRICS,
    exercise_chart,
    exercise_group_roles,
    logged_sets,
    muscle_recency,
    muscle_volume,
    training_snapshot,
    weekly_review,
)
from app.programs.baseline import active_split_plan, day_items, install_baseline, program_context
from app.integrations.coaching import present_proposal, rules_based_proposal
from app.accounts.config import get_settings, validate_configuration
from app.database.connection import connect, migrate, transaction
from app.programs.muscle_catalog import MUSCLE_GROUPS, save_roles
from app.programs.onboarding import split_preset
from app.programs.anatomy import groups_for, normalized
from app.programs.muscles import normalize_roles, normalize_stored, muscle_map, recommend_substitutions, set_muscles
from app.integrations.ollama import chat, propose_json
from app.programs.phases import (
    KINDS,
    PHASE_TARGETS,
    add_phase,
    local_today,
    phase_context,
    phase_targets,
    reset_request_timezone,
    set_request_timezone,
    stamp_session,
    timezone_name,
)
from app.database.postgres import connection_pool
from app.analytics.progress import exercise_history, overview_summary
from app.database.schema import MIGRATIONS
from app.workouts.training import (
    add_exercise,
    add_session_exercise,
    assign_template_exercise,
    body_weight_history,
    complete_session,
    create_goal,
    create_session,
    create_split,
    delete_session,
    delete_split_day,
    delete_template_exercise,
    edit_last_set,
    edit_template_exercise,
    get_or_create_session,
    list_active_splits,
    list_exercises,
    log_set,
    reorder_split_days,
    recommended_set,
    record_body_weight,
    record_set_effort,
    rename_split,
    rename_split_day,
    reopen_session,
    substitute_exercise,
    undo_last_set,
    update_session_totals,
    utc_now,
)
from app.integrations.videos import ALLOWED_VIDEO_TYPES, media_type, safe_upload_path, stream_upload
from app.workouts.calendar import (
    calendar_days,
    move_schedule,
    prepare_schedule,
    save_calendar_pattern,
)

settings = get_settings()
logger = logging.getLogger(__name__)
APP_DIRECTORY = Path(__file__).resolve().parent
STATIC_DIRECTORY = APP_DIRECTORY / 'static'
LEGACY_ANATOMY_ASSETS = {
    'muscles-front.webp': 'anatomy/male/front.webp',
    'muscles-back.webp': 'anatomy/male/back.webp',
    'muscles-front.png': 'anatomy/male/front-source.png',
    'muscles-back.png': 'anatomy/male/back-source.png',
    'muscle-regions.json': 'anatomy/male/regions.json',
    'muscles-female-front.webp': 'anatomy/female/front.webp',
    'muscles-female-back.webp': 'anatomy/female/back.webp',
    'muscle-regions-female.json': 'anatomy/female/regions.json',
}


class AppStaticFiles(StaticFiles):
    def lookup_path(self, path):
        return super().lookup_path(LEGACY_ANATOMY_ASSETS.get(path, path))


MUSCLE_REGION_AXES = {
    view: region['mirrorAxisX']
    for view, region in json.loads(
        (STATIC_DIRECTORY / 'anatomy/male/regions.json').read_text(encoding='utf-8')
    ).items()
}


def static_asset_version():
    digest = hashlib.sha256()
    for path in sorted(STATIC_DIRECTORY.rglob('*')):
        if path.is_file():
            digest.update(path.relative_to(STATIC_DIRECTORY).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


ASSET_VERSION = static_asset_version()
def commit_version():
    commit = os.getenv('RENDER_GIT_COMMIT') or os.getenv('GIT_COMMIT')
    try:
        commit_count = int(subprocess.check_output(
            ['git', 'rev-list', '--count', 'HEAD'],
            cwd=Path(__file__).resolve().parents[1],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip())
        return f'{commit_count // 10}.{commit_count % 10}'
    except (OSError, subprocess.CalledProcessError):
        if commit:
            return commit[:7]
        return os.getenv('APP_VERSION', '6.4')


APP_VERSION = commit_version()


@asynccontextmanager
async def lifespan(application: FastAPI):
    validate_configuration(settings)
    if not settings.database_url:
        settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    if not settings.cloud_mode:
        settings.media_path.mkdir(parents=True, exist_ok=True)
    with connection_pool(settings.database_target):
        async with auth.http_client():
            if settings.cloud_mode:
                tenancy.initialize(settings)
            else:
                with connect(settings.database_target) as database:
                    migrate(database, MIGRATIONS)
                    with transaction(database):
                        if not database.execute("SELECT 1 FROM split_templates LIMIT 1").fetchone():
                            install_baseline(database)
                        normalize_stored(database)
            yield


app = FastAPI(title="Private Workout Server", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",") + ([urlparse(settings.app_url).hostname] if settings.app_url else []),
)


@app.middleware("http")
async def restrict_clients(request: Request, call_next):
    with tenancy.scope(tenancy.DENIED if settings.cloud_mode else None):
        return await dispatch_private_request(request, call_next)


async def dispatch_private_request(request: Request, call_next):
    session = None
    request.state.cloud_mode = settings.cloud_mode
    if settings.cloud_mode:
        if request.method not in {'GET', 'HEAD', 'OPTIONS'}:
            origin = request.headers.get('origin')
            if origin and origin != settings.app_url:
                return PlainTextResponse('Forbidden origin', status_code=403)
        public = request.url.path in {'/login', '/health'} or request.url.path.startswith('/static/')
        if request.url.path.startswith('/worker/'):
            expected = 'Bearer ' + settings.worker_token
            if not settings.worker_token or not secrets.compare_digest(request.headers.get('authorization', ''), expected):
                return PlainTextResponse('Unauthorized worker', status_code=401)
            tenancy.current.set(tenancy.tenant_for(settings, settings.owner_user_id))
        elif not public:
            try:
                auth_started = perf_counter()
                allowed, session = await auth.authenticate(settings, request)
                request.state.auth_ms = (perf_counter() - auth_started) * 1000
            except HTTPException as error:
                return PlainTextResponse(error.detail, status_code=error.status_code)
            if not allowed:
                response = RedirectResponse('/login', status_code=303)
                # Strict cookies can be omitted on an external navigation. Do not
                # erase a remembered session the browser has not sent us.
                if request.cookies.get(auth.ACCESS) or request.cookies.get(auth.REFRESH):
                    auth.clear_session(response)
                response.headers['Cache-Control'] = 'no-store'
                return response
            tenancy.current.set(tenancy.tenant_for(settings, request.state.user_id))
            request.state.preferences = await run_in_threadpool(preferences.load, settings.database_target)
            if not request.state.preferences and request.url.path not in {'/onboarding', '/account', '/account/preferences', '/logout'}:
                response = RedirectResponse('/onboarding', status_code=303)
                if session:
                    auth.set_session(response, session)
                return response
            if request.state.user_id != settings.owner_user_id and request.url.path.startswith(('/coaching', '/videos')):
                return PlainTextResponse('PC coaching and videos are available only to the PC owner.', status_code=403)
        if request.url.path == '/videos' and request.method == 'GET':
            response = templates.TemplateResponse(request, 'integrations/cloud_videos.html', {
                'page_title': 'Videos on your PC', 'pc_dashboard_url': settings.pc_dashboard_url})
            response.headers['Cache-Control'] = 'no-store'
            if session:
                auth.set_session(response, session)
            return response
        if request.url.path.startswith('/videos'):
            return PlainTextResponse('Videos are stored and served only on your PC.', status_code=403)
    else:
        allowed = os.getenv("ALLOWED_CLIENT_IPS", "127.0.0.1,::1,testclient").split(",")
        if request.client is None or request.client.host not in allowed:
            return PlainTextResponse("Forbidden", status_code=403)
    response = await call_next(request)
    saved_preferences = getattr(request.state, 'preferences', None)
    if saved_preferences and request.url.path != '/logout' and request.method == 'GET' and request.cookies.get('display_units') != saved_preferences['display_units']:
        response.set_cookie('display_units', saved_preferences['display_units'], max_age=60 * 60 * 24 * 365,
                            path='/', secure=settings.cloud_mode, httponly=False, samesite='lax')
    if settings.cloud_mode and getattr(request.state, 'user_id', None):
        response.headers['X-Account-ID'] = request.state.user_id
    if session and request.url.path != '/logout':
        auth.set_session(response, session)
    if request.url.path.startswith('/static/'):
        versioned = request.query_params.get('v') == ASSET_VERSION
        response.headers['Cache-Control'] = (
            'public, max-age=31536000, immutable'
            if settings.cloud_mode and versioned else 'no-cache'
        )
    else:
        response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'same-origin'
    return response


@app.middleware('http')
async def request_timing(request: Request, call_next):
    started = perf_counter()
    response = await call_next(request)
    total = (perf_counter() - started) * 1000
    auth_ms = getattr(request.state, 'auth_ms', 0)
    response.headers['Server-Timing'] = f'auth;dur={auth_ms:.1f}, app;dur={max(0, total-auth_ms):.1f}, total;dur={total:.1f}'
    return response


@app.middleware('http')
async def consistent_security_headers(request: Request, call_next):
    """Apply hardening headers even to responses returned early by middleware."""
    response = await call_next(request)
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'DENY')
    response.headers.setdefault('Referrer-Policy', 'same-origin')
    response.headers.setdefault(
        'Content-Security-Policy',
        "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; "
        "form-action 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self' data:; connect-src 'self'",
    )
    if request.url.path.startswith('/static/') is False:
        response.headers.setdefault('Cache-Control', 'no-store')
    if settings.cloud_mode:
        response.headers.setdefault('Strict-Transport-Security', 'max-age=31536000')
    return response


@app.middleware('http')
async def apply_device_timezone(request: Request, call_next):
    token = set_request_timezone(request.cookies.get('device_timezone'))
    try:
        return await call_next(request)
    finally:
        reset_request_timezone(token)


def resume_workout_context(request: Request) -> dict:
    if request.url.path == '/login':
        return {'resume_workout': None}
    with connect(settings.database_target) as database:
        active = database.execute(
            "SELECT id,name,split_day_id,started_at FROM sessions WHERE status='in_progress' ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
    resume_workout = None
    if active:
        resume_workout = {
            'session_id': active['id'],
            'name': active['name'] if active['split_day_id'] is not None else 'Unplanned workout',
            'started_at': active['started_at'],
            'url': f"/?session_id={active['id']}#log-set",
        }
    return {'resume_workout': resume_workout}


app.mount("/static", AppStaticFiles(directory=STATIC_DIRECTORY), name="static")
templates = Jinja2Templates(
    directory=APP_DIRECTORY / 'templates',
    context_processors=[resume_workout_context],
)
templates.env.filters['phase_details'] = json.loads
def display_weight(value, source_units, target_units):
    if value is None or source_units not in {'kg', 'lb'} or target_units not in {'kg', 'lb'}:
        return value
    converted = float(value)
    if source_units != target_units:
        converted = converted * 2.2046226218 if target_units == 'lb' else converted / 2.2046226218
    return f"{converted:,.1f}".rstrip('0').rstrip('.') if converted % 1 else f"{converted:,.0f}"


templates.env.filters['display_weight'] = display_weight
templates.env.globals['display_weight'] = display_weight
templates.env.globals['asset_version'] = ASSET_VERSION
templates.env.globals['app_version'] = APP_VERSION


def preferred_display_units(request: Request) -> str:
    saved = getattr(request.state, 'preferences', None)
    if saved:
        return saved['display_units']
    value = request.cookies.get('display_units', 'lb')
    return value if value in {'lb', 'kg'} else 'lb'


def csrf_token(request: Request) -> str:
    token = request.cookies.get("csrf_token")
    return token or secrets.token_urlsafe(32)


def validate_csrf(request: Request, submitted: str) -> None:
    auth.validate_csrf(request, submitted)


def is_named_exercise(exercise) -> bool:
    name = (exercise['display_name'] or '').strip()
    return bool(name and 'enter exercise name' not in name.casefold())


def named_exercises(database):
    return [exercise for exercise in list_exercises(database) if is_named_exercise(exercise)]


@app.get('/login', response_class=HTMLResponse)
async def login_page(request: Request):
    if not settings.cloud_mode:
        return RedirectResponse('/', status_code=303)
    error = None
    try:
        allowed, session = await auth.authenticate(settings, request)
    except HTTPException as failure:
        allowed, session = False, None
        error = failure.detail
    if allowed:
        response = RedirectResponse('/', status_code=303)
        if session:
            auth.set_session(response, session)
        return response
    token = csrf_token(request)
    response = templates.TemplateResponse(request, 'accounts/login.html', {'csrf_token': token, 'error': error},
                                          status_code=503 if error else 200)
    if not error and (request.cookies.get(auth.ACCESS) or request.cookies.get(auth.REFRESH)):
        auth.clear_session(response)
    response.set_cookie('csrf_token', token, httponly=True, secure=True, samesite='strict')
    return response


@app.post('/login')
async def login(request: Request, email: str = Form(), password: str = Form(), csrf_token_value: str = Form(alias='csrf_token')):
    if not settings.cloud_mode:
        raise HTTPException(404)
    validate_csrf(request, csrf_token_value)
    session = await auth.auth_request(settings, 'POST', 'token?grant_type=password',
                                      payload={'email': email, 'password': password})
    if not session or not auth.is_allowed(settings, session.get('user')):
        return templates.TemplateResponse(request, 'accounts/login.html', {
            'csrf_token': csrf_token_value, 'error': 'Unable to sign in with this account.'}, status_code=401)
    response = RedirectResponse('/', status_code=303)
    auth.set_session(response, session)
    response.set_cookie('csrf_token', secrets.token_urlsafe(32), httponly=True, secure=True, samesite='strict')
    return response


@app.get('/account', response_class=HTMLResponse)
def account(request: Request):
    token = csrf_token(request)
    saved = getattr(request.state, 'preferences', None) or preferences.load(settings.database_target)
    response = templates.TemplateResponse(request, 'accounts/account.html', {
        'csrf_token': token,
        'account_email': getattr(request.state, 'account_email', None),
        'cloud_mode': settings.cloud_mode,
        'timezone': timezone_name(),
        'display_units': saved['display_units'] if saved else preferred_display_units(request),
        'diagram_model': saved['diagram_model'] if saved else 'male',
        'units_saved': request.query_params.get('units_saved') == '1',
    })
    if not request.cookies.get('csrf_token'):
        response.set_cookie('csrf_token', token, httponly=True, secure=settings.cloud_mode, samesite='strict')
    return response


@app.post('/account/preferences', response_class=RedirectResponse)
def save_account_preferences(
    request: Request,
    csrf_token_value: str = Form(alias='csrf_token'),
    display_units: str = Form(),
    diagram_model: str | None = Form(default=None),
    onboarding: bool = Form(default=False),
    split_name: str = Form(default=''),
    split_days: str = Form(default=''),
    split_rest_after: str = Form(default=''),
) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    if display_units not in {'lb', 'kg'}:
        raise HTTPException(status_code=422, detail='Choose pounds or kilograms')
    saved = getattr(request.state, 'preferences', None) or preferences.load(settings.database_target)
    if diagram_model is None:
        if onboarding:
            raise HTTPException(status_code=422, detail='Choose a diagram style')
        diagram_model = saved['diagram_model'] if saved else 'male'
    day_names = [line.strip() for line in split_days.splitlines() if line.strip()]
    split_name = split_name.strip()
    rest_text = split_rest_after.strip()
    if onboarding and (split_name or day_names or rest_text):
        try:
            rest_after = [int(item.strip()) for item in rest_text.split(',') if item.strip()]
        except ValueError:
            raise HTTPException(status_code=422, detail='Enter rest positions as workout day numbers, separated by commas') from None
        if (
            not split_name or not day_names or len(split_name) > 120 or len(day_names) > 28
            or len(day_names) + len(rest_after) > 28
            or any(len(day) > 120 for day in day_names)
            or len(rest_after) != len(set(rest_after))
            or any(position < 1 or position > len(day_names) for position in rest_after)
        ):
            raise HTTPException(status_code=422, detail='Enter a split name and 1 to 28 workout day names; rest positions must match a day number')
    try:
        if onboarding and day_names:
            with connect(settings.database_target) as database, transaction(database):
                preferences.save_in_transaction(database, diagram_model, display_units)
                split = create_split(database, split_name, day_names)
                if rest_text:
                    day_ids = [row['id'] for row in database.execute(
                        'SELECT id FROM split_days WHERE split_id=? AND day_order>0 ORDER BY day_order', (split['id'],)
                    ).fetchall()]
                    pattern = []
                    rest_positions = set(rest_after)
                    for position, day_id in enumerate(day_ids, start=1):
                        pattern.append(day_id)
                        if position in rest_positions:
                            pattern.append(None)
                    save_calendar_pattern(database, split['id'], pattern)
        else:
            preferences.save(settings.database_target, diagram_model, display_units)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    response = RedirectResponse('/overview' if onboarding else '/account?units_saved=1', status_code=303)
    response.set_cookie(
        'display_units', display_units, max_age=60 * 60 * 24 * 365,
        path='/', secure=settings.cloud_mode, httponly=False, samesite='lax',
    )
    return response


@app.get('/onboarding', response_class=HTMLResponse)
def onboarding_page(request: Request):
    saved = getattr(request.state, 'preferences', None) or preferences.load(settings.database_target)
    if saved:
        return RedirectResponse('/overview', status_code=303)
    token = csrf_token(request)
    preset = split_preset(settings, getattr(request.state, 'account_email', None))
    response = templates.TemplateResponse(request, 'accounts/onboarding.html', {
        'page_title': 'Welcome', 'csrf_token': token,
        'diagram_model': preset['diagram_model'] if preset else None, 'display_units': 'lb',
        'split_preset': preset,
    })
    response.set_cookie('csrf_token', token, httponly=True, secure=settings.cloud_mode, samesite='strict')
    return response


@app.post('/logout')
async def logout(request: Request, csrf_token_value: str = Form(alias='csrf_token')):
    validate_csrf(request, csrf_token_value)
    if settings.cloud_mode and request.cookies.get(auth.ACCESS):
        await auth.auth_request(settings, 'POST', 'logout?scope=local', token=request.cookies[auth.ACCESS])
    response = RedirectResponse('/login', status_code=303)
    auth.clear_session(response)
    response.delete_cookie('csrf_token')
    response.headers['Clear-Site-Data'] = '"cache", "storage"'
    return response


def workout_redirect(session_id: int) -> RedirectResponse:
    with connect(settings.database_target) as database:
        session = database.execute('SELECT split_day_id FROM sessions WHERE id=?', (session_id,)).fetchone()
    location = f"/?session_id={session_id}#log-set" if session else '/'
    return RedirectResponse(location, status_code=303)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


class WorkerPoll(BaseModel):
    ready: StrictBool


class WorkerResult(BaseModel):
    lease: str = Field(min_length=20, max_length=100)
    result: str | dict | None = None
    failed: StrictBool = False


@app.post('/worker/poll')
def worker_poll(payload: WorkerPoll):
    if not settings.cloud_mode:
        raise HTTPException(404)
    with connect(settings.database_target) as db:
        return {'job': pc_jobs.poll(db, payload.ready)}


@app.post('/worker/jobs/{job_id}')
def worker_result(job_id: str, payload: WorkerResult):
    if not settings.cloud_mode:
        raise HTTPException(404)
    with connect(settings.database_target) as db:
        try:
            pc_jobs.finish(db, job_id, payload.lease, payload.result, payload.failed)
        except (ValueError, TypeError, KeyError):
            raise HTTPException(409, 'Invalid result or expired coaching job') from None
    return {'ok': True}


@app.get("/", response_class=HTMLResponse)
@app.get("/workout", response_class=HTMLResponse)
def today(request: Request, split_day_id: int | None = None, session_id: int | None = None, exercise_id: int | None = None, set_logged: bool = False) -> HTMLResponse:
    if (request.url.path == '/' and session_id is None and split_day_id is None
            and exercise_id is None and not set_logged):
        return RedirectResponse('/overview', status_code=303)
    with connect(settings.database_target) as database:
        if session_id is None:
            selected_day = None
            if split_day_id is not None:
                selected_day = database.execute(
                    'SELECT d.id,d.day_name FROM split_days d '
                    'JOIN split_templates t ON t.id=d.split_id '
                    'WHERE d.id=? AND t.is_active=1 AND d.day_order>0',
                    (split_day_id,),
                ).fetchone()
                if not selected_day:
                    raise HTTPException(status_code=404, detail='Workout day not found in active split')
            splits = list_active_splits(database)
            ongoing = {row['split_day_id']: row for row in database.execute(
                "SELECT s.id, s.name, s.split_day_id, s.workout_date, COUNT(p.id) AS set_count FROM sessions s "
                "LEFT JOIN performed_sets p ON p.session_id=s.id AND p.deleted_at IS NULL "
                "WHERE s.status='in_progress' GROUP BY s.id ORDER BY s.started_at"
            )}
            ongoing_empty = database.execute(
                "SELECT id,name,workout_date FROM sessions "
                "WHERE split_day_id IS NULL AND status='in_progress' ORDER BY started_at DESC LIMIT 1"
            ).fetchone()
            active_session = database.execute(
                "SELECT id,name,split_day_id,started_at,workout_date FROM sessions "
                "WHERE status='in_progress' ORDER BY started_at DESC LIMIT 1"
            ).fetchone()
            today_plan = None
            today_plan_completed = False
            next_workout = None
            yesterday_summary = None
            calendar_warning = None
            active_split = database.execute(
                'SELECT id FROM split_templates WHERE is_active=1 LIMIT 1'
            ).fetchone()
            if active_split and split_day_id is None:
                today_date = local_today()
                try:
                    with transaction(database):
                        entries = prepare_schedule(database, active_split['id'], today_date)
                    today_plan = next(
                        (entry for entry in entries if entry['planned_date'] == today_date.isoformat()),
                        None,
                    )
                    if today_plan:
                        today_plan_completed = database.execute(
                            "SELECT 1 FROM sessions WHERE split_day_id=? AND workout_date=? AND status='completed' LIMIT 1",
                            (today_plan['split_day_id'], today_plan['planned_date']),
                        ).fetchone() is not None
                    next_workout = entries[0] if entries else None
                except ValueError as error:
                    calendar_warning = str(error)
            else:
                calendar_warning = "Create an active split in Program to see today's workout."
            if today_plan is None:
                yesterday = (local_today() - timedelta(days=1)).isoformat()
                summary = database.execute(
                    "SELECT s.id,s.name,COUNT(p.id) AS set_count,"
                    "COUNT(DISTINCT p.exercise_id) AS exercise_count "
                    "FROM sessions s LEFT JOIN performed_sets p "
                    "ON p.session_id=s.id AND p.deleted_at IS NULL "
                    "WHERE s.status='completed' AND s.workout_date=? "
                    "GROUP BY s.id HAVING COUNT(p.id)>0 "
                    "ORDER BY s.completed_at DESC,s.id DESC LIMIT 1",
                    (yesterday,),
                ).fetchone()
                if summary and summary['set_count']:
                    names = database.execute(
                        "SELECT DISTINCT e.display_name FROM performed_sets p "
                        "JOIN exercises e ON e.id=p.exercise_id "
                        "WHERE p.session_id=? AND p.deleted_at IS NULL ORDER BY e.display_name LIMIT 4",
                        (summary['id'],),
                    ).fetchall()
                    yesterday_summary = {
                        'name': summary['name'], 'set_count': summary['set_count'],
                        'exercise_count': summary['exercise_count'],
                        'exercise_names': [row['display_name'] for row in names],
                    }
            today_date = local_today()
            week_start = today_date - timedelta(days=today_date.weekday())
            week_end = week_start + timedelta(days=6)
            cardio_entries = database.execute(
                'SELECT id,cardio_date,minutes,activity FROM cardio_entries '
                'WHERE cardio_date BETWEEN ? AND ? ORDER BY cardio_date DESC,id DESC',
                (week_start.isoformat(), week_end.isoformat()),
            ).fetchall()
            cardio_minutes = sum(row['minutes'] for row in cardio_entries)
            cardio_by_date = {day.isoformat(): 0 for day in (week_start + timedelta(days=offset) for offset in range(7))}
            for entry in cardio_entries:
                cardio_by_date[entry['cardio_date']] += entry['minutes']
            cardio_daily = [
                {'date': (week_start + timedelta(days=offset)).isoformat(),
                 'minutes': cardio_by_date[(week_start + timedelta(days=offset)).isoformat()]}
                for offset in range(7)
            ]
            token = csrf_token(request)
            response = templates.TemplateResponse(request, 'workouts/workout_picker.html', {
                'page_title': 'Workout', 'splits': splits, 'ongoing': ongoing,
                'csrf_token': token, 'set_logged': set_logged, 'exercises': list_exercises(database),
                'quick_set_key': secrets.token_urlsafe(24), 'ongoing_empty': ongoing_empty,
                'today_plan': today_plan, 'next_workout': next_workout,
                'today_plan_completed': today_plan_completed,
                'cardio_entries': cardio_entries, 'cardio_minutes': cardio_minutes,
                'cardio_daily': cardio_daily,
                'cardio_today_minutes': cardio_by_date[today_date.isoformat()], 'cardio_daily_goal': 20,
                'cardio_goal': 140, 'week_start': week_start.isoformat(), 'week_end': week_end.isoformat(),
                'cardio_today': today_date.isoformat(),
                'yesterday_summary': yesterday_summary,
                'active_session': dict(active_session) if active_session else None,
                'local_date_short': local_today().strftime('%a, %b %d').replace(' 0', ' '),
                'tomorrow_date': (local_today() + timedelta(days=1)).isoformat(),
                'next_workout_date_short': (
                    date.fromisoformat(next_workout['planned_date']).strftime('%b %d').replace(' 0', ' ')
                    if next_workout else None
                ),
                'calendar_warning': calendar_warning,
                'selected_day': dict(selected_day) if selected_day else None,
            })
            if not request.cookies.get('csrf_token'):
                response.set_cookie('csrf_token', token, httponly=True, secure=settings.cloud_mode, samesite='strict')
            return response
        if session_id is not None:
            session = database.execute("SELECT * FROM sessions WHERE id=? AND status='in_progress'", (session_id,)).fetchone()
            if not session:
                raise HTTPException(status_code=404, detail='Active workout not found')
        session_id = session["id"]
        calendar = phase_context(database)
        library_exercises = list_exercises(database)
        extra_ids = {r[0] for r in database.execute('SELECT exercise_id FROM session_exercises WHERE session_id=?',(session_id,))}
        # Preserve logged exercise choices even if the split or library later changes.
        logged_ids = {r[0] for r in database.execute('SELECT exercise_id FROM performed_sets WHERE session_id=? AND deleted_at IS NULL',(session_id,))}
        substitutions = {}
        session_phase = json.loads(session['phase_snapshot']) if session['phase_snapshot'] else None
        planned = phase_targets(day_items(database,session['split_day_id']), session_phase)
        if planned:
            by_id={e['id']:e for e in database.execute('SELECT * FROM exercises')}
            substitutions={r['original_exercise_id']:r['substitute_exercise_id'] for r in database.execute('SELECT * FROM exercise_substitutions WHERE session_id=?',(session['id'],))}
            extra_ids = {substitutions.get(eid,eid) for eid in extra_ids}
            selected_ids = list(dict.fromkeys(substitutions.get(item['exercise_id'],item['exercise_id']) for item in planned))
            exercises=[by_id[eid] for eid in selected_ids]
            exercises += [by_id[eid] for eid in sorted(extra_ids | logged_ids) if eid not in selected_ids]
        else:
            # A split day with no assignments is also blank, never the entire library.
            # Preserve explicitly added and historically logged exercises.
            selected_ids = sorted(extra_ids | logged_ids)
            by_id = {row['id']: row for row in database.execute('SELECT * FROM exercises')}
            exercises = [by_id[eid] for eid in selected_ids if eid in by_id]
        selected_exercise_ids = {e['id'] for e in exercises}
        extra_choices = [e for e in library_exercises if e['id'] not in selected_exercise_ids and 'Enter Exercise Name' not in e['display_name']]
        recommended_by_exercise = {
            exercise["id"]: recommended_set(database, exercise["id"])
            for exercise in exercises
        }
        splits = list_active_splits(database)
        for item in planned:
            eid=substitutions.get(item['exercise_id'],item['exercise_id'])
            if (session_phase and session_phase['kind'] in PHASE_TARGETS) or recommended_by_exercise[eid]['load'] is None:
                recommended_by_exercise[eid]['reps']=item['target_reps_min']
        set_videos = {}
        for clip in database.execute("SELECT id,set_id FROM videos WHERE session_id=? AND deleted_at IS NULL",(session_id,)):
            set_videos.setdefault(clip["set_id"],[]).append(dict(clip))
        sets = database.execute(
            "SELECT s.*, e.display_name FROM performed_sets s "
            "JOIN exercises e ON e.id=s.exercise_id "
            "WHERE s.session_id=? AND s.deleted_at IS NULL ORDER BY s.set_order DESC,s.id DESC",
            (session_id,),
        ).fetchall()
        completed_exercise_ids = [row['exercise_id'] for row in database.execute(
            'SELECT exercise_id FROM session_exercise_completions WHERE session_id=?', (session_id,)
        ).fetchall()]
        comparable_by_exercise = {exercise['id']: [] for exercise in exercises}
        if exercises:
            exercise_ids = list(comparable_by_exercise)
            placeholders = ','.join('?' for _ in exercise_ids)
            comparables = database.execute(
                "SELECT exercise_id,reps,load,units,set_kind,completed_at,rpe,rir,workout_name,workout_date "
                "FROM (SELECT p.exercise_id,p.reps,p.load,p.units,p.set_kind,p.completed_at,"
                "COALESCE(f.rpe,p.rpe) AS rpe,f.rir,s.name AS workout_name,s.workout_date,"
                "ROW_NUMBER() OVER (PARTITION BY p.exercise_id ORDER BY p.completed_at DESC,p.id DESC) AS recent_rank "
                "FROM performed_sets p JOIN sessions s ON s.id=p.session_id "
                "LEFT JOIN set_effort f ON f.performed_set_id=p.id "
                f"WHERE p.exercise_id IN ({placeholders}) AND p.session_id<>? "
                "AND p.deleted_at IS NULL AND s.status='completed' AND p.set_kind='work') recent "
                "WHERE recent_rank<=3 ORDER BY exercise_id,recent_rank",
                (*exercise_ids, session_id),
            ).fetchall()
            for comparable in comparables:
                collection = comparable_by_exercise[comparable['exercise_id']]
                if len(collection) < 3:
                    collection.append(dict(comparable))
    token = csrf_token(request)
    response = templates.TemplateResponse(request, "workouts/today.html", {
        "page_title": "Today", "session": session, "exercises": exercises,
        "splits": splits, "sets": sets, "set_videos":set_videos, "extra_choices":extra_choices, "extra_ids":extra_ids, "selected_exercise_id":exercise_id if exercise_id in selected_exercise_ids else None, "recommended_by_exercise": recommended_by_exercise,
        "csrf_token": token,
        "set_idempotency_key": secrets.token_urlsafe(24),
        "completed_exercise_ids": completed_exercise_ids,
        "calendar":calendar, "session_phase":json.loads(session['phase_snapshot']) if session['phase_snapshot'] else None,
        "planned":planned, "targets_by_exercise": {substitutions.get(item["exercise_id"], item["exercise_id"]): item for item in planned},
        "last_comparable_by_exercise": comparable_by_exercise,
    })
    if not request.cookies.get("csrf_token"):
        response.set_cookie("csrf_token", token, httponly=True, secure=settings.cloud_mode, samesite="strict")
    return response


@app.post('/workouts/empty', response_class=RedirectResponse)
def start_empty_workout(request: Request, csrf_token_value: str = Form(alias='csrf_token')) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database, transaction(database):
        session = database.execute(
            "SELECT * FROM sessions WHERE split_day_id IS NULL AND status='in_progress' "
            "ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        if not session:
            session = create_session(database, name='Empty workout')
    return RedirectResponse(f'/?session_id={session["id"]}#log-set', status_code=303)


@app.post('/cardio', response_class=RedirectResponse)
def log_cardio(
    request: Request,
    csrf_token_value: str = Form(alias='csrf_token'),
    minutes: int = Form(),
    cardio_date: str = Form(),
    activity: str = Form(default=''),
) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    if not 1 <= minutes <= 1440:
        raise HTTPException(status_code=422, detail='Enter cardio minutes between 1 and 1440')
    try:
        selected_day = date.fromisoformat(cardio_date)
    except ValueError:
        raise HTTPException(status_code=422, detail='Choose a valid cardio date') from None
    if selected_day > local_today():
        raise HTTPException(status_code=422, detail='Cardio date cannot be in the future')
    with connect(settings.database_target) as database, transaction(database):
        database.execute(
            'INSERT INTO cardio_entries(stable_id,cardio_date,minutes,activity) VALUES(?,?,?,?)',
            (secrets.token_urlsafe(24), selected_day.isoformat(), minutes, activity.strip()[:80]),
        )
    return RedirectResponse('/workout#cardio-tracker', status_code=303)


@app.post('/cardio/{entry_id}/edit', response_class=RedirectResponse)
def edit_cardio(
    entry_id: int,
    request: Request,
    csrf_token_value: str = Form(alias='csrf_token'),
    minutes: int = Form(),
    cardio_date: str = Form(),
    activity: str = Form(default=''),
) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    if not 1 <= minutes <= 1440:
        raise HTTPException(status_code=422, detail='Enter cardio minutes between 1 and 1440')
    try:
        selected_day = date.fromisoformat(cardio_date)
    except ValueError:
        raise HTTPException(status_code=422, detail='Choose a valid cardio date') from None
    if selected_day > local_today():
        raise HTTPException(status_code=422, detail='Cardio date cannot be in the future')
    with connect(settings.database_target) as database, transaction(database):
        updated = database.execute(
            'UPDATE cardio_entries SET cardio_date=?,minutes=?,activity=? WHERE id=?',
            (selected_day.isoformat(), minutes, activity.strip()[:80], entry_id),
        )
        if not updated.rowcount:
            raise HTTPException(status_code=404, detail='Cardio entry not found')
    return RedirectResponse('/workout#cardio-tracker', status_code=303)


@app.post('/cardio/{entry_id}/delete', response_class=RedirectResponse)
def delete_cardio(
    entry_id: int,
    request: Request,
    csrf_token_value: str = Form(alias='csrf_token'),
) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database, transaction(database):
        deleted = database.execute('DELETE FROM cardio_entries WHERE id=?', (entry_id,))
        if not deleted.rowcount:
            raise HTTPException(status_code=404, detail='Cardio entry not found')
    return RedirectResponse('/workout#cardio-tracker', status_code=303)


@app.post('/workouts/start', response_class=RedirectResponse)
def start_workout(
    request: Request,
    split_day_id: int = Form(),
    csrf_token_value: str = Form(alias='csrf_token'),
) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database, transaction(database):
        if not database.execute(
            'SELECT d.id FROM split_days d JOIN split_templates t ON t.id=d.split_id '
            'WHERE d.id=? AND t.is_active=1 AND d.day_order>0',
            (split_day_id,),
        ).fetchone():
            raise HTTPException(status_code=404, detail='Workout day not found in active split')
        session = get_or_create_session(database, split_day_id)
    return RedirectResponse(f'/?session_id={session["id"]}#log-set', status_code=303)


@app.post('/sets/quick', response_class=RedirectResponse)
def create_quick_set(
    request: Request,
    csrf_token_value: str = Form(alias='csrf_token'),
    exercise_id: int = Form(),
    reps: float = Form(),
    load: float | None = Form(default=None),
    units: str = Form(default='kg'),
    set_kind: str = Form(default='work'),
    rpe: float | None = Form(default=None),
    rir: float | None = Form(default=None),
    idempotency_key: str = Form(),
) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    if reps < 0 or (load is not None and load < 0):
        raise HTTPException(status_code=422, detail='Reps and load must be non-negative')
    if units not in {'kg', 'lb'} or set_kind not in {'work', 'warmup', 'drop', 'failure'}:
        raise HTTPException(status_code=422, detail='Choose valid units and set type')
    if (rpe is not None and not 1 <= rpe <= 10) or (rir is not None and not 0 <= rir <= 10):
        raise HTTPException(status_code=422, detail='RPE must be 1–10 and RIR must be 0–10')
    if not idempotency_key or len(idempotency_key) > 100:
        raise HTTPException(status_code=422, detail='Invalid set submission')

    with connect(settings.database_target) as database, transaction(database):
        existing = database.execute(
            'SELECT id FROM performed_sets WHERE idempotency_key=?',
            (idempotency_key,),
        ).fetchone()
        if not existing:
            exercise = database.execute(
                "SELECT id,display_name FROM exercises WHERE id=? AND archived_at IS NULL",
                (exercise_id,),
            ).fetchone()
            if not exercise or 'Enter Exercise Name' in exercise['display_name']:
                raise HTTPException(status_code=422, detail='Choose an available named exercise')
            session = create_session(database, name=f"Quick set: {exercise['display_name']}")
            performed_set, _ = log_set(
                database, session['id'], exercise_id, reps, load, units, idempotency_key, set_kind,
            )
            record_set_effort(database, performed_set['id'], rpe, rir)
            complete_session(database, session['id'])
            update_session_totals(database, session['id'])
    return RedirectResponse('/?set_logged=1', status_code=303)


@app.post('/sessions/{session_id}/exercises', response_class=RedirectResponse)
def add_workout_exercise(session_id: int, request: Request, csrf_token_value: str = Form(alias='csrf_token'), exercise_id: int = Form()):
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database, transaction(database):
        try:
            add_session_exercise(database, session_id, exercise_id)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error))
    return RedirectResponse(f'/?session_id={session_id}&exercise_id={exercise_id}#log-set',status_code=303)


@app.post("/sets", response_class=RedirectResponse)
def create_set(
    request: Request,
    csrf_token_value: str = Form(alias="csrf_token"),
    session_id: int = Form(),
    exercise_id: int = Form(),
    reps: float = Form(),
    load: float | None = Form(default=None),
    units: str = Form(default="kg"),
    set_kind: str = Form(default="work"),
    rpe: float | None = Form(default=None),
    rir: float | None = Form(default=None),
    idempotency_key: str = Form(),
) -> Response:
    validate_csrf(request, csrf_token_value)
    if reps < 0 or (load is not None and load < 0):
        raise HTTPException(status_code=422, detail="Reps and load must be non-negative")
    if units not in {'kg', 'lb'} or set_kind not in {'work', 'warmup', 'drop', 'failure'}:
        raise HTTPException(status_code=422, detail="Choose valid units and set type")
    if (rpe is not None and not 1 <= rpe <= 10) or (rir is not None and not 0 <= rir <= 10):
        raise HTTPException(status_code=422, detail="RPE must be 1–10 and RIR must be 0–10")
    if not idempotency_key or len(idempotency_key) > 100:
        raise HTTPException(status_code=422, detail="Invalid set submission")

    wants_json = 'application/json' in request.headers.get('accept', '').lower()
    with connect(settings.database_target) as database, transaction(database):
        existing = database.execute(
            "SELECT p.*,f.rpe AS effort_rpe,f.rir AS effort_rir FROM performed_sets p "
            "LEFT JOIN set_effort f ON f.performed_set_id=p.id "
            "WHERE p.session_id=? AND p.idempotency_key=?",
            (session_id, idempotency_key),
        ).fetchone()
        if existing:
            if existing['deleted_at'] is not None:
                raise HTTPException(status_code=409, detail="This set was already removed")
            same_payload = (
                existing['exercise_id'] == exercise_id
                and existing['reps'] == reps
                and existing['load'] == load
                and existing['units'] == units
                and existing['set_kind'] == set_kind
                and existing['effort_rpe'] == rpe
                and existing['effort_rir'] == rir
            )
            if not same_payload:
                raise HTTPException(status_code=409, detail="This save key belongs to a different set")
            performed_set, created = existing, False
        else:
            try:
                performed_set, created = log_set(
                    database, session_id, exercise_id, reps, load, units, idempotency_key, set_kind,
                )
                record_set_effort(database, performed_set['id'], rpe, rir)
            except ValueError as error:
                raise HTTPException(status_code=422, detail=str(error)) from error

        if wants_json:
            saved_set = database.execute(
                "SELECT p.id,p.session_id,p.exercise_id,p.set_order,p.reps,p.load,p.units,p.set_kind,"
                "p.idempotency_key,p.completed_at,e.display_name,f.rpe,f.rir "
                "FROM performed_sets p JOIN exercises e ON e.id=p.exercise_id "
                "LEFT JOIN set_effort f ON f.performed_set_id=p.id WHERE p.id=?",
                (performed_set['id'],),
            ).fetchone()
            return JSONResponse(
                status_code=201 if created else 200,
                content={
                    'created': created,
                    'set': dict(saved_set),
                    'next_idempotency_key': secrets.token_urlsafe(24),
                },
            )
    return workout_redirect(session_id)


@app.post("/sets/undo", response_class=RedirectResponse)
def undo_set(request: Request, csrf_token_value: str = Form(alias="csrf_token"), session_id: int = Form()) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database, transaction(database):
        undo_last_set(database, session_id)
    return workout_redirect(session_id)


@app.post("/sets/delete", response_class=RedirectResponse)
def delete_saved_set(
    request: Request,
    csrf_token_value: str = Form(alias="csrf_token"),
    session_id: int = Form(),
    set_id: int = Form(),
) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database, transaction(database):
        result = database.execute(
            "UPDATE performed_sets SET deleted_at=? WHERE id=? AND session_id=? "
            "AND deleted_at IS NULL AND EXISTS "
            "(SELECT id FROM sessions WHERE id=? AND status='in_progress')",
            (utc_now(), set_id, session_id, session_id),
        )
        if result.rowcount != 1:
            raise HTTPException(status_code=404, detail="Saved set not found in this active workout")
    return RedirectResponse(f"/?session_id={session_id}#saved-sets", status_code=303)


@app.post("/sets/edit", response_class=RedirectResponse)
def edit_set(
    request: Request,
    csrf_token_value: str = Form(alias="csrf_token"),
    session_id: int = Form(),
    reps: float = Form(),
    load: float | None = Form(default=None),
    units: str = Form(default="kg"),
    set_id: int | None = Form(default=None),
) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    if not math.isfinite(reps) or reps < 0 or (load is not None and (not math.isfinite(load) or load < 0)):
        raise HTTPException(status_code=422, detail="Reps and load must be non-negative")
    if units not in {"kg", "lb"}:
        raise HTTPException(status_code=422, detail="Choose valid units")
    with connect(settings.database_target) as database, transaction(database):
        if not database.execute(
            "SELECT id FROM sessions WHERE id=? AND status='in_progress'",
            (session_id,),
        ).fetchone():
            raise HTTPException(status_code=404, detail="Active workout not found")
        try:
            if set_id is not None:
                saved = database.execute(
                    "SELECT id FROM performed_sets WHERE id=? AND session_id=? AND deleted_at IS NULL",
                    (set_id, session_id),
                ).fetchone()
                if not saved:
                    raise HTTPException(status_code=404, detail="Saved set not found in this workout")
                database.execute(
                    "UPDATE performed_sets SET reps=?,load=?,units=? WHERE id=? AND session_id=?",
                    (reps, load, units, set_id, session_id),
                )
            elif not edit_last_set(database, session_id, reps, load, units):
                raise HTTPException(status_code=422, detail="There is no set to edit")
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    if set_id is not None:
        return RedirectResponse(f"/?session_id={session_id}#set-{set_id}", status_code=303)
    return workout_redirect(session_id)


def split_editor_context(database, active_split):
    split_days = database.execute("SELECT id,day_name,day_order,split_id FROM split_days WHERE split_id=? AND day_order>0 ORDER BY day_order", (active_split["id"],)).fetchall() if active_split else []
    template_exercises = database.execute("SELECT te.*,e.display_name FROM template_exercises te JOIN exercises e ON e.id=te.exercise_id WHERE te.split_day_id IN (SELECT id FROM split_days WHERE split_id=? AND day_order>0) ORDER BY te.split_day_id,te.exercise_order", (active_split["id"],)).fetchall() if active_split else []
    exercises_by_day = {day['id']: [] for day in split_days}
    for item in template_exercises:
        exercises_by_day[item['split_day_id']].append(item['display_name'])
    split_days_by_id = {day['id']: day for day in split_days}
    pattern_row = database.execute(
        'SELECT pattern_json FROM training_calendar_patterns WHERE split_id=?',
        (active_split['id'],),
    ).fetchone() if active_split else None
    pattern_tokens = json.loads(pattern_row['pattern_json']) if pattern_row else [day['id'] for day in split_days]
    split_pattern = []
    for index, day_id in enumerate(pattern_tokens, start=1):
        if day_id is None:
            split_pattern.append({'token':'rest','name':'Rest day','slot':index})
        elif day_id in split_days_by_id:
            day = split_days_by_id[day_id]
            names = exercises_by_day.get(day_id, [])
            split_pattern.append({
                'token':str(day_id), 'name':day['day_name'], 'slot':index,
                'exercise_count':len(names), 'exercise_names':names,
            })
    # Read order from the saved pattern without rewriting data during a page load.
    ranks = {token: index for index, token in enumerate(dict.fromkeys(token for token in pattern_tokens if token is not None))}
    split_days = sorted(split_days, key=lambda day: (ranks.get(day["id"], len(ranks)), day["day_order"]))
    return {"active_split": active_split, "split_days": split_days,
            "template_exercises": template_exercises, "split_pattern": split_pattern}


@app.get("/program", response_class=HTMLResponse)
def program(request: Request, exercise_day: int | None = None, exercise_notice: str = "") -> HTMLResponse:
    with connect(settings.database_target) as database:
        exercises = list_exercises(database)
        splits = list_active_splits(database)
        muscles = muscle_map(database)
        from app.programs.exercise_search import exercise_search_index
        search_index = {e['id']: e['search_text'] for e in exercise_search_index(database)}
        tag_reviews = {row['exercise_id']:dict(row) for row in database.execute('SELECT * FROM exercise_tag_reviews')}
        exercise_details={r['exercise_id']:dict(r) for r in database.execute('SELECT * FROM exercise_details')}
        for detail in exercise_details.values():
            detail['primary'], detail['supporting'] = normalize_roles(detail)
        phases = database.execute('SELECT * FROM training_phases ORDER BY starts_on').fetchall()
        calendar = phase_context(database)
        active_split = database.execute("SELECT id,name FROM split_templates WHERE is_active=1 LIMIT 1").fetchone()
        split_context = split_editor_context(database, active_split)
    token = csrf_token(request)
    response = templates.TemplateResponse(request, "programs/program.html", {
        "page_title": "Program", "exercises": exercises, "splits": splits, "csrf_token": token,
        "muscles": muscles, "search_index": search_index,
        "muscle_catalog": MUSCLE_GROUPS, "exercise_day": exercise_day,
        "exercise_notice": CUSTOM_EXERCISE_NOTICES.get(exercise_notice),
        "exercise_added": exercise_notice == "added",
        "exercise_details":exercise_details, "tag_reviews":tag_reviews,
        "phases":phases,"calendar":calendar,"phase_kinds":KINDS,"phase_presets":PHASE_TARGETS,
        **split_context, "pattern_saved":request.query_params.get('pattern_saved'),
    })
    if not request.cookies.get("csrf_token"):
        response.set_cookie("csrf_token", token, httponly=True, secure=settings.cloud_mode, samesite="strict")
    return response


@app.post('/program/phases')
def schedule_phase(request: Request, csrf_token_value: str = Form(alias='csrf_token'), name: str = Form(), kind: str = Form(), starts_on: str = Form(), ends_on: str = Form(), review_on: str = Form(default=''), tempo: str = Form(default=''), notes: str = Form(default='')):
    validate_csrf(request,csrf_token_value)
    with connect(settings.database_target) as db, transaction(db):
        try:
            add_phase(db,name,kind,starts_on,ends_on,review_on,tempo,notes)
        except ValueError as error:
            raise HTTPException(status_code=422,detail=str(error))
    return RedirectResponse('/program',status_code=303)


@app.post('/sessions/{session_id}/date')
def set_workout_date(request: Request, session_id: int, csrf_token_value: str = Form(alias='csrf_token'), workout_date: str = Form()):
    validate_csrf(request,csrf_token_value)
    try:
        day=date.fromisoformat(workout_date)
    except ValueError:
        raise HTTPException(status_code=422,detail='Enter a valid date')
    with connect(settings.database_target) as db, transaction(db):
        session=db.execute('SELECT * FROM sessions WHERE id=?',(session_id,)).fetchone()
        if not session or session['status']!='in_progress' or db.execute('SELECT 1 FROM performed_sets WHERE session_id=?',(session_id,)).fetchone():
            raise HTTPException(status_code=409,detail='Workout date is locked after the first set')
        stamp_session(db,session_id,day)
    return workout_redirect(session_id)


CUSTOM_EXERCISE_NOTICES = {
    "added": "Exercise saved to your library and added to this day.",
    "assigned": "Exercise added to this workout day.",
    "duplicate": "That exercise is already in your library. Use Add exercise to a day to assign it.",
    "invalid": "Enter a name, valid muscle and rep range. A specific muscle must match its group.",
    "day": "That workout day is no longer in your active split.",
}


def exercise_editor_redirect(return_to: str, day_id: int, notice: str) -> str:
    if return_to == "calendar":
        return f"/calendar?exercise_day={day_id}&exercise_notice={notice}#split-day-{day_id}"
    return f"/program?exercise_day={day_id}&exercise_notice={notice}#split-day-{day_id}"


@app.post("/program/days/{day_id}/custom-exercise", response_class=RedirectResponse)
def create_exercise_for_day(
    request: Request, day_id: int, csrf_token_value: str = Form(alias="csrf_token"),
    return_to: str = Form(default="program"),
    name: str = Form(), primary_group: list[str] = Form(default=[]), focus: str = Form(default=""),
    equipment: str = Form(default=""), units: str = Form(default="lb"),
    target_sets: int = Form(default=3), target_reps_min: int = Form(default=6),
    target_reps_max: int = Form(default=10),
) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    def result(code):
        return RedirectResponse(exercise_editor_redirect(return_to, day_id, code), status_code=303)
    name = " ".join(name.split())
    equipment = equipment.strip()
    try:
        selected = normalized(primary_group, strict=True)
        specific = normalized([focus], strict=True)
    except ValueError:
        return result("invalid")
    if (not name or len(name) > 120 or len(equipment) > 120 or units not in ("lb", "kg")
            or not selected or (specific and not set(groups_for(specific)).issubset(selected))
            or not (1 <= target_sets <= 100 and 1 <= target_reps_min <= target_reps_max <= 1000)):
        return result("invalid")
    with connect(settings.database_target) as db, transaction(db):
        active_day = db.execute(
            "SELECT d.id FROM split_days d JOIN split_templates s ON s.id=d.split_id "
            "WHERE d.id=? AND s.is_active=1 AND d.day_order>0", (day_id,),
        ).fetchone()
        if not active_day:
            return result("day")
        if any(" ".join(row["display_name"].split()).casefold() == name.casefold() for row in list_exercises(db)):
            return result("duplicate")
        exercise_id = add_exercise(db, name, units)["id"]
        choices = specific + [m for m in selected if m not in groups_for(specific)]
        if all(m in MUSCLE_GROUPS for m in choices):
            set_muscles(db, exercise_id, choices, [])
        else:
            save_roles(db, exercise_id, choices, [], status="custom", notes="Created from the split editor.")
        db.execute("UPDATE exercises SET equipment=? WHERE id=?", (equipment, exercise_id))
        assign_template_exercise(db, day_id, exercise_id, target_sets, target_reps_min, target_reps_max)
    return result("added")


def form_tags(value):
    # Older clients also submitted broad regions used by the original baseline.
    return [m for label in value.split(',') for m in
            ([label.strip().title()] if label.strip().lower() in ('back', 'legs') else normalized([label], strict=True))]


@app.post("/program/exercises", response_class=RedirectResponse)
def create_exercise(request: Request, csrf_token_value: str = Form(alias="csrf_token"), name: str = Form(), primary_muscles: list[str] = Form(default=[]), units: str = Form(default="lb"), muscle_groups: str = Form(default=""), focus: str = Form(default=""), equipment: str = Form(default="")) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    if not name.strip() or len(name) > 120 or units not in ('lb','kg'):
        raise HTTPException(status_code=422, detail="Exercise name is required")
    with connect(settings.database_target) as database:
        with transaction(database):
            exercise = add_exercise(database, name, units)
            try:
                if primary_muscles:
                    save_roles(database, exercise['id'], primary_muscles, [], status='custom')
                else:
                    set_muscles(database, exercise['id'], form_tags(muscle_groups), form_tags(focus))
            except ValueError as error:
                raise HTTPException(status_code=422, detail=str(error))
            database.execute('UPDATE exercises SET equipment=? WHERE id=?',(equipment[:120],exercise['id']))
    return RedirectResponse("/program", status_code=303)


@app.post('/program/exercises/{exercise_id}/muscles')
def edit_muscles(request: Request, exercise_id: int, csrf_token_value: str = Form(alias='csrf_token'), muscle_groups: str = Form(default=''), focus: str = Form(default=''), equipment: str = Form(default=''), primary_muscles: list[str] = Form(default=[]), supporting_muscles: list[str] = Form(default=[]), picker: bool = Form(default=False)):
    validate_csrf(request,csrf_token_value)
    with connect(settings.database_target) as db, transaction(db):
        try:
            if picker or primary_muscles or supporting_muscles:
                current = db.execute('SELECT movement FROM exercise_details WHERE exercise_id=?',(exercise_id,)).fetchone()
                save_roles(db,exercise_id,[m for v in primary_muscles for m in v.split(',')],
                           [m for v in supporting_muscles for m in v.split(',')],
                           current['movement'] if current else 'User-defined exercise',notes='Muscle roles edited by you.',status='custom')
            else:
                set_muscles(db,exercise_id,form_tags(muscle_groups),form_tags(focus))
                # Old clients editing simple tags must not leave stale reviewed roles behind.
                db.execute('DELETE FROM exercise_details WHERE exercise_id=?',(exercise_id,))
                db.execute('DELETE FROM exercise_tag_reviews WHERE exercise_id=?',(exercise_id,))
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error))
        db.execute('UPDATE exercises SET equipment=? WHERE id=?',(equipment[:120],exercise_id))
    return RedirectResponse(f'/program#library-{exercise_id}',status_code=303)


@app.get('/exercises/{exercise_id}/substitutions')
def muscle_substitutions(exercise_id: int):
    with connect(settings.database_target) as db:
        try:
            return recommend_substitutions(db,exercise_id)
        except ValueError as error:
            raise HTTPException(status_code=404,detail=str(error))


@app.get('/imports', response_class=HTMLResponse)
def import_history(request: Request, exercise_id: str = '', page: int = 1, issues_only: bool = False):
    page = max(page,1)
    try:
        selected_exercise = int(exercise_id) if exercise_id else None
    except ValueError:
        raise HTTPException(status_code=422,detail='Invalid exercise')
    with connect(settings.database_target) as db:
        counts = {table: db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]
                  for table in ('notion_sources','notion_pages','notion_records','notion_history')}
        exercises = db.execute('SELECT id,display_name,source_label FROM exercises WHERE source_page IS NOT NULL ORDER BY display_name,id').fetchall()
        where = ' WHERE 1=1'
        args = []
        if selected_exercise is not None:
            where += ' AND h.exercise_id=?'
            args.append(selected_exercise)
        if issues_only:
            where += " AND h.review_reason<>''"
        total = db.execute('SELECT COUNT(*) FROM notion_history h'+where,args).fetchone()[0]
        rows = db.execute('SELECT h.*,e.display_name,e.source_label FROM notion_history h JOIN exercises e ON e.id=h.exercise_id'+where+
                          ' ORDER BY h.recorded_at DESC,h.source_key LIMIT 50 OFFSET ?',args+[(page-1)*50]).fetchall()
        unmapped = db.execute("SELECT r.source_key,s.title,r.raw_json,r.review_reason FROM notion_records r JOIN notion_sources s ON s.id=r.source_id WHERE r.review_reason LIKE 'Preserved%' ORDER BY r.source_key").fetchall()
    return templates.TemplateResponse(request,'integrations/imports.html',{'page_title':'Imported history','counts':counts,'exercises':exercises,
        'rows':rows,'page':page,'total':total,'exercise_id':selected_exercise,'issues_only':issues_only,'unmapped':unmapped})


@app.get('/imports/source')
def import_source(key: str):
    with connect(settings.database_target) as db:
        row = db.execute('SELECT * FROM notion_records WHERE source_key=?',(key,)).fetchone()
        if not row:
            raise HTTPException(status_code=404,detail='Source record not found')
        return {'source_key':key,'original':json.loads(row['raw_json']),'normalized':json.loads(row['normalized_json']),'review_reason':row['review_reason']}


def split_page(return_to: str) -> str:
    return "/calendar" if return_to == "calendar" else "/program"


@app.post("/program/split", response_class=RedirectResponse)
def create_program_split(request: Request, csrf_token_value: str = Form(alias="csrf_token"), name: str = Form(), days: str = Form(), return_to: str = Form(default="program")) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    day_names = [line.strip() for line in days.splitlines() if line.strip()]
    if not name.strip() or not day_names:
        raise HTTPException(status_code=422, detail="Split name and at least one day are required")
    with connect(settings.database_target) as database, transaction(database):
        create_split(database, name, day_names)
    return RedirectResponse(f"{split_page(return_to)}#edit-split", status_code=303)


@app.post("/program/splits/{split_id}/rename", response_class=RedirectResponse)
def rename_program_split(split_id: int, request: Request, csrf_token_value: str = Form(alias="csrf_token"), name: str = Form(), return_to: str = Form(default="program")) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as db, transaction(db):
        rename_split(db, split_id, name)
    return RedirectResponse(f"{split_page(return_to)}#edit-split", status_code=303)


@app.post("/program/days/{split_day_id}/rename", response_class=RedirectResponse)
def rename_program_day(split_day_id: int, request: Request, csrf_token_value: str = Form(alias="csrf_token"), name: str = Form(), return_to: str = Form(default="program")) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as db, transaction(db):
        rename_split_day(db, split_day_id, name)
    return split_day_redirect(split_day_id, return_to)


@app.post("/program/days/{split_day_id}/delete", response_class=RedirectResponse)
def delete_program_day(split_day_id: int, request: Request, csrf_token_value: str = Form(alias="csrf_token"), return_to: str = Form(default="program")) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as db, transaction(db):
        delete_split_day(db, split_day_id)
    return RedirectResponse(f"{split_page(return_to)}#split-overview", status_code=303)


def split_day_redirect(day_id: int, return_to: str = "program") -> RedirectResponse:
    return RedirectResponse(f"{split_page(return_to)}?exercise_day={day_id}#split-day-{day_id}", status_code=303)


@app.post("/program/template-exercises/{template_id}/edit", response_class=RedirectResponse)
def edit_program_template(template_id: int, request: Request, csrf_token_value: str = Form(alias="csrf_token"), target_sets: int | None = Form(default=None), target_reps_min: int | None = Form(default=None), target_reps_max: int | None = Form(default=None), approve_fixed_change: bool = Form(default=False), return_to: str = Form(default="program")) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as db, transaction(db):
        try:
            edit_template_exercise(db, template_id, target_sets, target_reps_min, target_reps_max,approve_fixed_change)
        except ValueError as error:
            raise HTTPException(status_code=422,detail=str(error))
        day = db.execute("SELECT split_day_id FROM template_exercises WHERE id=?", (template_id,)).fetchone()
    if day is None:
        raise HTTPException(status_code=404, detail="Exercise not found in the split")
    return split_day_redirect(day["split_day_id"], return_to)


@app.post("/program/template-exercises/{template_id}/delete", response_class=RedirectResponse)
def delete_program_template(template_id: int, request: Request, csrf_token_value: str = Form(alias="csrf_token"), return_to: str = Form(default="program")) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as db, transaction(db):
        delete_template_exercise(db, template_id)
    return RedirectResponse("/calendar#edit-split" if return_to == "calendar" else "/program", status_code=303)


@app.get("/progress", response_class=HTMLResponse)
def progress(request: Request, exercise_id: int | None = None, metric: str = 'e1rm', units: str | None = None, days: int = 84) -> HTMLResponse:
    units = units or preferred_display_units(request)
    with connect(settings.database_target) as database:
        exercises = named_exercises(database)
        selected = database.execute('SELECT * FROM exercises WHERE id=?',(exercise_id,)).fetchone() if exercise_id is not None else None
        if exercise_id is not None and (selected is None or not is_named_exercise(selected)):
            raise HTTPException(status_code=404, detail='Exercise not found')
        try:
            source_rows = logged_sets(database, include_cancelled=True) if selected else None
            logged = [
                row for row in source_rows
                if row['status'] in {'completed', 'in_progress'}
            ] if source_rows is not None else None
            chart = exercise_chart(database, exercise_id, metric, units, days, rows=logged) if selected else None
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error))
        history = [
            item for item in exercise_history(database, rows=source_rows)
            if is_named_exercise(item['exercise'])
        ]
    return templates.TemplateResponse(request, 'analytics/progress.html', {
        'page_title':'Progress', 'exercises':exercises, 'selected':selected, 'chart':chart,
        'metric':metric, 'units':units, 'days':days, 'metrics':METRICS, 'history':history,
    })


def progress_visual_stats(database, units='lb'):
    source_rows = logged_sets(database, include_cancelled=True)
    logged = [row for row in source_rows if row['status'] in {'completed', 'in_progress'}]
    roles = exercise_group_roles(database)
    snapshot = training_snapshot(database, rows=logged, roles=roles)
    volume_wheel = muscle_volume(database, rows=logged, roles=roles)
    summary = overview_summary(database, rows=source_rows)
    recent_win = summary['recent_win']
    featured = None
    if recent_win:
        featured = {
            'id': recent_win['exercise_id'],
            'chart': exercise_chart(database, recent_win['exercise_id'], units=units, rows=logged),
        }
    return {'snapshot': snapshot, 'volume_wheel': volume_wheel, 'summary': summary, 'featured': featured}


@app.get('/progress/stats', response_class=HTMLResponse)
def progress_stats(request: Request) -> HTMLResponse:
    try:
        with connect(settings.database_target) as database:
            context = progress_visual_stats(database, units=preferred_display_units(request))
    except Exception as error:
        logger.exception('Progress training stats failed')
        raise HTTPException(status_code=500, detail='Training stats are temporarily unavailable') from error
    response = templates.TemplateResponse(request, 'analytics/training_stats.html', context)
    response.headers['Cache-Control'] = 'private, no-store'
    return response


def video_set_options(database):
    return database.execute(
        "SELECT p.id,p.session_id,p.set_order,p.reps,p.load,p.units,e.display_name,s.workout_date,s.name AS session_name "
        "FROM performed_sets p JOIN exercises e ON e.id=p.exercise_id JOIN sessions s ON s.id=p.session_id "
        "WHERE p.deleted_at IS NULL AND s.status IN ('completed','in_progress') ORDER BY p.completed_at DESC,p.id DESC"
    ).fetchall()


def video_set_snapshot(database, set_id):
    row = database.execute(
        "SELECT p.id,p.session_id,p.set_order,p.reps,p.load,p.units,e.display_name,s.workout_date,s.name AS session_name "
        "FROM performed_sets p JOIN exercises e ON e.id=p.exercise_id JOIN sessions s ON s.id=p.session_id "
        "WHERE p.id=? AND p.deleted_at IS NULL AND s.status IN ('completed','in_progress')", (set_id,)
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail='Choose an existing logged set')
    return dict(row)


@app.get("/videos", response_class=HTMLResponse)
def videos(request: Request, set_id: int | None = None) -> HTMLResponse:
    with connect(settings.database_target) as database:
        sets = video_set_options(database)
        selected_set = video_set_snapshot(database, set_id) if set_id is not None else None
        rows = []
        for row in database.execute("SELECT v.*,p.deleted_at AS set_deleted FROM videos v LEFT JOIN performed_sets p ON p.id=v.set_id WHERE v.deleted_at IS NULL ORDER BY v.created_at DESC"):
            item = dict(row)
            item['attachment'] = json.loads(item['set_snapshot']) if item['set_snapshot'] else None
            item['set_unavailable'] = item['set_id'] is None or item['set_deleted'] is not None
            if not item['set_unavailable']:
                item['attachment'] = video_set_snapshot(database, item['set_id'])
            if selected_set and item['set_id'] != selected_set['id']:
                continue
            rows.append(item)
    token = csrf_token(request)
    response = templates.TemplateResponse(request, "integrations/videos.html", {
        "page_title":"Videos", "videos":rows, "sets":sets, "selected_set":selected_set, "csrf_token":token,
    })
    if not request.cookies.get("csrf_token"):
        response.set_cookie("csrf_token", token, httponly=True, secure=settings.cloud_mode, samesite="strict")
    return response


@app.post("/videos", response_class=RedirectResponse)
def upload_video(request: Request, file: UploadFile = File(), csrf_token_value: str = Form(alias="csrf_token"), set_id: int = Form()) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database:
        video_set_snapshot(database, set_id)
    if file.content_type not in ALLOWED_VIDEO_TYPES:
        raise HTTPException(status_code=415, detail="Only MP4 and MOV videos are supported")
    try:
        destination = safe_upload_path(settings.media_path, file.filename or "video.mp4")
    except ValueError as error:
        raise HTTPException(status_code=415, detail=str(error))
    try:
        size = stream_upload(file.file, destination, max_bytes=2 * 1024 * 1024 * 1024)
        with connect(settings.database_target) as database, transaction(database):
            snapshot = video_set_snapshot(database, set_id)
            database.execute(
                "INSERT INTO videos(stable_id,local_path,original_name,format,size_bytes,session_id,set_id,set_snapshot) VALUES(?,?,?,?,?,?,?,?)",
                (secrets.token_urlsafe(24),str(destination),file.filename,media_type(destination),size,snapshot['session_id'],set_id,json.dumps(snapshot)),
            )
    except ValueError as error:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=413, detail=str(error)) from error
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    return RedirectResponse(f"/videos?set_id={set_id}#clips", status_code=303)


@app.post('/videos/{video_id}/attach', response_class=RedirectResponse)
def attach_video(video_id: int, request: Request, csrf_token_value: str = Form(alias='csrf_token'), set_id: int = Form()):
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database, transaction(database):
        snapshot = video_set_snapshot(database,set_id)
        row = database.execute('SELECT id FROM videos WHERE id=? AND deleted_at IS NULL',(video_id,)).fetchone()
        if not row: raise HTTPException(status_code=404,detail='Video not found')
        database.execute('UPDATE videos SET session_id=?,set_id=?,set_snapshot=? WHERE id=?',(snapshot['session_id'],set_id,json.dumps(snapshot),video_id))
    return RedirectResponse('/videos#clips',status_code=303)


@app.get("/videos/{video_id}/file")
def play_video(video_id: int) -> FileResponse:
    with connect(settings.database_target) as database:
        row = database.execute("SELECT * FROM videos WHERE id=? AND deleted_at IS NULL", (video_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Video not found")
    path = Path(row["local_path"])
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Video file missing")
    return FileResponse(path, media_type=row["format"] or media_type(path))


@app.post("/videos/{video_id}/delete", response_class=RedirectResponse)
def delete_video(video_id: int, request: Request, csrf_token_value: str = Form(alias="csrf_token")) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database:
        with transaction(database):
            row = database.execute("SELECT local_path FROM videos WHERE id=? AND deleted_at IS NULL", (video_id,)).fetchone()
            if row:
                database.execute("UPDATE videos SET deleted_at=? WHERE id=?", (utc_now(), video_id))
    if row:
        Path(row["local_path"]).unlink(missing_ok=True)
    return RedirectResponse("/videos", status_code=303)


@app.post("/sessions/{session_id}/complete", response_class=RedirectResponse)
def finish_session(session_id: int, request: Request, csrf_token_value: str = Form(alias="csrf_token")) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database, transaction(database):
        complete_session(database, session_id)
        update_session_totals(database, session_id)
    return RedirectResponse("/history", status_code=303)


@app.post('/sessions/{session_id}/exercises/{exercise_id}/completion')
def set_exercise_completion(
    session_id: int,
    exercise_id: int,
    request: Request,
    csrf_token_value: str = Form(alias='csrf_token'),
    completed: bool = Form(),
):
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database, transaction(database):
        if not database.execute(
            "SELECT 1 FROM sessions WHERE id=? AND status='in_progress'", (session_id,)
        ).fetchone():
            raise HTTPException(status_code=404, detail='Active workout not found')
        if not database.execute('SELECT 1 FROM exercises WHERE id=?', (exercise_id,)).fetchone():
            raise HTTPException(status_code=404, detail='Exercise not found')
        if completed:
            database.execute(
                'INSERT OR IGNORE INTO session_exercise_completions(session_id,exercise_id) VALUES(?,?)',
                (session_id, exercise_id),
            )
        else:
            database.execute(
                'DELETE FROM session_exercise_completions WHERE session_id=? AND exercise_id=?',
                (session_id, exercise_id),
            )
    return {'ok': True}


@app.post('/sessions/{session_id}/reopen', response_class=RedirectResponse)
def reopen_workout(session_id: int, request: Request, csrf_token_value: str = Form(alias='csrf_token')):
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database, transaction(database):
        try:
            reopen_session(database, session_id)
        except ValueError as error:
            raise HTTPException(status_code=404, detail=str(error))
    return workout_redirect(session_id)


@app.post('/sessions/{session_id}/delete', response_class=RedirectResponse)
def delete_workout(session_id: int, request: Request, csrf_token_value: str = Form(alias='csrf_token'), confirm_delete: bool = Form(default=False)):
    validate_csrf(request, csrf_token_value)
    if not confirm_delete:
        raise HTTPException(status_code=422, detail='Confirm deletion of the workout and its sets')
    with connect(settings.database_target) as database, transaction(database):
        delete_session(database, session_id)
    return RedirectResponse('/history', status_code=303)


@app.get("/history", response_class=HTMLResponse)
def history(request: Request) -> HTMLResponse:
    with connect(settings.database_target) as database:
        sessions = database.execute(
            "SELECT s.*,COUNT(p.id) AS set_count,SUM(CASE WHEN p.set_kind='work' THEN 1 ELSE 0 END) AS work_set_count,"
            "COALESCE(SUM(p.reps),0) AS total_reps,"
            "COALESCE(SUM(p.reps*p.load*CASE WHEN p.units='lb' THEN 0.45359237 ELSE 1 END),0) AS total_volume "
            "FROM sessions s LEFT JOIN performed_sets p ON p.session_id=s.id AND p.deleted_at IS NULL "
            "WHERE s.status IN ('completed','in_progress') GROUP BY s.id ORDER BY s.started_at DESC"
        ).fetchall()
        session_sets = {}
        for row in database.execute(
            "SELECT p.*,e.display_name,(SELECT COUNT(*) FROM videos v WHERE v.set_id=p.id AND v.deleted_at IS NULL) AS clip_count "
            "FROM performed_sets p JOIN exercises e ON e.id=p.exercise_id WHERE p.deleted_at IS NULL ORDER BY p.set_order"
        ):
            session_sets.setdefault(row['session_id'],[]).append(dict(row))
    token = csrf_token(request)
    response = templates.TemplateResponse(request, "workouts/history.html", {"page_title": "History", "sessions": sessions, "session_sets": session_sets, "csrf_token": token})
    if not request.cookies.get("csrf_token"):
        response.set_cookie("csrf_token", token, httponly=True, secure=settings.cloud_mode, samesite="strict")
    return response


@app.post("/sets/{performed_set_id}/effort", response_class=RedirectResponse)
def set_effort(performed_set_id: int, request: Request, csrf_token_value: str = Form(alias="csrf_token"), rpe: float | None = Form(default=None), rir: float | None = Form(default=None)) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database:
        with transaction(database):
            record_set_effort(database, performed_set_id, rpe, rir)
            row = database.execute('SELECT session_id FROM performed_sets WHERE id=?', (performed_set_id,)).fetchone()
    return workout_redirect(row['session_id'])


@app.post("/program/template-exercise", response_class=RedirectResponse)
def add_template_exercise(request: Request, csrf_token_value: str = Form(alias="csrf_token"), split_day_id: int = Form(), exercise_id: int = Form(), target_sets: int = Form(), target_reps_min: int = Form(), target_reps_max: int = Form(), return_to: str = Form(default="program")) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database:
        with transaction(database):
            assign_template_exercise(database, split_day_id, exercise_id, target_sets, target_reps_min, target_reps_max)
    if return_to == "calendar":
        return RedirectResponse(
            exercise_editor_redirect(return_to, split_day_id, "assigned"), status_code=303,
        )
    return RedirectResponse("/program", status_code=303)


@app.get("/coaching", response_class=HTMLResponse)
def coaching(request: Request) -> HTMLResponse:
    with connect(settings.database_target) as database:
        pc_status = pc_jobs.status(database) if settings.cloud_mode else None
        exercises = list_exercises(database)
        proposals = [present_proposal(database, row) for row in database.execute("SELECT * FROM coaching_proposals ORDER BY created_at DESC")]
    token = csrf_token(request)
    response = templates.TemplateResponse(request, "integrations/coaching.html", {
        "page_title": "Coaching", "exercises": exercises, "proposals": proposals, "csrf_token": token, "pc_status": pc_status,
    })
    if not request.cookies.get("csrf_token"):
        response.set_cookie("csrf_token", token, httponly=True, secure=settings.cloud_mode, samesite="strict")
    return response


@app.post("/coaching/propose", response_class=RedirectResponse)
def propose(request: Request, csrf_token_value: str = Form(alias="csrf_token"), exercise_id: int = Form()) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database:
        proposal = rules_based_proposal(database, exercise_id)
        with transaction(database):
            database.execute(
                "INSERT INTO coaching_proposals(stable_id,context_snapshot,rationale,change_json,validation_state) VALUES(?,?,?,?,?)",
                (secrets.token_urlsafe(24), json.dumps({"exercise_id": exercise_id}), proposal.reason,
                 json.dumps({"exercise_id": exercise_id, "weight_delta": proposal.weight_delta, "units": database.execute("SELECT units FROM exercises WHERE id=?", (exercise_id,)).fetchone()[0]}), "valid"),
            )
    return RedirectResponse("/coaching", status_code=303)


@app.post("/coaching/{proposal_id}/{decision}", response_class=RedirectResponse)
def decide_proposal(proposal_id: int, decision: str, request: Request, csrf_token_value: str = Form(alias="csrf_token")) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    if decision not in {"accept", "decline"}:
        raise HTTPException(status_code=422, detail="Invalid proposal decision")
    state = "accepted" if decision == "accept" else "declined"
    with connect(settings.database_target) as database:
        with transaction(database):
            database.execute(
                "UPDATE coaching_proposals SET validation_state=?,resolved_at=? WHERE id=? AND validation_state IN ('pending','valid')",
                (state, utc_now(), proposal_id),
            )
    return RedirectResponse("/coaching", status_code=303)


@app.get("/export/workout-history")
def export_workout_history(request: Request):
    with connect(settings.database_target) as database:
        rows = database.execute(
            "SELECT s.completed_at,s.status,s.name AS session_name,e.display_name AS exercise_name,"
            "ps.reps,ps.load,ps.units,ps.set_kind,ps.rpe,ps.completed_at AS set_completed_at "
            "FROM performed_sets ps "
            "JOIN sessions s ON s.id=ps.session_id "
            "JOIN exercises e ON e.id=ps.exercise_id "
            "WHERE ps.deleted_at IS NULL ORDER BY ps.completed_at,e.display_name"
        ).fetchall()

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["session","status","completed_at","exercise","reps","load","units","set_kind","rpe"])
    writer.writeheader()
    for row in rows:
        writer.writerow({
            "session": row["session_name"], "status": row["status"], "completed_at": row["set_completed_at"],
            "exercise": row["exercise_name"], "reps": row["reps"], "load": row["load"] or "",
            "units": row["units"], "set_kind": row["set_kind"], "rpe": row["rpe"] or "",
        })
    response = StreamingResponse(iter([output.getvalue()]), media_type="text/csv")
    response.headers["Content-Disposition"] = 'attachment; filename="workout-history.csv"'
    return response


@app.get("/overview", response_class=HTMLResponse)
def overview(request: Request) -> HTMLResponse:
    token = csrf_token(request)
    saved = getattr(request.state, 'preferences', None) or preferences.load(settings.database_target)
    diagram_model = saved['diagram_model'] if saved else 'male'
    response = templates.TemplateResponse(request, "analytics/overview.html", {
        "page_title": "Overview",
        "muscle_region_axes": {'front': 180, 'back': 180} if diagram_model == 'female' else MUSCLE_REGION_AXES,
        "diagram_model": diagram_model,
        "csrf_token": token,
    })
    if not request.cookies.get("csrf_token"):
        response.set_cookie("csrf_token", token, httponly=True, secure=settings.cloud_mode, samesite="strict")
    return response


@app.get('/overview/heavy', response_class=HTMLResponse)
def overview_heavy(request: Request) -> HTMLResponse:
    with connect(settings.database_target) as database:
        source_rows = logged_sets(database, include_cancelled=True)
        summary = overview_summary(database, rows=source_rows)
        logged = [
            row for row in source_rows
            if row['status'] in {'completed', 'in_progress'}
        ]
        roles = exercise_group_roles(database)
        muscle_coverage = muscle_recency(source_rows, roles)
        snapshot = training_snapshot(database, rows=logged, roles=roles)
        volume_wheel = muscle_volume(database, rows=logged, roles=roles)
        with transaction(database):
            review = weekly_review(database, snapshot=snapshot, rows=logged, roles=roles)
        latest = next(
            (row for row in reversed(source_rows) if row['set_kind'] == 'work'),
            None,
        )
        featured = {'id':latest['exercise_id'], 'name':latest['display_name'], 'chart':exercise_chart(database,latest['exercise_id'], units=preferred_display_units(request), rows=logged)} if latest else None
        weight_history = body_weight_history(database)
        current_phase = phase_context(database)["current"]
        split_plan = [
            {
                "day": plan["day"],
                "exercises": phase_targets(plan["exercises"], current_phase),
            }
            for plan in active_split_plan(database)
        ]
        active_split = database.execute('SELECT id FROM split_templates WHERE is_active=1 LIMIT 1').fetchone()
        next_workout = None
        calendar_warning = None
        if active_split:
            try:
                with transaction(database):
                    next_workout = prepare_schedule(database, active_split['id'])[0]
            except ValueError as error:
                calendar_warning = str(error)
    token = csrf_token(request)
    response = templates.TemplateResponse(request, "analytics/overview_heavy.html", {
        "page_title": "Overview", "snapshot":snapshot, "review":review, "featured":featured,
        "split_plan": split_plan, "summary": summary,
        "weight_history": weight_history, "volume_wheel": volume_wheel,
        "muscle_coverage": muscle_coverage,
        "next_workout": next_workout,
        "calendar_warning": calendar_warning, "csrf_token": token,
        "display_units": preferred_display_units(request),
    })
    if not request.cookies.get("csrf_token"):
        response.set_cookie("csrf_token", token, httponly=True, secure=settings.cloud_mode, samesite="strict")
    return response


@app.get('/calendar', response_class=HTMLResponse)
def workout_calendar(request: Request, exercise_day: int | None = None, exercise_notice: str = '') -> HTMLResponse:
    entries = []
    warning = None
    with connect(settings.database_target) as database:
        split = database.execute(
            'SELECT id,name FROM split_templates WHERE is_active=1 LIMIT 1'
        ).fetchone()
        if split:
            try:
                with transaction(database):
                    entries = prepare_schedule(database, split['id'])
            except ValueError as error:
                warning = str(error)
        else:
            warning = 'Create an active split in Program before planning workouts.'
        split_context = split_editor_context(database, split)
        exercise_counts = {}
        for exercise in split_context['template_exercises']:
            day_id = exercise['split_day_id']
            exercise_counts[day_id] = exercise_counts.get(day_id, 0) + 1
        entries = [
            {**dict(entry), 'exercise_count': exercise_counts.get(entry['split_day_id'], 0)}
            for entry in entries
        ]
    token = csrf_token(request)
    response = templates.TemplateResponse(request, 'workouts/calendar.html', {
        'page_title': 'Program',
        'days': calendar_days(entries),
        'entries': entries,
        'warning': warning,
        'today': local_today().isoformat(),
        **split_context,
        'muscle_catalog': MUSCLE_GROUPS,
        'pattern_saved': request.query_params.get('pattern_saved'),
        'exercise_day': exercise_day,
        'exercise_notice': CUSTOM_EXERCISE_NOTICES.get(exercise_notice),
        'exercise_added': exercise_notice == 'added',
        'csrf_token': token,
    })
    if not request.cookies.get('csrf_token'):
        response.set_cookie('csrf_token', token, httponly=True, secure=settings.cloud_mode, samesite='strict')
    return response


@app.post('/program/split-pattern', response_class=RedirectResponse)
def update_program_pattern(
    request: Request,
    csrf_token_value: str = Form(alias='csrf_token'),
    pattern: str = Form(),
    return_to: str = Form(default="program"),
):
    validate_csrf(request, csrf_token_value)
    try:
        with connect(settings.database_target) as database, transaction(database):
            split = database.execute('SELECT id FROM split_templates WHERE is_active=1 LIMIT 1').fetchone()
            if not split:
                raise HTTPException(status_code=409, detail='Create an active split first')
            tokens = [token.strip() for token in pattern.split(',') if token.strip()]
            if any(token != 'rest' and (not token.isdecimal() or len(token) > 18) for token in tokens):
                raise ValueError('The split contains an invalid workout day. Reload Program and try again.')
            values = [None if token == 'rest' else int(token) for token in tokens]
            save_calendar_pattern(database, split['id'], values)
            # The calendar permits repeat visits to a workout. Only the day editor
            # needs a unique order; retain the full cycle, including repeated days.
            ordered_ids = list(dict.fromkeys(token for token in values if token is not None))
            reorder_split_days(database, split['id'], ordered_ids)
    except (ValueError, OverflowError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    redirect = f'{split_page(return_to)}?pattern_saved=1#split-overview'
    if request.headers.get('accept') == 'application/json':
        return JSONResponse({'redirect': redirect})
    return RedirectResponse(redirect, status_code=303)


@app.post('/calendar/move', response_class=RedirectResponse)
def move_calendar_plan(
    request: Request,
    csrf_token_value: str = Form(alias='csrf_token'),
    mode: str = Form(),
    target_date: str = Form(),
    position: int | None = Form(default=None),
) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    try:
        local_today_date = local_today()
        with connect(settings.database_target) as database:
            split = database.execute(
                'SELECT id FROM split_templates WHERE is_active=1 LIMIT 1'
            ).fetchone()
            if not split:
                raise HTTPException(status_code=422, detail='Create an active split first')
            with transaction(database):
                move_schedule(
                    database, split['id'], mode=mode, position=position,
                    target_date=target_date, today=local_today_date,
                )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return RedirectResponse('/calendar', status_code=303)


@app.post("/body-weight", response_class=RedirectResponse)
def add_body_weight(request: Request, csrf_token_value: str = Form(alias="csrf_token"), weight: float = Form(), units: str = Form(default="kg"), measured_at: str = Form()) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    if weight <= 0:
        raise HTTPException(status_code=422, detail="Body weight must be positive")
    with connect(settings.database_target) as database, transaction(database):
        record_body_weight(database, weight, units, measured_at)
    return RedirectResponse("/overview", status_code=303)


@app.post("/goals", response_class=RedirectResponse)
def add_goal(request: Request, csrf_token_value: str = Form(alias="csrf_token"), title: str = Form(), goal_type: str = Form(), target_value: float = Form(), units: str | None = Form(default=None), exercise_id: int | None = Form(default=None), starts_at: str = Form(), target_at: str | None = Form(default=None)) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database:
        with transaction(database):
            create_goal(database, title, goal_type, target_value, units, exercise_id, starts_at, target_at)
    return RedirectResponse("/overview", status_code=303)


@app.post("/sessions/{session_id}/substitute", response_class=RedirectResponse)
def substitute(request: Request, session_id: int, csrf_token_value: str = Form(alias="csrf_token"), original_exercise_id: int = Form(), substitute_exercise_id: int = Form()) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database:
        with transaction(database):
            substitute_exercise(database, session_id, original_exercise_id, substitute_exercise_id)
    return workout_redirect(session_id)


@app.post("/coaching/ollama", response_class=RedirectResponse)
def ollama_coach(request: Request, csrf_token_value: str = Form(alias="csrf_token"), exercise_id: int = Form()) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    with connect(settings.database_target) as database:
        exercise = database.execute("SELECT id,display_name,load_increment,units FROM exercises WHERE id=?", (exercise_id,)).fetchone()
        if not exercise:
            raise HTTPException(status_code=422, detail="Unknown exercise")
        recent = database.execute("SELECT reps,load,rpe FROM performed_sets WHERE exercise_id=? AND deleted_at IS NULL ORDER BY completed_at DESC LIMIT 5", (exercise_id,)).fetchall()
        context = {"exercise_id":exercise_id, "units":exercise["units"], "exercise": exercise["display_name"], "load_increment": exercise["load_increment"], "recent": [dict(row) for row in recent]}
        context['training_calendar'] = phase_context(database)
        context['program'] = program_context(database)
        context['exercise_classifications'] = [r[0] for r in database.execute('SELECT classification FROM template_exercises WHERE exercise_id=?',(exercise_id,))]
        if settings.cloud_mode:
            try:
                pc_jobs.enqueue(database, 'proposal', context)
            except ValueError as error:
                raise HTTPException(503, str(error))
            return RedirectResponse('/coaching', status_code=303)
        try:
            proposal = propose_json(settings.ollama_base_url, os.getenv("OLLAMA_MODEL", "gym-coach:1"), context)
            validation_state = "valid"
            reason = proposal["reasoning"]
            change = proposal
        except (httpx.HTTPError, ValueError):
            proposal = rules_based_proposal(database, exercise_id)
            validation_state = "valid"
            reason = "Ollama unavailable; rules-based fallback: " + proposal.reason
            change = {"weight_delta": proposal.weight_delta, "reps": 8, "rpe": 8, "reasoning": reason}
        with transaction(database):
            database.execute(
                "INSERT INTO coaching_proposals(stable_id,context_snapshot,rationale,change_json,validation_state) VALUES(?,?,?,?,?)",
                (secrets.token_urlsafe(24), json.dumps(context), reason, json.dumps(change), validation_state),
            )
    return RedirectResponse("/coaching", status_code=303)


@app.get("/coaching/chat", response_class=HTMLResponse)
def coaching_chat(request: Request) -> HTMLResponse:
    with connect(settings.database_target) as database:
        pc_status = pc_jobs.status(database) if settings.cloud_mode else None
        messages = database.execute(
            "SELECT * FROM coaching_chat_messages ORDER BY created_at ASC LIMIT 100"
        ).fetchall()
    token = csrf_token(request)
    response = templates.TemplateResponse(request, "integrations/coaching_chat.html", {
        "page_title": "Coach chat", "messages": messages, "csrf_token": token, "pc_status": pc_status,
    })
    if not request.cookies.get("csrf_token"):
        response.set_cookie("csrf_token", token, httponly=True, secure=settings.cloud_mode, samesite="strict")
    return response


@app.post("/coaching/chat", response_class=RedirectResponse)
def coaching_chat_send(request: Request, csrf_token_value: str = Form(alias="csrf_token"), message: str = Form()) -> RedirectResponse:
    validate_csrf(request, csrf_token_value)
    question = message.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Question is required")
    if len(question) > 2000:
        raise HTTPException(status_code=422, detail="Question is too long")

    with connect(settings.database_target) as database:
        recent_sets = database.execute(
            "SELECT e.display_name,ps.reps,ps.load,ps.units,ps.rpe,ps.completed_at "
            "FROM performed_sets ps JOIN exercises e ON e.id=ps.exercise_id "
            "WHERE ps.deleted_at IS NULL ORDER BY ps.completed_at DESC LIMIT 30"
        ).fetchall()
        goals = database.execute(
            "SELECT title,goal_type,target_value,units,exercise_id,target_at FROM goal_entries "
            "WHERE active=1 ORDER BY created_at DESC LIMIT 20"
        ).fetchall()
        active_session = database.execute(
            "SELECT name,started_at,status FROM sessions WHERE status='in_progress' ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        prior = database.execute(
            "SELECT role,content FROM coaching_chat_messages ORDER BY created_at DESC LIMIT 6"
        ).fetchall()
        workout_context = {
            "training_calendar": phase_context(database),
            "program": program_context(database),
            "recent_sets": [dict(row) for row in recent_sets],
            "goals": [dict(row) for row in goals],
            "active_session": dict(active_session) if active_session else None,
            "recent_chat": [dict(row) for row in reversed(prior)],
        }
        if settings.cloud_mode:
            try:
                pc_jobs.enqueue(database, 'chat', workout_context, question)
            except ValueError as error:
                raise HTTPException(503, str(error))
            return RedirectResponse('/coaching/chat', status_code=303)
        try:
            answer = chat(settings.ollama_base_url, os.getenv("OLLAMA_MODEL", "gym-coach:1"), question, workout_context)
        except (httpx.HTTPError, ValueError):
            answer = "I could not provide a plain-English answer yet. Please ask about one lift or a recent workout, and I will keep the response focused on coaching."
        with transaction(database):
            database.execute(
                "INSERT INTO coaching_chat_messages(role,content,context_json) VALUES(?,?,?)",
                ("user", question, json.dumps(workout_context)[:100000]),
            )
            database.execute(
                "INSERT INTO coaching_chat_messages(role,content,context_json) VALUES(?,?,?)",
                ("assistant", answer, json.dumps(workout_context)[:100000]),
            )
    return RedirectResponse("/coaching/chat", status_code=303)

@app.get("/program/splits", response_class=HTMLResponse)
def saved_split_page(request: Request, edit: int | None = None):
    from app.programs import saved_splits as saved
    with connect(settings.database_target) as db:
        splits = saved.library(db)
        selected = next((s for s in splits if s['id'] == edit), None) if edit is not None else None
        if edit is not None and not selected:
            raise HTTPException(status_code=404, detail="Split not found")
        slots = []
        if selected:
            days = saved.revision_days(db, edit)
            by_id = {day['id']: day for day in days}
            pattern = db.execute('SELECT pattern_json FROM training_calendar_patterns WHERE split_id=?', (edit,)).fetchone()
            from app.workouts.calendar import _default_pattern
            tokens = json.loads(pattern['pattern_json']) if pattern else _default_pattern(db, edit, list(by_id))
            tokens += [day_id for day_id in by_id if day_id not in tokens]
            for token in tokens:
                if token is None:
                    slots.append({'rest': True})
                elif token in by_id:
                    day = by_id[token]
                    slots.append({'day_id': day['id'], 'name': day['day_name'],
                                  'items': [{'template_id': item['id'], 'exercise_id': item['exercise_id'],
                                             'targets': {key: item[key] for key in ('target_sets','target_reps_min','target_reps_max')},
                                             'fixed_sets': item['fixed_sets']}
                                            for item in day['items']]})
        from app.programs.exercise_search import exercise_search_index
        exercises = [e for e in exercise_search_index(db) if 'Enter Exercise Name' not in e['display_name']]
        overviews = {split['id']: saved.cycle_overview(db, split['id']) for split in splits}
    token = csrf_token(request)
    response = templates.TemplateResponse(request, 'programs/saved_splits.html', {
        'page_title': 'Saved splits', 'splits': splits, 'selected': selected,
        'slots': slots, 'exercises': exercises, 'overviews': overviews, 'csrf_token': token,
    })
    if not request.cookies.get('csrf_token'):
        response.set_cookie("csrf_token", token, httponly=True, secure=settings.cloud_mode, samesite="strict")
    return response


@app.post("/program/splits/create")
def create_saved_split(request: Request, csrf_token_value: str = Form(alias="csrf_token"), name: str = Form()):
    from app.programs import saved_splits as saved
    validate_csrf(request, csrf_token_value)
    try:
        with connect(settings.database_target) as db, transaction(db):
            split_id = saved.create_saved(db, name)
            saved.insert_day(db, split_id, 'Workout 1', 1)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return RedirectResponse(f"/program/splits?edit={split_id}", status_code=303)


@app.post("/program/splits/{split_id}/{action}")
def saved_split_action(split_id: int, action: str, request: Request,
                       csrf_token_value: str = Form(alias="csrf_token"),
                       name: str = Form(default=""), slots: str = Form(default="")):
    from app.programs import saved_splits as saved
    validate_csrf(request, csrf_token_value)
    try:
        with connect(settings.database_target) as db, transaction(db):
            if not db.execute('SELECT 1 FROM split_templates WHERE id=?', (split_id,)).fetchone():
                raise HTTPException(status_code=404, detail='Split not found')
            if action == 'duplicate':
                split_id = saved.duplicate(db, split_id, name)
            elif action == 'library-rename':
                db.execute('UPDATE split_templates SET name=? WHERE id=?', (saved.clean_name(name), split_id))
            elif action == 'activate':
                saved.activate(db, split_id)
                prepare_schedule(db, split_id, local_today())
            elif action == 'save':
                changed = saved.save_revision(db, split_id, name, json.loads(slots))
                active = db.execute('SELECT is_active FROM split_templates WHERE id=?', (split_id,)).fetchone()
                if changed and active['is_active']:
                    prepare_schedule(db, split_id, local_today())
            else:
                raise HTTPException(status_code=404, detail="Unknown split action")
    except (ValueError, TypeError, OverflowError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return RedirectResponse(f"/program/splits?edit={split_id}", status_code=303)


@app.get('/program/splits/overview', response_class=HTMLResponse)
def saved_split_overview(request: Request):
    from app.programs import saved_splits as saved
    with connect(settings.database_target) as db:
        current = next((split for split in saved.library(db) if split['is_active']), None)
        cycle = saved.cycle_overview(db, current['id']) if current else []
    return templates.TemplateResponse(request, 'programs/split_overview.html', {
        'page_title': 'Saved splits', 'current': current, 'cycle': cycle,
    })
