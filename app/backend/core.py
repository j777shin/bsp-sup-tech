"""SQLite supervisory record: versioned resources, immutable records, an append-only audit log,
and idempotent command receipts.

Adapted from the main prototype's app/backend/core.py (commit fa6b056): the same resource,
audit and command tables and triggers, trimmed to what this prototype uses, plus a table of
FRP return values so indicators can be computed from account lines. Standard library only.
"""
import contextlib
import datetime as dt
import hashlib
import json
import pathlib
import sqlite3


class DomainError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def require(condition, status, code, message):
    if not condition:
        raise DomainError(status, code, message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def wall_now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


SCHEMA = """
CREATE TABLE IF NOT EXISTS resources(
  kind TEXT NOT NULL, id TEXT PRIMARY KEY, institution_id TEXT,
  revision INTEGER NOT NULL CHECK(revision>0), immutable INTEGER NOT NULL DEFAULT 0 CHECK(immutable IN(0,1)),
  data TEXT NOT NULL CHECK(json_valid(data)));
CREATE INDEX IF NOT EXISTS resource_scope ON resources(kind, institution_id);
CREATE TRIGGER IF NOT EXISTS immutable_update BEFORE UPDATE ON resources WHEN OLD.immutable=1
  BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RESOURCE'); END;
CREATE TRIGGER IF NOT EXISTS immutable_delete BEFORE DELETE ON resources WHEN OLD.immutable=1
  BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RESOURCE'); END;
CREATE TABLE IF NOT EXISTS return_values(
  submission_id TEXT NOT NULL, line_id TEXT NOT NULL, value INTEGER NOT NULL, PRIMARY KEY(submission_id, line_id));
CREATE TRIGGER IF NOT EXISTS values_no_update BEFORE UPDATE ON return_values
  BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RETURN'); END;
CREATE TRIGGER IF NOT EXISTS values_no_delete BEFORE DELETE ON return_values
  BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RETURN'); END;
CREATE TABLE IF NOT EXISTS audit(
  sequence INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, wall_time TEXT, actor_id TEXT NOT NULL,
  action TEXT NOT NULL, subject TEXT NOT NULL, institution_id TEXT, reason TEXT,
  details TEXT NOT NULL CHECK(json_valid(details)), source TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'APPEND_ONLY_AUDIT'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'APPEND_ONLY_AUDIT'); END;
CREATE TABLE IF NOT EXISTS commands(
  actor_id TEXT NOT NULL, method TEXT NOT NULL, resource_id TEXT NOT NULL, command_key TEXT NOT NULL,
  payload_hash TEXT NOT NULL, result TEXT NOT NULL CHECK(json_valid(result)), recorded_at TEXT NOT NULL,
  PRIMARY KEY(actor_id, method, resource_id, command_key));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class Store:
    def __init__(self, path):
        self.path = str(path)
        if self.path != ":memory:":
            pathlib.Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, timeout=20, isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout=20000")
        if self.path != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self.audit_source = "app"  # "seed" while the loader replays the seeded history

    @contextlib.contextmanager
    def transaction(self):
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield self
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise

    def close(self):
        self.conn.close()

    @staticmethod
    def _row(row):
        if row is None:
            return None
        return {**json.loads(row["data"]), "id": row["id"], "institutionId": row["institution_id"], "revision": row["revision"]}

    def get(self, kind, resource_id):
        return self._row(self.conn.execute("SELECT * FROM resources WHERE kind=? AND id=?", (kind, resource_id)).fetchone())

    def list(self, kind, institution_id=None):
        query, params = "SELECT * FROM resources WHERE kind=?", [kind]
        if institution_id is not None:
            query += " AND institution_id=?"
            params.append(institution_id)
        return [self._row(r) for r in self.conn.execute(query + " ORDER BY id", params)]

    def create(self, kind, resource_id, institution_id, data, immutable=False):
        content = {k: v for k, v in data.items() if k not in ("id", "institutionId", "revision")}
        try:
            self.conn.execute("INSERT INTO resources VALUES(?,?,?,?,?,?)",
                              (kind, resource_id, institution_id, 1, int(immutable), canonical(content)))
        except sqlite3.IntegrityError as exc:
            raise DomainError(409, "RESOURCE_CONFLICT", f"{kind} {resource_id} already exists.") from exc
        return self.get(kind, resource_id)

    def save(self, kind, resource_id, data, expected_revision):
        old = self.get(kind, resource_id)
        require(old, 404, "NOT_FOUND", f"{kind} {resource_id} not found.")
        require(old["revision"] == expected_revision, 412, "STALE_REVISION",
                "Someone changed this record since you loaded it. Reload and try again.")
        content = {k: v for k, v in data.items() if k not in ("id", "institutionId", "revision")}
        try:
            self.conn.execute("UPDATE resources SET data=?, revision=revision+1 WHERE kind=? AND id=?",
                              (canonical(content), kind, resource_id))
        except sqlite3.IntegrityError as exc:
            raise DomainError(409, "IMMUTABLE_RESOURCE", "This record is immutable.") from exc
        return self.get(kind, resource_id)

    def audit(self, at, actor_id, action, subject, institution_id=None, reason=None, details=None, source=None):
        source = source or self.audit_source
        self.conn.execute(
            "INSERT INTO audit(at,wall_time,actor_id,action,subject,institution_id,reason,details,source) VALUES(?,?,?,?,?,?,?,?,?)",
            (at, wall_now() if source == "app" else None, actor_id, action, subject, institution_id, reason,
             canonical(details or {}), source))

    def audit_rows(self, subjects=None):
        rows = self.conn.execute("SELECT * FROM audit ORDER BY sequence").fetchall()
        out = [{**dict(r), "details": json.loads(r["details"])} for r in rows]
        return [r for r in out if subjects is None or r["subject"] in subjects]

    def command(self, actor_id, method, resource_id, key, payload, perform):
        """Run perform() once per (actor, method, resource, key); a replay returns the first result."""
        require(isinstance(key, str) and 8 <= len(key) <= 80, 428, "IDEMPOTENCY_KEY_REQUIRED",
                "Send an Idempotency-Key header with each command.")
        payload_hash = digest(payload)
        row = self.conn.execute("SELECT payload_hash, result FROM commands WHERE actor_id=? AND method=? AND resource_id=? "
                                "AND command_key=?", (actor_id, method, resource_id, key)).fetchone()
        if row:
            require(row["payload_hash"] == payload_hash, 409, "IDEMPOTENCY_KEY_REUSED",
                    "This key was already used for a different request.")
            return {**json.loads(row["result"]), "replayed": True}
        with self.transaction():
            result = perform()
            self.conn.execute("INSERT INTO commands VALUES(?,?,?,?,?,?,?)",
                              (actor_id, method, resource_id, key, payload_hash, canonical(result), wall_now()))
        return result

    def setting(self, key, default=None):
        row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self, key, value):
        self.conn.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                          (key, canonical(value)))

    def values(self, submission_id):
        return {r["line_id"]: r["value"] for r in
                self.conn.execute("SELECT line_id, value FROM return_values WHERE submission_id=?", (submission_id,))}


def holder_names(names, label):
    """" (Lara, Ramon)" after a role label, or nothing when the holders' names only repeat the label."""
    shown = [n for n in names if n.lower() != label.lower()]
    return f" ({', '.join(shown)})" if shown else ""
