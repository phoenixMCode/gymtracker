"""Small, explicitly allowed household. Each account has a private SQL schema.

Only verified Supabase identities select a tenant. None is reserved for trusted
startup/CLI work; DENIED prevents public cloud routes opening a database.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from uuid import UUID

DENIED = object()
current = ContextVar('database_tenant', default=None)


@dataclass(frozen=True)
class Tenant:
    schema: str
    runtime: bool = True

    @property
    def role(self):
        return self.schema + '_app'


def allowed_ids(settings):
    return tuple(dict.fromkeys((settings.owner_user_id, *getattr(settings, 'additional_user_ids', ()))))


def tenant_for(settings, user_id, *, runtime=True):
    if not user_id or user_id not in allowed_ids(settings):
        raise PermissionError('Account is not enabled')
    schema = 'gymtracker' if user_id == settings.owner_user_id else 'gym_' + UUID(user_id).hex
    return Tenant(schema, runtime)


@contextmanager
def scope(tenant):
    token = current.set(tenant)
    try:
        yield
    finally:
        current.reset(token)


def initialize(settings):
    from app.programs.baseline import install_baseline
    from app.database.connection import connect, migrate, transaction
    from app.database.schema import MIGRATIONS

    for user_id in allowed_ids(settings):
        with scope(tenant_for(settings, user_id, runtime=False)):
            with connect(settings.database_target) as database:
                migrate(database, MIGRATIONS)
                with transaction(database):
                    # Bind every schema once: changing OWNER_USER_ID must never
                    # transfer the original account's history to another person.
                    database.execute('CREATE TABLE IF NOT EXISTS account_owner (singleton INTEGER PRIMARY KEY CHECK(singleton=1), user_id TEXT NOT NULL, schema_version INTEGER NOT NULL DEFAULT 0, security_version INTEGER NOT NULL DEFAULT 0)')
                    database.execute('INSERT OR IGNORE INTO account_owner(singleton,user_id) VALUES(1,?)', (user_id,))
                    owner = database.execute('SELECT user_id,schema_version,security_version FROM account_owner WHERE singleton=1').fetchone()
                    if owner['user_id'] != user_id:
                        raise ValueError('Account schema owner mismatch; restore OWNER_USER_ID')
                    if not database.execute('SELECT 1 FROM split_templates LIMIT 1').fetchone():
                        install_baseline(database)
                    from app.programs.muscles import normalize_stored
                    normalize_stored(database)
                    if owner['schema_version'] != len(MIGRATIONS) or owner['security_version'] != 1:
                        database.secure_tenant()
                        database.execute('UPDATE account_owner SET schema_version=?,security_version=1 WHERE singleton=1', (len(MIGRATIONS),))
