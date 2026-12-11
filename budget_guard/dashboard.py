"""Tiny stdlib server: GET / serves the meter page, GET /api/state returns JSON."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .guard import Ledger, summarize

HERE = os.path.dirname(os.path.abspath(__file__))


def make_handler(ledger_path: str):
    ledger = Ledger(ledger_path)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # quiet
            pass

        def _send(self, code, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.startswith("/api/state"):
                body = json.dumps(summarize(ledger.events())).encode()
                return self._send(200, body, "application/json")
            if self.path in ("/", "/index.html"):
                with open(os.path.join(HERE, "dashboard.html"), "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            self._send(404, b"not found", "text/plain")

    return H


def serve(ledger_path: str, port: int = 8765):
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(ledger_path))
    print(f"Dashboard: http://127.0.0.1:{port}  (ledger: {ledger_path})")
    srv.serve_forever()
