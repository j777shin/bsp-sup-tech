"""Short-lived, isolated demo databases keyed by a browser-session token."""
from contextlib import contextmanager
from dataclasses import dataclass
import os
import re
import sqlite3
import threading
import time
import uuid

from . import loader
from .core import DomainError, Store, require
from .service import Service


SESSION_FILES = re.compile(r"([0-9a-f]{32}\.sqlite)(?:-(?:wal|shm|journal))?")


@dataclass
class _Session:
    path: str
    store: Store
    service: Service
    lock: threading.Lock
    last_active: float


class SessionRegistry:
    def __init__(self, session_dir, idle_timeout=1800, cleanup_interval=60, clock=time.monotonic):
        require(idle_timeout > 0, 400, "INVALID_SESSION_TIMEOUT", "The session timeout must be positive.")
        require(cleanup_interval is None or cleanup_interval > 0, 400, "INVALID_CLEANUP_INTERVAL",
                "The cleanup interval must be positive.")
        self.session_dir = os.path.realpath(session_dir)
        os.makedirs(self.session_dir, exist_ok=True)
        self.idle_timeout, self.cleanup_interval, self.clock = idle_timeout, cleanup_interval, clock
        self._lock = threading.Lock()
        self._sessions = {}
        self._closed = False
        self._stop = threading.Event()
        self._template = loader.build(":memory:")
        self._remove_old_session_files()
        self._janitor = None
        if cleanup_interval is not None:
            self._janitor = threading.Thread(target=self._cleanup_loop, name="demo-session-cleanup", daemon=True)
            self._janitor.start()

    @staticmethod
    def normalize_token(value):
        try:
            return str(uuid.UUID(value))
        except (AttributeError, TypeError, ValueError):
            raise DomainError(401, "INVALID_SESSION", "Start a new demo session.")

    def _remove_database(self, path):
        for suffix in ("", "-wal", "-shm", "-journal"):
            try:
                os.remove(path + suffix)
            except FileNotFoundError:
                pass

    def _remove_old_session_files(self):
        for name in os.listdir(self.session_dir):
            match = SESSION_FILES.fullmatch(name)
            if match:
                self._remove_database(os.path.join(self.session_dir, match.group(1)))

    def _new_session(self):
        path = os.path.join(self.session_dir, f"{uuid.uuid4().hex}.sqlite")
        try:
            target = sqlite3.connect(path, isolation_level=None)
            try:
                self._template.conn.backup(target)
            finally:
                target.close()
            store = Store(path)
        except Exception:
            self._remove_database(path)
            raise
        return _Session(path, store, Service(store), threading.Lock(), self.clock())

    def _dispose(self, session):
        session.store.close()
        self._remove_database(session.path)

    @contextmanager
    def access(self, token, create=True):
        token = self.normalize_token(token)
        with self._lock:
            require(not self._closed, 503, "SESSIONS_CLOSED", "The demo session service is stopping.")
            now = self.clock()
            session = self._sessions.get(token)
            if session and now - session.last_active >= self.idle_timeout and session.lock.acquire(blocking=False):
                try:
                    if self._sessions.get(token) is session:
                        del self._sessions[token]
                        self._dispose(session)
                finally:
                    session.lock.release()
                session = None
            if session is None:
                require(create, 401, "SESSION_EXPIRED", "The demo session expired. Reload to start a fresh record.")
                session = self._new_session()
                self._sessions[token] = session
            session.lock.acquire()
            session.last_active = now
        try:
            yield session.service
        finally:
            session.last_active = self.clock()
            session.lock.release()

    def cleanup_idle(self):
        now = self.clock()
        expired = 0
        with self._lock:
            if self._closed:
                return expired
            for token, session in tuple(self._sessions.items()):
                if now - session.last_active < self.idle_timeout or not session.lock.acquire(blocking=False):
                    continue
                try:
                    if self._sessions.get(token) is session and now - session.last_active >= self.idle_timeout:
                        del self._sessions[token]
                        self._dispose(session)
                        expired += 1
                finally:
                    session.lock.release()
        return expired

    def _cleanup_loop(self):
        while not self._stop.wait(self.cleanup_interval):
            self.cleanup_idle()

    def close(self):
        if self._closed:
            return
        self._stop.set()
        if self._janitor:
            self._janitor.join()
        with self._lock:
            self._closed = True
            for session in self._sessions.values():
                session.lock.acquire()
                try:
                    self._dispose(session)
                finally:
                    session.lock.release()
            self._sessions.clear()
            self._template.close()
