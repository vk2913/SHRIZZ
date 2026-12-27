"""Hardened ThreadingHTTPServer supporting Public Multi-User Mode and Personal Mac Mode."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
import shutil
import subprocess
import tempfile
from urllib.parse import parse_qs, quote, unquote, urlparse
import zipfile

from .config import (
    KEY,
    LAN,
    MAX_INPUT_LINES,
    MAX_POST_BYTES,
    PUBLIC_MODE,
    STATIC_DIR,
    sanitize_folder,
)
from .downloader import diagnose
from .sessions import SessionManager

CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "frame-src https://www.youtube.com https://www.youtube-nocookie.com; "
    "img-src 'self' data:; "
    "media-src 'self' blob:; "
    "connect-src 'self'"
)


def make_handler(
    sessions: SessionManager,
    lan_mode: bool = LAN,
    lan_key: str = KEY,
    public_mode: bool = PUBLIC_MODE,
    share_url_provider=None,
):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _security_headers(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "SAMEORIGIN")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("Content-Security-Policy", CSP)

        def send_text(self, body: str, ctype: str = "text/html", code: int = 200, extra: tuple = ()):
            data = body.encode("utf-8")
            self.send_response(code)
            for k, v in extra:
                self.send_header(k, v)
            self._security_headers()
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def send_json(self, obj, code: int = 200, extra: tuple = ()):
            self.send_text(json.dumps(obj), "application/json", code=code, extra=extra)

        def _host_name(self) -> str:
            return (self.headers.get("Host") or "").split(":")[0].lower()

        def _is_proxied(self) -> bool:
            return bool(self.headers.get("X-Forwarded-For") or self.headers.get("CF-Connecting-IP"))

        def _client_ip(self) -> str:
            xff = self.headers.get("CF-Connecting-IP") or self.headers.get("X-Forwarded-For") or ""
            if xff:
                return xff.split(",")[0].strip()
            return self.client_address[0] if self.client_address else "unknown"

        def _is_localhost(self) -> bool:
            if public_mode or self._is_proxied():
                return False
            client_ip = self.client_address[0] if self.client_address else ""
            return client_ip in ("127.0.0.1", "::1") and self._host_name() in ("localhost", "127.0.0.1")

        def gate(self, q: dict) -> tuple[bool, list]:
            if public_mode:
                return True, []
            if self._is_localhost():
                return True, []
            if lan_mode:
                cookies = [c.strip() for c in (self.headers.get("Cookie") or "").split(";")]
                if ("k=" + lan_key) in cookies:
                    return True, []
                if q.get("key", [""])[0] == lan_key:
                    return True, [("Set-Cookie", f"k={lan_key}; Path=/; HttpOnly; SameSite=Strict")]
            return False, []

        def _check_origin_and_csrf(self, expected_csrf: str) -> bool:
            origin = self.headers.get("Origin")
            if origin:
                orig_host = (urlparse(origin).hostname or "").lower()
                fwd_host = (self.headers.get("X-Forwarded-Host") or "").split(":")[0].lower()
                allowed_hosts = {self._host_name()}
                if fwd_host:
                    allowed_hosts.add(fwd_host)
                if orig_host not in allowed_hosts and not (self._is_proxied() and orig_host.endswith(".trycloudflare.com")):
                    return False
            token = self.headers.get("X-CSRF-Token") or ""
            return token == expected_csrf

        def serve_static(self, filename: str):
            allowed = {
                "app.css": "text/css",
                "app.js": "application/javascript",
                "crtwarp.js": "application/javascript",
                "neonglyphs.js": "application/javascript",
                "qr.js": "application/javascript",
            }
            if filename not in allowed:
                return self.send_text("Not found", "text/plain", 404)
            path = os.path.join(STATIC_DIR, filename)
            if not os.path.isfile(path):
                return self.send_text("Not found", "text/plain", 404)
            with open(path, encoding="utf-8") as f:
                self.send_text(f.read(), allowed[filename])

        def serve_file(self, path: str, dl: bool = False):
            size = os.path.getsize(path)
            start, end, code = 0, max(0, size - 1), 200
            rg = self.headers.get("Range") or ""
            if rg.startswith("bytes=") and size > 0:
                a, _, b = rg[6:].partition("-")
                if a.isdigit():
                    start = int(a)
                    if start >= size:
                        self.send_response(416)
                        self.send_header("Content-Range", f"bytes */{size}")
                        self.end_headers()
                        return
                    code = 206
                    if b.isdigit():
                        end = min(int(b), size - 1)
                    if end < start:
                        end = size - 1
            self.send_response(code)
            self._security_headers()
            self.send_header("Content-Type", "audio/mpeg")
            if dl:
                self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(os.path.basename(path)))
            self.send_header("Accept-Ranges", "bytes")
            length = max(0, end - start + 1) if size > 0 else 0
            self.send_header("Content-Length", str(length))
            if code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if size == 0:
                return
            with open(path, "rb") as f:
                f.seek(start)
                n = length
                while n > 0:
                    chunk = f.read(min(65536, n))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    n -= len(chunk)

        def serve_zip(self, lib, folder: str):
            fs = lib.folder_files(folder)
            if fs is None:
                return self.send_text("Not found", "text/plain", 404)
            with tempfile.TemporaryFile() as tmp:
                with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
                    for f in fs:
                        fp = lib.track_path(folder, f)
                        if fp:
                            z.write(fp, f)
                size = tmp.tell()
                tmp.seek(0)
                self.send_response(200)
                self._security_headers()
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(size))
                self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(folder + ".zip"))
                self.end_headers()
                shutil.copyfileobj(tmp, self.wfile)

        def do_GET(self):
            u = urlparse(self.path)
            q, p = parse_qs(u.query), unquote(u.path)
            if p == "/ping":
                return self.send_text("SHRIZZ ok", "text/plain")
            ok, extra = self.gate(q)
            if not ok:
                return self.send_text("Forbidden", "text/plain", 403)

            sess, sid_cookie = sessions.get_session(self.headers.get("Cookie") or "")
            if sid_cookie:
                extra.append(("Set-Cookie", f"shrizz_sid={sid_cookie}; Path=/; HttpOnly; SameSite=Lax"))
            dm, lib = sess.downloader, sess.library

            try:
                if p == "/status":
                    snap = dm.snapshot()
                    snap["public"] = public_mode
                    snap["is_local"] = self._is_localhost()
                    self.send_json(snap, extra=tuple(extra))
                elif p == "/lib":
                    self.send_json(lib.list_folders(force=q.get("refresh") == ["1"]), extra=tuple(extra))
                elif p == "/check":
                    self.send_json(diagnose(), extra=tuple(extra))
                elif p == "/share-info":
                    url = share_url_provider() if share_url_provider else ""
                    if not url:
                        proto = "https" if self._is_proxied() else "http"
                        host_hdr = self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "localhost:8765"
                        url = f"{proto}://{host_hdr}/" if public_mode else f"{proto}://{host_hdr}/?key={lan_key}"
                    self.send_json({"url": url, "public": public_mode}, extra=tuple(extra))
                elif p == "/alts":
                    try:
                        snap = dm.snapshot()
                        it = snap["items"][int(q.get("i", ["-1"])[0])]
                        res = [c for c in dm.cands(it["query"]) if c["vid"] != it.get("vid")][:4]
                        seen = {c["vid"] for c in res} | {it.get("vid")}
                        res += [c for c in dm.cands_video(it["query"]) if c["vid"] not in seen][:4]
                        if it.get("vid"):
                            res.insert(0, {"vid": it["vid"], "label": it.get("found") or it["query"], "dur": "", "cur": True})
                    except Exception:
                        res = []
                    self.send_json(res, extra=tuple(extra))
                elif p == "/dup":
                    try:
                        idx = int(q.get("i", ["-1"])[0])
                        it = dm.snapshot()["items"][idx]
                        dp = it.get("dup_path") or ""
                        if dp and dp.lower().endswith(".mp3") and os.path.isfile(dp) and (not public_mode or dp.startswith(os.path.realpath(sess.root_dir) + os.sep)):
                            self.serve_file(dp, q.get("dl") == ["1"])
                        else:
                            self.send_text("Not found", "text/plain", 404)
                    except Exception:
                        self.send_text("Not found", "text/plain", 404)
                elif p.startswith("/static/"):
                    self.serve_static(p[8:])
                elif p.startswith("/zip/"):
                    self.serve_zip(lib, p[5:])
                elif p.startswith("/f/"):
                    folder, _, fn = p[3:].partition("/")
                    f = lib.track_path(folder, fn)
                    if f:
                        self.serve_file(f, q.get("dl") == ["1"])
                    else:
                        self.send_text("Not found", "text/plain", 404)
                elif p.startswith("/m/"):
                    files = lib.folder_files(p[3:])
                    if files is None:
                        return self.send_text("Not found", "text/plain", 404)
                    with open(os.path.join(STATIC_DIR, "mobile.html"), encoding="utf-8") as mf:
                        html = mf.read()
                    safe_json = lambda o: json.dumps(o).replace("</", "<\\/")
                    self.send_text(html.replace("__F__", safe_json(files)).replace("__D__", safe_json(p[3:])), extra=tuple(extra))
                else:
                    with open(os.path.join(STATIC_DIR, "index.html"), encoding="utf-8") as hf:
                        html = (
                            hf.read()
                            .replace("__CSRF__", sess.csrf_token)
                            .replace("__MODE_BADGE__", "PUBLIC" if public_mode else "320K")
                        )
                    self.send_text(html, extra=tuple(extra))
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_POST(self):
            if not self.gate({})[0]:
                return self.send_text("Forbidden", "text/plain", 403)
            sess, _ = sessions.get_session(self.headers.get("Cookie") or "")
            if not self._check_origin_and_csrf(sess.csrf_token):
                return self.send_json({"ok": False, "msg": "Invalid CSRF token or Origin."}, code=403)

            raw_len = self.headers.get("Content-Length", "0")
            if not raw_len.isdigit():
                return self.send_json({"ok": False, "msg": "Invalid Content-Length."}, code=400)
            n = int(raw_len)
            if n > MAX_POST_BYTES:
                return self.send_json({"ok": False, "msg": "Request too large."}, code=413)
            try:
                raw_body = self.rfile.read(n) if n > 0 else b"{}"
                d = json.loads(raw_body.decode("utf-8"))
                if not isinstance(d, dict):
                    raise ValueError("Expected JSON object")
            except Exception:
                return self.send_json({"ok": False, "msg": "Invalid JSON body."}, code=400)

            dm, lib, dedup = sess.downloader, sess.library, sess.dedup
            path = urlparse(self.path).path

            if path == "/refresh":
                count = dedup.sync_root()
                lib.invalidate()
                return self.send_json({"ok": True, "count": count})

            if path == "/alt":
                vid = str(d.get("vid", ""))
                snap = dm.snapshot()
                if not snap["folder"] or not re.fullmatch(r"[\w-]{6,20}", vid):
                    return self.send_json({"ok": False})
                dm.download_alt(vid, str(d.get("label", vid)))
                return self.send_json({"ok": True})

            if path in ("/delete", "/deletefolder"):
                folder, fn = str(d.get("folder", "")), str(d.get("file", ""))
                can_delete = public_mode or self._is_localhost()
                if not can_delete or not lib.folder_exists(folder):
                    return self.send_json({"ok": False}, code=403 if not can_delete else 200)
                ok = lib.delete_track(folder, fn, dedup) if path == "/delete" else lib.delete_folder(folder, dedup)
                return self.send_json({"ok": ok})

            if path == "/reveal":
                folder = str(d.get("folder", ""))
                if self._is_localhost() and lib.folder_exists(folder):
                    try:
                        subprocess.Popen(["open", os.path.join(lib.root_dir, folder)])
                    except OSError:
                        pass
                return self.send_json({"ok": True})

            if path == "/reveal-file":
                if not self._is_localhost():
                    return self.send_json({"ok": False}, code=403)
                idx = d.get("i")
                snap = dm.snapshot()
                if isinstance(idx, int) and 0 <= idx < len(snap["items"]):
                    dp = snap["items"][idx].get("dup_path") or ""
                    if dp and os.path.isfile(dp):
                        try:
                            subprocess.Popen(["open", "-R", dp])
                            return self.send_json({"ok": True})
                        except OSError:
                            pass
                return self.send_json({"ok": False})

            if path == "/retry":
                if public_mode and not sessions.rate_limiter.allow(self._client_ip()):
                    return self.send_json({"ok": False, "msg": "Rate limit reached. Wait a moment."}, code=429)
                if dm.is_active():
                    return self.send_json({"ok": False})
                snap = dm.snapshot()
                its = snap["items"]
                if d.get("all"):
                    indices = list(range(len(its)))
                elif isinstance(d.get("i"), int):
                    indices = [d["i"]]
                else:
                    indices = []
                return self.send_json({"ok": dm.retry_items(indices)})

            if path == "/start":
                if public_mode and not sessions.rate_limiter.allow(self._client_ip()):
                    return self.send_json({"msg": "Too many requests. Please wait a minute before starting another batch."}, code=429)
                if dm.is_active():
                    return self.send_json({"msg": "Already running, please wait."})
                songs = [s.strip() for s in str(d.get("songs", "")).splitlines() if s.strip()][:MAX_INPUT_LINES]
                if not songs:
                    return self.send_json({"msg": "Paste at least one song or link."})
                folder = sanitize_folder(d.get("folder", ""))
                dm.start_batch(songs, folder)
                dest = "your browser library" if public_mode else os.path.join(sess.root_dir, folder)
                return self.send_json({"msg": f"Started. Saving 320kbps MP3s to {dest}"})

            return self.send_json({"ok": False, "msg": "Unknown endpoint."}, code=404)

    return Handler


def run_server(port: int, lan: bool, handler_cls):
    ThreadingHTTPServer.allow_reuse_address = True
    server = ThreadingHTTPServer(("0.0.0.0" if lan else "127.0.0.1", port), handler_cls)
    server.serve_forever()
