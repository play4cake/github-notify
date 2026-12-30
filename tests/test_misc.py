import json
import os
import string
import tempfile
import time
import unittest
import urllib.error
import urllib.request

from github_notify import logsetup, server, texts
from github_notify.config import Config
from github_notify.ghapi import GHError, GitHub, RateLimited
from github_notify.service import Service
from github_notify.state import State
from github_notify.telegram import Telegram, TgError

from .fakes import FakeGH, FakeTG


class Cfg(unittest.TestCase):
    def test_defaults_and_env(self):
        c = Config.from_env({"GITHUB_TOKEN": "x", "POLL_INTERVAL": "5", "IGNORE_ACTORS": "a, b", "HOST_LABEL": "my-host"})
        # EN: the lower limit, to be polite to the API
        # RU: нижняя граница, чтобы не досаждать API
        self.assertEqual(c.poll_interval, 10)
        self.assertEqual(c.ignore_actors, ["a", "b"])
        self.assertEqual(Config.from_env({}).ignore_actors, ["github-actions[bot]"])

    def test_bad_values_rejected(self):
        for env in ({"OWN_ACTIVITY": "loud"}, {"POLL_INTERVAL": "abc"}, {"WATCH_NOTIFICATIONS": "x"}, {"UI_LANG": "de"}):
            with self.assertRaises(SystemExit):
                Config.from_env(env)

    def test_problems(self):
        self.assertEqual(len(Config().problems()), 3)                  # the user, the bot, the chat · пользователь, бот, чат
        self.assertEqual(Config(github_user="octocat").problems(need_telegram=False), [])
        self.assertEqual(len(Config(github_user="octocat", tg_thread="x").problems(need_telegram=False)), 1)

    def test_empty_values_mean_default_and_spaces_are_cut(self):
        c = Config.from_env({"TG_API_URL": "", "POLL_INTERVAL": "", "UI_LANG": "", "GITHUB_TOKEN": " abc\n"})
        self.assertEqual((c.tg_api, c.poll_interval, c.ui_lang, c.github_token), ("https://api.telegram.org", 60, "en", "abc"))
        self.assertEqual(Config.from_env({"IGNORE_ACTORS": ""}).ignore_actors, [])

    def test_secrets_are_not_in_repr(self):
        self.assertNotIn("S3CRET", repr(Config(github_token="S3CRET", tg_token="S3CRET", tg_chat="S3CRET")))


class Texts(unittest.TestCase):
    def tearDown(self):
        texts.set_lang("en")

    def test_both_languages_are_complete(self):
        for key, pair in texts.TEXTS.items():
            self.assertEqual(len(pair), 2, key)
            self.assertTrue(all(pair), key)
            self.assertEqual(*[sorted(x[1] for x in string.Formatter().parse(s) if x[1]) for s in pair], key)

    def test_plurals(self):
        self.assertEqual([texts.plural(n, "commit") for n in (1, 2)], ["1 commit", "2 commits"])
        texts.set_lang("ru")
        self.assertEqual([texts.plural(n, "commit") for n in (1, 3, 5, 11, 21, 112)],
                         ["1 коммит", "3 коммита", "5 коммитов", "11 коммитов", "21 коммит", "112 коммитов"])


