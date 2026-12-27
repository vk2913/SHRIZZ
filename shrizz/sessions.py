"""Session isolation, signed session cookies, sliding-window IP rate limiting, and TTL cleanup for Public Mode."""
from collections import deque
from dataclasses import dataclass, field
import hashlib
import hmac
import os
import secrets
import shutil
import threading
import time

from .config import (
    DB_PATH,
    PUBLIC_MODE,
    RATE_LIMIT_PER_MIN,
    ROOT,
    SESSION_ROOT,
    SESSION_SECRET,
    SESSION_TTL_SECONDS,
    WORKERS,
)
from .dedup import DedupIndex
from .downloader import DownloadManager
from .library import LibraryManager


@dataclass
class UserSession:
    sid: str
    dedup: DedupIndex
    library: LibraryManager
    downloader: DownloadManager
    csrf_token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    last_seen: float = field(default_factory=time.time)
    root_dir: str = ""


class RateLimiter:
    """Sliding-window per-IP rate limiter."""

    def __init__(self, limit_per_min: int = RATE_LIMIT_PER_MIN):
        self.limit = max(1, limit_per_min)
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, ip: str) -> bool:
        now = time.time()
        cutoff = now - 60.0
        with self._lock:
            q = self._hits.setdefault(ip or "unknown", deque())
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True


class SessionManager:
    """Provides either one local Mac session or isolated per-visitor sessions in PUBLIC_MODE."""

    def __init__(self, public_mode: bool = PUBLIC_MODE, session_root: str = SESSION_ROOT, ttl: int = SESSION_TTL_SECONDS):
        self.public_mode = public_mode
        self.session_root = session_root
        self.ttl = ttl
        self._lock = threading.RLock()
        self._sessions: dict[str, UserSession] = {}
        self.rate_limiter = RateLimiter()
        self._local: UserSession | None = None

        if not self.public_mode:
            dedup = DedupIndex(db_path=DB_PATH, root_dir=ROOT, enable_spotlight=True)
            dedup.sync_root()
            lib = LibraryManager(ROOT)
            dm = DownloadManager(dedup, lib, root_dir=ROOT, workers=WORKERS)
            self._local = UserSession(sid="local", dedup=dedup, library=lib, downloader=dm, root_dir=ROOT)
        else:
            os.makedirs(self.session_root, exist_ok=True)
            threading.Thread(target=self._reaper_loop, daemon=True).start()

    @staticmethod
    def sign_sid(sid: str) -> str:
        sig = hmac.new(SESSION_SECRET, sid.encode("utf-8"), hashlib.sha256).hexdigest()[:20]
        return f"{sid}.{sig}"

    @staticmethod
    def verify_sid(token: str) -> str | None:
        if "." not in token:
            return None
        sid, sig = token.rsplit(".", 1)
        if not sid or not sig or not sid.isalnum():
            return None
        expected = hmac.new(SESSION_SECRET, sid.encode("utf-8"), hashlib.sha256).hexdigest()[:20]
        return sid if hmac.compare_digest(sig, expected) else None

    def get_session(self, cookie_header: str = "") -> tuple[UserSession, str | None]:
        """Return (UserSession, new_cookie_value_if_created)."""
        if not self.public_mode:
            assert self._local is not None
            return self._local, None

        sid = None
        for part in (cookie_header or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "shrizz_sid":
                sid = self.verify_sid(v)
                if sid:
                    break

        with self._lock:
            if sid and sid in self._sessions:
                sess = self._sessions[sid]
                sess.last_seen = time.time()
                return sess, None

            new_sid = secrets.token_hex(12)
            s_root = os.path.join(self.session_root, new_sid)
            files_dir = os.path.join(s_root, "files")
            os.makedirs(files_dir, exist_ok=True)
            dedup = DedupIndex(db_path=os.path.join(s_root, "index.db"), root_dir=files_dir, enable_spotlight=False)
            lib = LibraryManager(files_dir)
            dm = DownloadManager(dedup, lib, root_dir=files_dir, workers=WORKERS)
            sess = UserSession(sid=new_sid, dedup=dedup, library=lib, downloader=dm, root_dir=files_dir)
            self._sessions[new_sid] = sess
            return sess, self.sign_sid(new_sid)

    def _reaper_loop(self) -> None:
        while True:
            time.sleep(120)
            self.cleanup_expired()

    def cleanup_expired(self) -> int:
        if not self.public_mode:
            return 0
        now = time.time()
        removed = 0
        with self._lock:
            expired = [
                sid
                for sid, s in self._sessions.items()
                if (now - s.last_seen) > self.ttl and not s.downloader.is_active()
            ]
            for sid in expired:
                sess = self._sessions.pop(sid)
                try:
                    sess.dedup.close()
                except Exception:
                    pass
                shutil.rmtree(os.path.join(self.session_root, sid), ignore_errors=True)
                removed += 1
        return removed
