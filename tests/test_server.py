from http.server import ThreadingHTTPServer
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from shrizz.server import make_handler
from shrizz.sessions import RateLimiter, SessionManager


class TestPublicAndSecurity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sessions = SessionManager(public_mode=True, session_root=self.tmp.name, ttl=3600)
        self.sessions.rate_limiter = RateLimiter(limit_per_min=2)
        handler = make_handler(self.sessions, lan_mode=True, public_mode=True)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def _req(self, path, method="GET", body=None, headers=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=body, method=method, headers=headers or {})
        return urllib.request.urlopen(req, timeout=5)

    def test_public_sessions_isolated_and_rate_limited(self):
        with self._req("/") as r:
            cookie1 = r.headers.get("Set-Cookie").split(";")[0]
            html1 = r.read().decode()
            csrf1 = html1.split('name="csrf-token" content="')[1].split('"')[0]

        with self._req("/") as r2:
            cookie2 = r2.headers.get("Set-Cookie").split(";")[0]
            self.assertNotEqual(cookie1, cookie2)

        # /reveal-file disabled in public mode
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._req(
                "/reveal-file",
                method="POST",
                body=b'{"i":0}',
                headers={"Content-Type": "application/json", "X-CSRF-Token": csrf1, "Cookie": cookie1},
            )
        self.assertEqual(ctx.exception.code, 403)

        # Rate limit blocks 3rd /retry within 60s (limit_per_min=2)
        for _ in range(2):
            with self._req("/retry", method="POST", body=b'{"all":true}', headers={"Content-Type": "application/json", "X-CSRF-Token": csrf1, "Cookie": cookie1}) as rr:
                self.assertEqual(rr.status, 200)
        with self.assertRaises(urllib.error.HTTPError) as ctx2:
            self._req("/retry", method="POST", body=b'{"all":true}', headers={"Content-Type": "application/json", "X-CSRF-Token": csrf1, "Cookie": cookie1})
        self.assertEqual(ctx2.exception.code, 429)

    def test_share_info_and_ping(self):
        with self._req("/ping") as r:
            self.assertEqual(r.read().decode(), "SHRIZZ ok")
        with self._req("/share-info") as r:
            info = json.loads(r.read().decode())
            self.assertTrue(info["public"])
            self.assertIn(f"127.0.0.1:{self.port}", info["url"])


if __name__ == "__main__":
    unittest.main()
