"""Transactional SQLite document aggregates with immutable records and command receipts."""
import contextlib
import datetime as dt
import hashlib
import json
import pathlib
import sqlite3
import uuid


class DomainError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def require(condition, status, code, message):
    if not condition:
        raise DomainError(status, code, message)


def uid(prefix):
    return prefix + '-' + uuid.uuid4().hex[:16]


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def utc_now():
    return dt.datetime.now(dt.timezone.utc).isoformat().replace('+00:00', 'Z')


class Store:
    def __init__(self, path):
        self.path = str(path)
        if self.path != ':memory:':
            pathlib.Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, timeout=20, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute('PRAGMA foreign_keys=ON')
        self.conn.execute('PRAGMA busy_timeout=20000')
        self.conn.execute('PRAGMA journal_mode=WAL')
        self.initialize()

    def initialize(self):
        self.conn.executescript('''
        CREATE TABLE IF NOT EXISTS migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS resources(
          kind TEXT NOT NULL, id TEXT PRIMARY KEY, institution_id TEXT,
          revision INTEGER NOT NULL CHECK(revision>0), immutable INTEGER NOT NULL DEFAULT 0 CHECK(immutable IN(0,1)),
          data TEXT NOT NULL CHECK(json_valid(data)), created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS resource_scope ON resources(institution_id,kind);
        CREATE TRIGGER IF NOT EXISTS immutable_update BEFORE UPDATE ON resources WHEN OLD.immutable=1
          BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RESOURCE'); END;
        CREATE TRIGGER IF NOT EXISTS immutable_delete BEFORE DELETE ON resources WHEN OLD.immutable=1
          BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RESOURCE'); END;
        CREATE TABLE IF NOT EXISTS audit(
          sequence INTEGER PRIMARY KEY AUTOINCREMENT, recorded_at TEXT NOT NULL, actor_id TEXT NOT NULL,
          action TEXT NOT NULL, kind TEXT NOT NULL, resource_id TEXT NOT NULL,
          institution_id TEXT, reason TEXT, details TEXT NOT NULL CHECK(json_valid(details)));
        CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
          BEGIN SELECT RAISE(ABORT,'APPEND_ONLY_AUDIT'); END;
        CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
          BEGIN SELECT RAISE(ABORT,'APPEND_ONLY_AUDIT'); END;
        CREATE TABLE IF NOT EXISTS outbox(
          id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, dedupe_key TEXT NOT NULL,
          institution_id TEXT, payload TEXT NOT NULL CHECK(json_valid(payload)), created_at TEXT NOT NULL,
          processed_at TEXT, UNIQUE(kind,dedupe_key));
        CREATE TABLE IF NOT EXISTS commands(
          actor_id TEXT NOT NULL, method TEXT NOT NULL, resource_id TEXT NOT NULL, command_key TEXT NOT NULL,
          payload_hash TEXT NOT NULL, result TEXT NOT NULL CHECK(json_valid(result)), recorded_at TEXT NOT NULL,
          PRIMARY KEY(actor_id,method,resource_id,command_key));
        CREATE TABLE IF NOT EXISTS sessions(
          token_hash TEXT PRIMARY KEY, identity_id TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        ''')
        self.conn.execute('INSERT OR IGNORE INTO migrations VALUES(1,?)', (utc_now(),))

    @contextlib.contextmanager
    def transaction(self):
        self.conn.execute('BEGIN IMMEDIATE')
        try:
            yield self
            self.conn.execute('COMMIT')
        except BaseException:
            self.conn.execute('ROLLBACK')
            raise

    def close(self):
        self.conn.close()

    def _row(self, row):
        if row is None:
            return None
        data = json.loads(row['data'])
        return {**data, 'id': row['id'], 'institutionId': row['institution_id'], 'revision': row['revision']}

    def get(self, kind, resource_id):
        return self._row(self.conn.execute('SELECT * FROM resources WHERE kind=? AND id=?', (kind, resource_id)).fetchone())

    def lookup(self, resource_id):
        row = self.conn.execute('SELECT * FROM resources WHERE id=?', (resource_id,)).fetchone()
        return (row['kind'], self._row(row)) if row else (None, None)

    def list(self, kind, institution_id=None):
        query, params = 'SELECT * FROM resources WHERE kind=?', [kind]
        if institution_id is not None:
            query += ' AND institution_id=?'
            params.append(institution_id)
        return [self._row(r) for r in self.conn.execute(query + ' ORDER BY rowid', params)]

    def create(self, kind, resource_id, institution_id, data, immutable=False):
        require(isinstance(data, dict), 422, 'VALIDATION_ERROR', 'Resource must be an object.')
        try:
            self.conn.execute('INSERT INTO resources VALUES(?,?,?,?,?,?,?,?)',
                (kind, resource_id, institution_id, 1, int(immutable), canonical(data), utc_now(), utc_now()))
        except sqlite3.IntegrityError as exc:
            raise DomainError(409, 'RESOURCE_CONFLICT', 'Resource already exists or violates a storage constraint.') from exc
        return self.get(kind, resource_id)

    def save(self, kind, resource_id, data):
        old = self.get(kind, resource_id)
        require(old, 404, 'NOT_FOUND', 'Resource not found.')
        content = {k:v for k,v in data.items() if k not in ('id','institutionId','revision')}
        try:
            self.conn.execute('UPDATE resources SET data=?,revision=revision+1,updated_at=? WHERE kind=? AND id=?',
                              (canonical(content), utc_now(), kind, resource_id))
        except sqlite3.IntegrityError as exc:
            raise DomainError(409, 'IMMUTABLE_RESOURCE', 'This record is immutable.') from exc
        return self.get(kind, resource_id)

    def audit(self, actor, action, kind, resource_id, institution_id, reason=None, details=None):
        self.conn.execute('INSERT INTO audit(recorded_at,actor_id,action,kind,resource_id,institution_id,reason,details) VALUES(?,?,?,?,?,?,?,?)',
            (utc_now(), actor['id'], action, kind, resource_id, institution_id, reason, canonical(details or {})))

    def outbox(self, kind, key, institution_id, payload):
        self.conn.execute('INSERT OR IGNORE INTO outbox(kind,dedupe_key,institution_id,payload,created_at) VALUES(?,?,?,?,?)',
            (kind,key,institution_id,canonical(payload),utc_now()))

    def setting(self, key, default=None):
        row = self.conn.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self, key, value):
        self.conn.execute('INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key,canonical(value)))
