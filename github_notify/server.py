"""EN: Status for the healthcheck and Prometheus: /health, /status, /metrics (only these exact paths).
RU: Состояние для healthcheck и Prometheus: /health, /status, /metrics (только эти точные пути).
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__


def metrics_text(svc) -> str:
    ok, info = svc.health()
    L = ["# HELP github_notify_up 1 if the last successful pass was not long ago",
         "# TYPE github_notify_up gauge", f"github_notify_up {int(ok)}",
         "# TYPE github_notify_info gauge", f'github_notify_info{{version="{__version__}"}} 1',
         "# TYPE github_notify_uptime_seconds counter", f"github_notify_uptime_seconds {info['uptime_s']}",
         "# TYPE github_notify_repos gauge", f"github_notify_repos {info['repos']}",
         "# TYPE github_notify_outbox gauge", f"github_notify_outbox {info['outbox']}",
         "# TYPE github_notify_github_requests_total counter", f"github_notify_github_requests_total {svc.gh.requests}"]
    if svc.gh.remaining is not None:
        L += ["# TYPE github_notify_github_rate_remaining gauge", f"github_notify_github_rate_remaining {svc.gh.remaining}"]
    if info["last_ok_age_s"] is not None:
        L += ["# TYPE github_notify_last_ok_age_seconds gauge", f"github_notify_last_ok_age_seconds {info['last_ok_age_s']}"]
    L.append("# TYPE github_notify_sent_total counter")
    for k, v in sorted(svc.sent_by_kind.items()):
        L.append(f'github_notify_sent_total{{kind="{k}"}} {v}')
    L.append("# TYPE github_notify_events_total counter")
    for k, v in sorted(svc.counters.items()):
        L.append(f'github_notify_events_total{{what="{k}"}} {v}')
    if svc.disabled:
        L.append("# TYPE github_notify_source_disabled gauge")
    for k in sorted(svc.disabled):
        L.append(f'github_notify_source_disabled{{source="{k}"}} 1')
    return "\n".join(L) + "\n"


def make_handler(svc):
    class H(BaseHTTPRequestHandler):
        timeout = 10  # a silent connection must not hold a thread · молчащее соединение не должно держать поток

        # EN: they ask every minute, no noise in the logs
        # RU: спрашивают каждую минуту, не шумим в журнале
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype):
            b = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            ok, info = svc.health()
            if self.path == "/health":
                self._send(200 if ok else 503, "ok\n" if ok else "unhealthy\n", "text/plain")
            elif self.path == "/status":
                self._send(200, json.dumps(info, ensure_ascii=False, indent=1) + "\n", "application/json")
            elif self.path == "/metrics":
                self._send(200, metrics_text(svc), "text/plain; version=0.0.4")
            else:
                self._send(404, "not found\n", "text/plain")
    return H


def start(svc, bind: str, port: int) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer((bind, port), make_handler(svc))
    threading.Thread(target=srv.serve_forever, daemon=True, name="status").start()
    return srv
