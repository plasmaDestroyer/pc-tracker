"""Tiny always-on HTTP server for report.html (stdlib only).

Serves ONLY the report, never the repo — so prices.db / .git / config stay private. The
file is read fresh on each request, so the daily `run` regen shows up with no restart.
Pair with deploy/pctracker-web.service to keep it up. The daily refresh stays the job of
pctracker.timer; this process only serves."""
import http.server
import os

from .core import ROOT

_OK_PATHS = ("/", "/index.html", "/report.html")


def _status(path, exists):
    """Route decision, pure so it's testable without a socket. -> HTTP status int."""
    if path not in _OK_PATHS:
        return 404
    return 200 if exists else 503


def serve(host=None, port=None):
    report = ROOT / "report.html"
    host = host or os.environ.get("PCTRACKER_WEB_HOST", "127.0.0.1")
    port = int(port or os.environ.get("PCTRACKER_WEB_PORT", 8137))

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            code = _status(self.path, report.exists())
            if code != 200:
                msg = (b"not found" if code == 404 else
                       b"report.html not generated yet - run `python3 -m pctracker run`")
                self.send_error(code, msg.decode())
                return
            body = report.read_bytes()  # fresh each request -> daily regen shows live
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):  # stay quiet; systemd/journal captures nothing noisy
            pass

    srv = http.server.HTTPServer((host, port), Handler)
    print(f"serving report.html on http://{host}:{port} (Ctrl-C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()
