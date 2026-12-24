import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlparse


@dataclass(frozen=True)
class Settings:
    app_host: str
    app_port: int
    display_timezone: str
    database_path: Path
    media_path: Path
    ollama_base_url: str
    database_url: str = ""
    cloud_mode: bool = False
    supabase_url: str = ""
    supabase_key: str = ""
    owner_user_id: str = ""
    app_url: str = ""
    worker_token: str = ""
    pc_dashboard_url: str = ""
    additional_user_ids: tuple[str, ...] = ()
    onboarding_split_email: str = ""
    onboarding_split_name: str = ""
    onboarding_split_days: str = ""
    onboarding_split_rest_after: str = ""

    @property
    def database_target(self) -> str | Path:
        return self.database_url or self.database_path


def get_settings() -> Settings:
    app_url = (
        os.getenv('APP_URL')
        or (f"https://{os.getenv('VERCEL_URL')}" if os.getenv('VERCEL_URL') else '')
    ).rstrip('/')
    return Settings(
        app_host=os.getenv("APP_HOST", "127.0.0.1"),
        app_port=int(os.getenv("APP_PORT", "8000")),
        display_timezone=os.getenv("DISPLAY_TIMEZONE", "UTC"),
        database_path=Path(os.getenv("DATABASE_PATH", "data/gymserver.sqlite3")),
        media_path=Path(os.getenv("MEDIA_PATH", "media")),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        database_url=os.getenv("DATABASE_URL", ""),
        cloud_mode=os.getenv('APP_MODE', 'local') == 'cloud',
        supabase_url=os.getenv('SUPABASE_URL', '').rstrip('/'),
        supabase_key=os.getenv('SUPABASE_PUBLISHABLE_KEY', ''),
        owner_user_id=os.getenv('OWNER_USER_ID', ''),
        additional_user_ids=tuple(value.strip() for value in os.getenv('ADDITIONAL_USER_IDS', '').split(',') if value.strip()),
        onboarding_split_email=os.getenv('ONBOARDING_SPLIT_EMAIL', '').strip(),
        onboarding_split_name=os.getenv('ONBOARDING_SPLIT_NAME', '').strip(),
        onboarding_split_days=os.getenv('ONBOARDING_SPLIT_DAYS', ''),
        onboarding_split_rest_after=os.getenv('ONBOARDING_SPLIT_REST_AFTER', '').strip(),
        app_url=app_url,
        worker_token=os.getenv('PC_WORKER_TOKEN', ''),
        pc_dashboard_url=os.getenv('PC_DASHBOARD_URL', '').rstrip('/'),
    )


def validate_configuration(settings):
    from app.programs.onboarding import split_preset
    split_preset(settings, settings.onboarding_split_email)
    if not settings.cloud_mode:
        return
    if not settings.database_url.startswith(('postgresql://', 'postgres://')):
        raise ValueError('Cloud mode requires DATABASE_URL for PostgreSQL')
    if parse_qs(urlparse(settings.database_url).query).get('sslmode', [''])[0] not in {'require', 'verify-full'}:
        raise ValueError('Cloud DATABASE_URL must include sslmode=require or verify-full')
    if not settings.supabase_url.startswith('https://') or not settings.supabase_key or not settings.owner_user_id:
        raise ValueError('Cloud mode requires SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY and OWNER_USER_ID')
    if not settings.app_url.startswith('https://') or urlparse(settings.app_url).path:
        raise ValueError('APP_URL must be the HTTPS origin of this deployment')
    from uuid import UUID
    from app.accounts.tenancy import allowed_ids
    users = allowed_ids(settings)
    if len(users) > 5:
        raise ValueError('This private deployment supports at most five accounts')
    for user_id in users:
        try:
            if str(UUID(user_id)) != user_id:
                raise ValueError()
        except ValueError:
            raise ValueError('OWNER_USER_ID and ADDITIONAL_USER_IDS must be canonical Supabase user UUIDs') from None
    if settings.worker_token and len(settings.worker_token) < 32:
        raise ValueError('PC_WORKER_TOKEN must contain at least 32 random characters')
    if settings.pc_dashboard_url and urlparse(settings.pc_dashboard_url).scheme not in {'http', 'https'}:
        raise ValueError('PC_DASHBOARD_URL must use HTTP or HTTPS')
