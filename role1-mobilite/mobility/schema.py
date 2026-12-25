"""Read-only schema readiness checks; safe for restricted business identities."""
import hashlib
import os
import re
import time
from pathlib import Path

SCHEMA_FILE = Path(__file__).resolve().parents[1] / 'sql' / 'init.sql'
VERSION = '001-initial-schema'

def checksum():
    return hashlib.sha256(SCHEMA_FILE.read_text(encoding='utf-8-sig').replace('\r\n', '\n').encode()).hexdigest()

def require_schema(conn, *, strict=None, wait_seconds=0):
    """Never execute DDL. Missing/pending schema fails closed before processing.

    Existing Compose/Swarm databases initialized by postgres init.sql remain
    compatible through a complete relation/column check. Kubernetes enables the
    strict committed migration marker as an additional requirement.
    """
    strict = os.getenv('MOBILITY_REQUIRE_MIGRATION', 'false').lower() == 'true' if strict is None else strict
    tables = re.findall(r'CREATE TABLE IF NOT EXISTS\s+([\w.]+)', SCHEMA_FILE.read_text(encoding='utf-8-sig'), re.I)
    deadline = time.monotonic() + wait_seconds
    while True:
        # Use a short transaction per attempt so a committed migration becomes visible.
        with conn.transaction():
            present = all(conn.execute('SELECT to_regclass(%s)', (table,)).fetchone()[0] for table in tables)
            marker = conn.execute("SELECT to_regclass('mobility.schema_migrations')").fetchone()[0]
            ready = present
            if strict:
                row = conn.execute('SELECT checksum FROM mobility.schema_migrations WHERE version=%s', (VERSION,)).fetchone() if marker else None
                ready = present and row is not None and row[0] == checksum()
            if ready:
                # SELECT LIMIT 0 checks actual columns/USAGE/SELECT privileges too.
                for table in tables:
                    conn.execute('SELECT * FROM ' + table + ' LIMIT 0') # trusted names from repository SQL
                return
        if time.monotonic() >= deadline:
            raise RuntimeError('Database schema is not ready; run the dedicated migration before processing.')
        time.sleep(min(2, max(0, deadline - time.monotonic())))
