"""Explicit, transactional, serialized schema migration. Never invoked by business jobs."""
import argparse
import os
from .schema import SCHEMA_FILE, VERSION, checksum, require_schema

def connect():
    import psycopg
    if os.getenv('DATABASE_URL'):
        return psycopg.connect(os.environ['DATABASE_URL'], autocommit=True)
    return psycopg.connect(host=os.getenv('POSTGRES_HOST', 'postgres'), port=int(os.getenv('POSTGRES_PORT', '5432')),
        dbname=os.getenv('POSTGRES_DB', 'mobility'), user=os.environ['POSTGRES_USER'],
        password=os.environ['POSTGRES_PASSWORD'], connect_timeout=5, autocommit=True)

def migrate(conn):
    with conn.transaction():
        conn.execute('SET LOCAL lock_timeout = \'15s\'')
        conn.execute('SET LOCAL statement_timeout = \'60s\'')
        conn.execute('SELECT pg_advisory_xact_lock(706861736546)')
        conn.execute(SCHEMA_FILE.read_text(encoding='utf-8-sig'))
        conn.execute('CREATE TABLE IF NOT EXISTS mobility.schema_migrations (version text PRIMARY KEY, checksum text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())')
        row = conn.execute('SELECT checksum FROM mobility.schema_migrations WHERE version=%s', (VERSION,)).fetchone()
        if row and row[0] != checksum():
            raise RuntimeError('Applied migration checksum differs; add a versioned migration instead of rewriting history.')
        if not row:
            conn.execute('INSERT INTO mobility.schema_migrations(version,checksum) VALUES (%s,%s)', (VERSION,checksum()))
        if os.getenv('MOBILITY_GRANT_LAB_ROLES', 'false').lower() == 'true':
            grant_lab_roles(conn)
    return 'already-applied' if row else 'applied'

def grant_lab_roles(conn):
        # Opt-in for the lab only; generic Compose/Swarm migrations need no lab roles.
        for schema in ['mobility','blue','green']:
            conn.execute(f'GRANT USAGE ON SCHEMA {schema} TO mobility_pipeline,mobility_train,mobility_dashboard')
            conn.execute(f'GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA {schema} TO mobility_pipeline')
            conn.execute(f'GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO mobility_train,mobility_dashboard')
        conn.execute('REVOKE INSERT,UPDATE,DELETE ON mobility.schema_migrations FROM mobility_pipeline')
        conn.execute('GRANT INSERT,UPDATE,DELETE ON mobility.forecasts,mobility.model_evaluations TO mobility_train')

def main():
    p=argparse.ArgumentParser();p.add_argument('--check',action='store_true');p.add_argument('--wait-seconds',type=int,default=0);a=p.parse_args()
    try:
        with connect() as conn:
            if a.check:require_schema(conn,strict=True,wait_seconds=a.wait_seconds);status='ready'
            else:status=migrate(conn)
        print('INFO schema migration '+status,flush=True)
    except Exception as exc:
        # Database exceptions may contain connection details; publish only their type.
        print('ERROR schema migration/check failed: '+type(exc).__name__,flush=True)
        raise SystemExit(1)

if __name__ == '__main__':main()
