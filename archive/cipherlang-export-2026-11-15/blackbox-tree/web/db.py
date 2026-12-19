"""Migration-based SQLite repository. Add-on to existing jobs.db (no data destroyed)."""
import json
import sqlite3
import time
from pathlib import Path

class Database:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.migrate()

    def conn(self):
        c = sqlite3.connect(str(self.db_path))
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL;")
        c.execute("PRAGMA foreign_keys=ON;")
        return c

    def migrate(self):
        c = self.conn()
        try:
            c.execute("""CREATE TABLE IF NOT EXISTS _migrations (
                version INTEGER PRIMARY KEY, name TEXT, applied_at REAL)""")
            applied = {r[0] for r in c.execute("SELECT version FROM _migrations").fetchall()}
            for version, name, sql in MIGRATIONS:
                if version not in applied:
                    c.executescript(sql)
                    c.execute("INSERT INTO _migrations VALUES (?,?,?)", (version, name, time.time()))
            # jobs tenant columns (preserve existing rows)
            cols = {r[1] for r in c.execute("PRAGMA table_info(jobs)").fetchall()}
            for col, ddl in (("user_id", "INTEGER"), ("organization_id", "TEXT"), ("engine_id", "TEXT"),
                             ("storage_destination", "TEXT"), ("result_location", "TEXT")):
                if col not in cols:
                    c.execute(f"ALTER TABLE jobs ADD COLUMN {col} {ddl}")
            c.execute("CREATE INDEX IF NOT EXISTS idx_jobs_tenant ON jobs(user_id, organization_id, project_id)")
            c.commit()
        finally:
            c.close()

    def execute(self, sql, params=(), fetch=False):
        c = self.conn()
        try:
            cur = c.execute(sql, params)
            if fetch == "all":
                out = cur.fetchall()
                c.commit()
                return out
            if fetch == "one":
                out = cur.fetchone()
                c.commit()
                return out
            c.commit()
            return cur.lastrowid
        finally:
            c.close()

MIGRATIONS = [
    (1, "users", """
    CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, google_sub TEXT UNIQUE, email TEXT,
      display_name TEXT, avatar_url TEXT, account_status TEXT DEFAULT 'ACTIVE', created_at REAL, updated_at REAL, last_login_at REAL);
    CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users(lower(email)) WHERE email IS NOT NULL AND email != '';
    """),
    (2, "tokens", """
    CREATE TABLE IF NOT EXISTS tokens (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id),
      provider TEXT NOT NULL, access_token_encrypted BLOB, refresh_token_encrypted BLOB,
      token_expiry REAL, scopes TEXT, created_at REAL, updated_at REAL,
      UNIQUE(user_id, provider));
    """),
    (3, "organizations", """
    CREATE TABLE IF NOT EXISTS organizations (id TEXT PRIMARY KEY, name TEXT, owner_user_id INTEGER REFERENCES users(id),
      plan TEXT DEFAULT 'FREE', status TEXT DEFAULT 'ACTIVE', created_at REAL);
    CREATE TABLE IF NOT EXISTS memberships (organization_id TEXT REFERENCES organizations(id), user_id INTEGER REFERENCES users(id),
      role TEXT NOT NULL, status TEXT DEFAULT 'ACTIVE', created_at REAL, PRIMARY KEY (organization_id, user_id));
    """),
    (4, "projects", """
    CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, organization_id TEXT REFERENCES organizations(id),
      owner_user_id INTEGER REFERENCES users(id), name TEXT NOT NULL, engine_id TEXT DEFAULT 'blackbox',
      configuration TEXT DEFAULT '{}', storage_policy TEXT DEFAULT '{}', created_at REAL, updated_at REAL);
    CREATE INDEX IF NOT EXISTS idx_projects_org ON projects(organization_id);
    """),
    (5, "sessions", """
    CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
      organization_id TEXT, project_id TEXT, session_metadata TEXT DEFAULT '{}',
      created_at REAL, expires_at REAL);
    CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
    """),
    (6, "job_events", """
    CREATE TABLE IF NOT EXISTS job_events (id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL,
      event_type TEXT NOT NULL, payload TEXT DEFAULT '{}', timestamp REAL);
    CREATE INDEX IF NOT EXISTS idx_job_events_job ON job_events(job_id);
    -- backfill from legacy events (idempotent)
    INSERT OR IGNORE INTO job_events SELECT id, job_id, type, payload, ts FROM events;
    """),
    (7, "storage_connections", """
    CREATE TABLE IF NOT EXISTS storage_connections (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id),
      provider TEXT NOT NULL, connection_status TEXT NOT NULL, folder_id TEXT DEFAULT '', configuration TEXT DEFAULT '{}', created_at REAL,
      UNIQUE(user_id, provider));
    """),
    (8, "audit_logs", """
    CREATE TABLE IF NOT EXISTS audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, organization_id TEXT,
      action TEXT NOT NULL, resource_type TEXT, resource_id TEXT, correlation_id TEXT, timestamp REAL);
    CREATE INDEX IF NOT EXISTS idx_audit_org ON audit_logs(organization_id);
    """),
    (9, "registry", """
    CREATE TABLE IF NOT EXISTS engine_registry (engine_id TEXT PRIMARY KEY, project_name TEXT, repository TEXT,
      engine_type TEXT, engine_version TEXT, api_endpoint TEXT, capabilities TEXT DEFAULT '[]',
      health_status TEXT DEFAULT 'CONFIGURED', integration_status TEXT DEFAULT 'CONFIGURED',
      permissions TEXT DEFAULT '{}', supported_operations TEXT DEFAULT '[]', last_verified_at REAL);
    """),
    (10, "usage_plans", """
    CREATE TABLE IF NOT EXISTS plans (id TEXT PRIMARY KEY, monthly_job_limit INTEGER, monthly_storage_mb INTEGER, max_upload_mb INTEGER, concurrent_jobs INTEGER, retention_days INTEGER, max_members INTEGER);
    CREATE TABLE IF NOT EXISTS usage_metering (id INTEGER PRIMARY KEY AUTOINCREMENT, organization_id TEXT, user_id INTEGER,
      metric TEXT, amount REAL, created_at REAL);
    """),
]