class State_(unittest.TestCase):
    def test_enqueue_is_atomic_and_prune(self):
        s = State(":memory:")
        s.enqueue("t", "l", "u", False, "k", ["a", "b"])
        self.assertTrue(s.seen("a") and s.seen("b"))
        self.assertEqual(len(s.pending()), 1)
        s.mark("ev:1", "alert:x:1", "run:1")
        s.db.execute("UPDATE seen SET ts=1")
        # EN: an open alert must not come again after three months
        # RU: открытый алерт не должен прийти снова через три месяца
        self.assertEqual(s.prune(30), 1)
        self.assertTrue(s.seen("alert:x:1") and s.seen("run:1"))
        s.close()

    def test_damaged_file_is_replaced(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.db")
            with open(p, "wb") as f:
                f.write(b"this is not a database " * 500)
            with self.assertLogs("github-notify", "WARNING"):
                s = State(p)
            s.mark("x")
            self.assertTrue(s.seen("x")); s.close()
            self.assertTrue(os.path.exists(p + ".broken"))

    def test_state_survives_restart(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.db")
            s = State(p); s.mark("x"); s.set("k", {"a": [1]}); s.enqueue("t", None, None, True, "k"); s.close()
            s = State(p)
            self.assertTrue(s.seen("x")); self.assertEqual(s.get("k"), {"a": [1]}); self.assertEqual(len(s.pending()), 1)
            s.close()


class Logs(unittest.TestCase):
    def test_rotation(self):
        with tempfile.TemporaryDirectory() as d:
            logsetup.setup(d, 1, 2, 1, 2)
            for _ in range(30):
                logsetup.sent.info("x" * 50000)
            files = sorted(os.listdir(os.path.join(d, "logs")))
            self.assertIn("sent.jsonl.1", files)
            self.assertNotIn("sent.jsonl.3", files)  # no more old files than asked · старых файлов не больше, чем задано
            logsetup.journal("event", "text ⭐", "u", True)
            self.assertIn("text ⭐", open(os.path.join(d, "logs", "sent.jsonl"), encoding="utf-8").read())
            for lg in (logsetup.log, logsetup.sent):
                for h in lg.handlers: h.close()
                lg.handlers.clear()

    def test_unwritable_dir_falls_back_to_stdout(self):
        logsetup.setup("/proc/nope", 1, 1, 1, 1)               # no crash · не падает
        self.assertEqual(len(logsetup.log.handlers), 1)


class Http(unittest.TestCase):
    def setUp(self):
        self.gh, self.tg = FakeGH(), FakeTG()
        cfg = Config(github_token="t", github_user="octocat", health_max_age=60, github_api=self.gh.url)
        self.st = State(":memory:")
        self.svc = Service(cfg, GitHub(self.gh.url, "t"), self.st, Telegram(self.tg.url, "T", "1"))
        self.srv = server.start(self.svc, "127.0.0.1", 0)
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown(); self.gh.close(); self.tg.close(); self.st.close()

    def get(self, p):
        try:
            with urllib.request.urlopen(self.base + p, timeout=5) as f:
                return f.status, f.read().decode()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read().decode()

    def test_health_status_metrics(self):
        self.svc.last_ok = time.time()
        self.assertEqual(self.get("/health")[0], 200)
        code, body = self.get("/status")
        self.assertTrue(json.loads(body)["ok"])
        self.svc.sent_by_kind["ForkEvent"] += 2
        m = self.get("/metrics")[1]
        self.assertIn("github_notify_up 1", m)
        self.assertIn('github_notify_sent_total{kind="ForkEvent"} 2', m)
        self.assertEqual(self.get("/nope")[0], 404)
        self.assertEqual(self.get("/health?x=1")[0], 404)      # only the exact path · только точный путь

    def test_unhealthy_when_stale(self):
        self.svc.last_ok = time.time() - 3600
        self.assertEqual(self.get("/health")[0], 503)
        self.assertIn("github_notify_up 0", self.get("/metrics")[1])


class GH(unittest.TestCase):
    def test_rate_limit_raises(self):
        gh = FakeGH(); gh.remaining = 0
        gh.routes["/x"] = (403, {"message": "rate limit"}, {})
        try:
            with self.assertRaises(RateLimited):
                GitHub(gh.url, "").get("/x")
        finally:
            gh.close()

    def test_second_rate_limit(self):
        gh = FakeGH(); gh.routes["/x"] = (403, {"message": "secondary rate limit"}, {"Retry-After": "30"})
        try:
            with self.assertRaises(RateLimited) as cm:
                GitHub(gh.url, "").get("/x")
            self.assertAlmostEqual(cm.exception.reset - time.time(), 30, delta=3)
        finally:
            gh.close()

    def test_token_stays_on_its_host(self):
        gh, other = FakeGH(), FakeGH()
        other.routes["/y"] = gh.routes["/y"] = (200, [], {})
        gh.routes["/far"], gh.routes["/near"] = (302, {}, {"Location": other.url + "/y"}), (302, {}, {"Location": gh.url + "/y"})
        try:
            self.assertEqual(GitHub(gh.url, "t").get("/far").status, 302)
            self.assertEqual(other.calls, [])
            self.assertEqual(GitHub(gh.url, "t").get("/near").status, 200)
        finally:
            gh.close(); other.close()

    def test_broken_tokens_are_not_in_errors(self):
        with self.assertRaises(GHError) as cm:
            GitHub("http://127.0.0.1:1", "S3CRET\nx").get("/x")
        self.assertNotIn("S3CRET", str(cm.exception))
        with self.assertRaises(TgError) as cm:
            Telegram("http://127.0.0.1:1", "S3CRET x\n", "1").send("hi")
        self.assertNotIn("S3CRET", str(cm.exception))

    def test_no_token_header_when_empty(self):
        gh = FakeGH(); gh.routes["/x"] = (200, [], {})
        try:
            GitHub(gh.url, "").get("/x")
            self.assertNotIn("Authorization", gh.calls[0][1])
        finally:
            gh.close()


if __name__ == "__main__":
    unittest.main()
