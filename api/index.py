"""Vercel entry point (also runs locally: python api/index.py)."""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import service  # noqa: E402

MAX_BODY = 1_000_000


class handler(BaseHTTPRequestHandler):
    def _path(self) -> str:
        u = urlsplit(self.path)
        orig = dict(parse_qsl(u.query)).get("__p")
        return "/" + orig.lstrip("/") if orig is not None else u.path

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj):
        self._send(code, json.dumps(obj).encode(), "application/json")

    def do_GET(self):
        p = self._path()
        if p == "/api/health":
            return self._json(200, service.health())
        if p in ("/", "/index.html"):
            return self._send(200, (ROOT / "public" / "index.html").read_bytes(), "text/html; charset=utf-8")
        if p == "/samples.json":
            return self._send(200, (ROOT / "public" / "samples.json").read_bytes(), "application/json")
        self._json(404, {"error": "not found"})

    def do_POST(self):
        p = self._path()
        fn = service.ROUTES.get(p)
        if not fn:
            return self._json(404, {"error": "not found"})
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self._json(413, {"error": "request too large"})
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return self._json(400, {"error": "body is not JSON"})
        if not isinstance(body, dict):
            return self._json(400, {"error": "body must be a JSON object"})
        # who is calling, for the per-visitor AI limit; never trusted from the body
        fwd = self.headers.get("X-Forwarded-For") or self.client_address[0]
        body["_visitor"] = fwd.split(",")[0].strip()
        try:
            self._json(200, fn(body))
        except Exception as e:  # noqa: BLE001 - never leak a stack trace to the browser
            print("error", p, repr(e), file=sys.stderr)
            self._json(500, {"error": "server error; nothing was sent or applied"})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8700
    print(f"http://127.0.0.1:{port}")
    HTTPServer(("127.0.0.1", port), handler).serve_forever()
