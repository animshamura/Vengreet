"""Local stand-in for Twilio's REST API. Records requests; sends nothing to any phone."""
import json, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs
LOG = []
class H(BaseHTTPRequestHandler):
    def _send(self, code, body):
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(json.dumps(body).encode())
    def do_GET(self):
        self._send(200, LOG)
    def do_POST(self):
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode()).items()}
        kind = "call" if self.path.endswith("/Calls.json") else "sms"
        sid = ("CA" if kind == "call" else "SM") + uuid.uuid4().hex
        LOG.append({"kind": kind, "sid": sid, **form})
        self._send(201, {"sid": sid, "status": "queued"})
    def log_message(self, *a): pass
ThreadingHTTPServer(("127.0.0.1", 9100), H).serve_forever()
