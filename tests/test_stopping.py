"""EN: A stop signal during a network request, and weekly-preview without a traceback.
RU: Сигнал остановки во время сетевого запроса и weekly-preview без traceback.
"""
import io
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from github_notify import __main__ as cli
from github_notify import texts
from github_notify.config import Config
from github_notify.ghapi import GitHub
from github_notify.service import Service
from github_notify.state import State

from .fakes import FakeGH
from .test_weekly import COUNTS, R1, ev, gql, search_route

# EN: the folder with github_notify
# RU: папка, где лежит github_notify
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Hang(BaseHTTPRequestHandler):
    """EN: A GitHub that takes the request and says nothing for 30 s (longer than the stop timeout of a container).
    RU: GitHub, который принимает запрос и молчит 30 с (дольше таймаута остановки контейнера).
    """
    def log_message(self, *a): pass

    def do_GET(self):
        self.server.hits.append(self.path)
        time.sleep(30)

    do_POST = do_GET


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class StopDuringRequest(unittest.TestCase):
    def setUp(self):
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Hang)
        self.srv.hits, self.srv.daemon_threads = [], True
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def stop_while_hanging(self, cmd: str) -> tuple[int, str, float]:
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": ROOT, "GITHUB_TOKEN": "t", "GITHUB_USER": "octocat",
               "GITHUB_API_URL": f"http://127.0.0.1:{self.srv.server_address[1]}", "TG_BOT_TOKEN": "T", "TG_CHAT_ID": "1",
               "TG_API_URL": "http://127.0.0.1:9", "DATA_DIR": self.tmp.name, "STATUS_BIND": "127.0.0.1",
               "STATUS_PORT": str(free_port()), "STARTUP_MESSAGE": "off"}
        p = subprocess.Popen([sys.executable, "-m", "github_notify", cmd], cwd=ROOT, env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            t0 = time.time()
            while not self.srv.hits and time.time() - t0 < 10:
                time.sleep(0.05)
            self.assertTrue(self.srv.hits, "the process never asked GitHub")
            time.sleep(0.2)  # surely inside the wait for the answer · точно внутри ожидания ответа
            t1 = time.time()
            p.send_signal(signal.SIGTERM)
            out, _ = p.communicate(timeout=8)
            return p.returncode, out, time.time() - t1
        finally:
            if p.poll() is None:
                p.kill()
                p.communicate()

    def test_run_stops_at_once(self):
        rc, out, took = self.stop_while_hanging("run")
        self.assertEqual(rc, 0, out)
        # EN: before: the timeout of the request (15 s) and the rest of the pass
        # RU: раньше: таймаут запроса (15 с) и остаток прохода
        self.assertLess(took, 3, out)
        self.assertIn("stopped", out)
        self.assertNotIn("Traceback", out)

    def test_exporter_stops_at_once(self):
        rc, out, took = self.stop_while_hanging("exporter")
        self.assertEqual(rc, 0, out)
        self.assertLess(took, 3, out)
        self.assertIn("stopped", out)
        self.assertNotIn("Traceback", out)


class WeeklyPreviewErrors(unittest.TestCase):
    def setUp(self):
        texts.set_lang("en")
        self.gh = FakeGH()
        R = self.gh.routes
        R["/user/repos"] = (200, [{"name": "demo", "full_name": R1, "owner": {"login": "octocat"}, "stargazers_count": 5, "forks_count": 1}], {})
        R[f"/repos/{R1}/events"] = (200, [ev(1, "PushEvent", "octocat")], {})
        R[f"/repos/{R1}/actions/runs"] = (200, {"total_count": 0, "workflow_runs": []}, {})
        R["/graphql"] = gql()
        self.st = State(":memory:")

    def tearDown(self):
        self.gh.close()
        self.st.close()

    def service(self) -> Service:
        return Service(Config(github_token="t", github_user="octocat", github_api=self.gh.url), GitHub(self.gh.url, "t"), self.st, None, dry_run=True)

    def test_search_down_summary_without_that_line(self):
        self.gh.routes["/search/issues"] = (503, {"message": "unavailable"}, {})
        svc = self.service()
        m = svc.weekly_preview(7)  # before: GHError and a traceback · раньше: GHError и traceback
        self.assertIn("GitHub this week", m.text)
        self.assertIn("Pushes: 1", m.text)
        self.assertNotIn("PRs merged", m.text)
        self.assertIsNone(svc.weekly_snapshot()["merged"])

    def test_search_rate_limited_is_not_fatal(self):
        self.gh.routes["/search/issues"] = (429, {"message": "rate"}, {"Retry-After": "60", "X-RateLimit-Resource": "search"})
        self.assertIn("GitHub this week", self.service().weekly_preview(7).text)

    def run_cli(self, *argv) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        env = {"GITHUB_TOKEN": "t", "GITHUB_USER": "octocat", "GITHUB_API_URL": self.gh.url}
        with mock.patch.dict(os.environ, env, clear=True), redirect_stdout(out), redirect_stderr(err):
            rc = cli.cli(list(argv))
        return rc, out.getvalue(), err.getvalue()

    def test_cli_ok_and_repositories_down(self):
        self.gh.routes["/search/issues"] = search_route(self.gh, COUNTS)
        rc, out, err = self.run_cli("weekly-preview", "3")
        self.assertEqual(rc, 0, err)
        self.assertIn("GitHub this week", out)
        self.gh.routes["/user/repos"] = (500, {"message": "boom"}, {})
        rc, out, err = self.run_cli("weekly-preview")
        self.assertEqual(rc, 1)
        self.assertIn("weekly-preview failed", err)
        self.assertNotIn("Traceback", err + out)

    def test_cli_ctrl_c(self):
        with mock.patch.object(cli, "main", side_effect=KeyboardInterrupt):
            err = io.StringIO()
            with redirect_stderr(err):
                self.assertEqual(cli.cli(["weekly-preview"]), 130)
        self.assertIn("interrupted", err.getvalue())


if __name__ == "__main__":
    unittest.main()
