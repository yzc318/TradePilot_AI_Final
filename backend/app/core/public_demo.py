"""Isolated, short-lived anonymous review workspaces; never open the team database."""
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic, time
import secrets
import shutil
import sqlite3
from contextlib import closing
from sqlalchemy.engine import make_url

from app.core.database import Database
from app.core.errors import AppError
from app.core.initialize import initialize_database

COOKIE = "tradepilot_review"
MAX_REQUEST_BYTES = 256 * 1024
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

@dataclass
class Workspace:
    database: Database
    path: Path
    expires: float
    active: int = 0
    requests: deque = field(default_factory=deque)
    writes: int = 0

def limited(message):
    return AppError(message, 429, "PUBLIC_DEMO_RATE_LIMIT", retryable=True)

class DemoSessions:
    """Single-replica design, bounded workspaces, random server-side tokens."""
    def __init__(self, settings):
        self.settings = settings
        self.directory = TemporaryDirectory(prefix="tradepilot-review-")
        self.root = Path(self.directory.name)
        self.lock = Lock()
        self.sessions = {}
        self.requests = deque()
        self.new_sessions = deque()
        self.template_path = self.root / "template.sqlite3"
        self.template = Database(f"sqlite:///{self.template_path.as_posix()}")
        try:
            initialize_database(self.template, True)
            self.template.dispose()
        except Exception:
            self.template.dispose()
            self.directory.cleanup()
            raise

    def _drop(self, key):
        entry = self.sessions.pop(key)
        entry.database.dispose()
        for path in self.root.glob(entry.path.name + "*"):
            path.unlink(missing_ok=True)

    @staticmethod
    def _take(events, now, count):
        while events and events[0] <= now - 60:
            events.popleft()
        if len(events) >= count:
            return False
        events.append(now)
        return True

    def acquire(self, token, method):
        now = monotonic()
        with self.lock:
            for key, entry in list(self.sessions.items()):
                if entry.expires <= now and not entry.active:
                    self._drop(key)
            if not self._take(self.requests, now, 600):
                raise limited("公开体验请求过多，请稍后再试。")
            entry = self.sessions.get(token)
            new = entry is None or entry.expires <= now
            if new:
                if len(self.sessions) >= self.settings.public_demo_max_sessions:
                    raise limited("当前体验人数较多，请稍后再试。")
                if not self._take(self.new_sessions, now, 20):
                    raise limited("新体验会话过多，请稍后再试。")
                token = secrets.token_urlsafe(32)
                path = self.root / (token + ".sqlite3")
                shutil.copyfile(self.template_path, path)
                database = Database(f"sqlite:///{path.as_posix()}")
                entry = Workspace(database, path, now + self.settings.public_demo_session_seconds)
                self.sessions[token] = entry
            if entry.active >= 4 or not self._take(entry.requests, now, 90):
                raise limited("操作过于频繁，请稍后再试。")
            if method in WRITE_METHODS:
                if entry.writes >= 200:
                    raise limited("本次体验的操作额度已用完，请在会话到期后重新体验。")
                entry.writes += 1
            entry.active += 1
            return token, entry, new

    def release(self, entry):
        with self.lock:
            entry.active -= 1

    def close(self):
        with self.lock:
            for key in list(self.sessions):
                self._drop(key)
            self.template.dispose()
            self.directory.cleanup()

# All workspaces share one rolling external-call ledger outside the disposable
# workspace directory. A new browser cannot reset the external call budget.
def take_external_budget(settings, kind, maximum):
    if not settings.cloud_demo_public:
        return True
    if maximum <= 0:
        return False
    try:
        directory = Path(make_url(settings.database_url).database).parent
        directory.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(directory / "public_review_usage.sqlite3", timeout=1.0)) as con:
            con.execute("CREATE TABLE IF NOT EXISTS attempts (kind TEXT NOT NULL, ts REAL NOT NULL)")
            con.execute("BEGIN IMMEDIATE")
            now = time()
            con.execute("DELETE FROM attempts WHERE ts <= ?", (now - 86400,))
            count = con.execute("SELECT COUNT(*) FROM attempts WHERE kind=?", (kind,)).fetchone()[0]
            if count >= maximum:
                con.rollback()
                return False
            con.execute("INSERT INTO attempts VALUES (?, ?)", (kind, now))
            con.commit()
            return True
    except (OSError, sqlite3.Error, ValueError):
        return False

class PublicBodyLimit:
    """Bound write payloads before parsing; replay original body to FastAPI."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in WRITE_METHODS:
            return await self.app(scope, receive, send)
        chunks = bytearray()
        while True:
            event = await receive()
            if event["type"] == "http.disconnect":
                return
            chunks.extend(event.get("body", b""))
            if len(chunks) > MAX_REQUEST_BYTES:
                from starlette.responses import JSONResponse
                from app.core.responses import failure
                response = JSONResponse(
                    failure("PUBLIC_DEMO_BODY_TOO_LARGE", "演示请求过大，请缩短内容。", request_id=""),
                    status_code=413,
                )
                return await response(scope, receive, send)
            if not event.get("more_body", False):
                break
        delivered = False
        async def replay():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": bytes(chunks), "more_body": False}
            return await receive()
        return await self.app(scope, replay, send)
