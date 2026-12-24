"""Server-only Supabase Auth for explicitly enabled private accounts."""
import secrets
from contextlib import asynccontextmanager

import httpx
from fastapi import HTTPException
from app.accounts.tenancy import allowed_ids

ACCESS = '__Host-gym_access'
REFRESH = '__Host-gym_refresh'
_client = None


@asynccontextmanager
async def http_client():
    global _client
    async with httpx.AsyncClient(timeout=10, limits=httpx.Limits(
            max_connections=8, max_keepalive_connections=4, keepalive_expiry=60)) as client:
        _client = client
        try:
            yield
        finally:
            _client = None


async def auth_request(settings, method, path, *, token=None, payload=None):
    headers = {'apikey': settings.supabase_key}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    try:
        if _client is not None:
            response = await _client.request(method, settings.supabase_url + '/auth/v1/' + path,
                                             headers=headers, json=payload)
        else:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.request(method, settings.supabase_url + '/auth/v1/' + path,
                                                headers=headers, json=payload)
        if response.status_code == 429 or response.status_code >= 500:
            raise HTTPException(503, 'Sign-in service is temporarily unavailable. Please try again.')
        if response.status_code >= 400:
            return None
        return response.json() if response.content else {}
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, 'Sign-in service is temporarily unavailable. Please try again.') from None


def is_owner(settings, user):
    return isinstance(user, dict) and user.get('id') == settings.owner_user_id


def is_allowed(settings, user):
    return isinstance(user, dict) and bool(user.get('id')) and user['id'] in allowed_ids(settings)


async def authenticate(settings, request):
    access = request.cookies.get(ACCESS)
    if access:
        user = await auth_request(settings, 'GET', 'user', token=access)
        if user is not None:
            allowed = is_allowed(settings, user)
            if allowed and getattr(request, 'state', None) is not None:
                request.state.account_email = user.get('email')
                request.state.user_id = user['id']
            return allowed, None
    refresh = request.cookies.get(REFRESH)
    if refresh:
        session = await auth_request(settings, 'POST', 'token?grant_type=refresh_token',
                                     payload={'refresh_token': refresh})
        if session and is_allowed(settings, session.get('user')):
            if getattr(request, 'state', None) is not None:
                request.state.account_email = session['user'].get('email')
                request.state.user_id = session['user']['id']
            return True, session
    return False, None


def set_session(response, session):
    for name, value in [(ACCESS, session['access_token']), (REFRESH, session['refresh_token'])]:
        response.set_cookie(name, value, secure=True, httponly=True, samesite='strict',
                            max_age=30 * 24 * 3600, path='/')


def clear_session(response):
    for name in [ACCESS, REFRESH]:
        response.delete_cookie(name, secure=True, httponly=True, samesite='strict', path='/')


def validate_csrf(request, submitted):
    expected = request.cookies.get('csrf_token', '')
    if not expected or not submitted or not secrets.compare_digest(expected, submitted):
        raise HTTPException(403, 'Invalid CSRF token')
