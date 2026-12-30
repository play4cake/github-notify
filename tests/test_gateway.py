"""EN: The optional alert gateway: what goes to it, its answers 2xx/400/413/401/403/5xx, the way around it.
RU: Необязательный шлюз алертов: что в него уходит, его ответы 2xx/400/413/401/403/5xx, путь в обход.
"""
import time
import unittest

from github_notify import texts
from github_notify.config import Config
from github_notify.telegram import Telegram, TgError

from .fakes import FakeTG
from .test_service import Base, ev

KEY = "GATEWAY-KEY-123456"


class GatewayBase(Base):
    def setUp(self):
        self.gw = FakeTG()                    # answers like a gateway: a code and JSON · отвечает как шлюз: код и JSON
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.gw.close()

    def make(self, fallback=600, direct=True, **kw):
        super().make(**kw)
        self.svc.tg = Telegram(self.tg.url, "T" if direct else "", "1" if direct else "",
                               gateway_url=self.gw.url, gateway_token=KEY, gateway_fallback=fallback)

    def fork(self, n=3):
        self.set_events([ev(1), ev(2)])
        self.run_pass()                       # the first pass only remembers · первый проход только запоминает
        self.set_events([ev(1), ev(2), ev(n, "ForkEvent", "bob", {"forkee": {"full_name": "bob/demo"}})])
        self.svc.pass_once()


class Gateway(GatewayBase):
    def test_taken_goes_only_to_the_gateway(self):
        self.gw.script = [(202, {"id": "1"})]
        self.fork()
        self.assertEqual(self.tg.requests, [])
        path, body = self.gw.requests[0]
        self.assertEqual(path, "/v1/send")
        self.assertEqual(self.gw.headers[0]["Authorization"], "Bearer " + KEY)
        self.assertEqual((body["service"], body["level"], body["silent"]), ("github-notify", "warn", False))
        self.assertIn("Fork", body["text"])
        self.assertNotIn("github-notify</i>", body["text"])          # the gateway signs by itself · шлюз подписывает сам
        self.assertTrue(body["reply_markup"]["inline_keyboard"][0][0]["url"].startswith("https://github.com/bob"))
        self.assertAlmostEqual(body["ts"], time.time(), delta=30)
        self.assertEqual(self.st.outbox_size(), 0)
        self.assertEqual(self.svc.counters["sent_gateway"], 1)

    def test_a_bad_message_is_dropped_at_once(self):
        for code in (400, 413):
            with self.subTest(code=code):
                self.gw.requests.clear(); self.gw.script = [(code, {"error": "x"})]
                self.make()
                self.fork()
                self.assertEqual(len(self.gw.requests), 1)
                self.assertEqual(self.tg.requests, [])
                self.assertEqual(self.st.outbox_size(), 0)

    def test_a_refused_key_goes_to_the_bot_with_the_footer(self):
        for code in (401, 403):
            with self.subTest(code=code):
                self.tg.requests.clear(); self.gw.script = [(code, {"error": "x"})]
                self.make()
                self.fork()
                self.assertEqual(len(self.tg.requests), 1)
                self.assertIn("🖥 my-host · github-notify", self.tg.texts[0])
                self.assertNotIn("bypassed", self.tg.texts[0])
                self.assertEqual(self.st.outbox_size(), 0)
                self.assertEqual(self.svc.counters["sent_fallback"], 1)

    def test_gateway_down_a_young_message_waits(self):
        self.gw.script = [(503, {})] * 5
        self.fork()
        self.assertEqual(self.tg.requests, [])
        self.assertEqual(self.st.outbox_size(), 1)
        # EN: the gateway is back: the message goes in the next pass
        # RU: шлюз снова работает: сообщение уходит при следующем проходе
        self.gw.script = [(202, {"id": "2"})]
        self.svc.flush()
        self.assertEqual(self.st.outbox_size(), 0)
        self.assertEqual(self.tg.requests, [])

    def test_gateway_down_an_old_message_goes_to_the_bot_with_a_note(self):
        self.make(fallback=0)
        self.gw.script = [(503, {})] * 5
        self.st.enqueue("<b>old</b>", None, None, False, "ci")
        self.st.db.execute("UPDATE outbox SET created=created-900")
        self.svc.flush()
        self.assertEqual(len(self.tg.requests), 1)
        self.assertIn("bypassed the gateway", self.tg.texts[0])
        self.assertIn("waited 15 minutes", self.tg.texts[0])
        self.assertIn("🖥 my-host · github-notify", self.tg.texts[0])
        self.assertEqual(self.svc.counters["sent_fallback"], 1)

    def test_note_in_russian(self):
        texts.set_lang("ru")
        try:
            self.make(fallback=0)
            self.gw.script = [(503, {})]
            self.st.enqueue("x", None, None, False, "ci")
            self.st.db.execute("UPDATE outbox SET created=created-900")
            self.svc.flush()
            self.assertIn("мимо шлюза: шлюз не отвечал, сообщение ждало 15 минут", self.tg.texts[0])
        finally:
            texts.set_lang("en")

    def test_gateway_unreachable_without_a_bot_waits(self):
        self.make(fallback=0, direct=False)
        self.svc.tg.gateway_url = "http://127.0.0.1:1"
        self.st.enqueue("x", None, None, False, "ci")
        self.st.db.execute("UPDATE outbox SET created=created-900")
        self.svc.flush()
        self.assertEqual(self.st.outbox_size(), 1)
        self.assertEqual(self.tg.requests, [])

    def test_levels(self):
        self.assertEqual([self.svc.level(k) for k in ("alert", "weekly", "digest", "startup", "ci", None)],
                         ["crit", "info", "info", "info", "warn", "warn"])

    def test_an_alert_is_critical_and_the_sound_is_kept(self):
        self.gw.script = [(202, {})] * 2
        self.st.enqueue("a", "Open", "https://github.com/x", False, "alert")
        self.st.enqueue("b", None, None, True, "ci")
        self.svc.flush()
        (_, a), (_, b) = self.gw.requests
        self.assertEqual((a["level"], a["silent"]), ("crit", False))
        self.assertEqual((b["level"], b["silent"]), ("warn", True))
        self.assertNotIn("reply_markup", b)

    def test_without_the_gateway_the_bot_is_used_as_before(self):
        Base.make(self)
        self.fork()
        self.assertEqual(self.gw.requests, [])
        self.assertEqual(len(self.tg.requests), 1)
        self.assertEqual(self.svc.counters["sent_direct"], 1)


class GatewayUnit(unittest.TestCase):
    def test_the_key_is_not_in_errors(self):
        t = Telegram("http://127.0.0.1:1", "", "", gateway_url="http://127.0.0.1:1", gateway_token="S3CRET", gateway_fallback=0)
        with self.assertRaises(TgError) as cm:
            t.send("hi", created=time.time() - 900)
        self.assertNotIn("S3CRET", str(cm.exception))

    def test_config(self):
        ok = Config.from_env({"TV_URL": "http://gw:9890/", "TV_TOKEN": "k", "GITHUB_USER": "u"})
        self.assertEqual((ok.tv_url, ok.tv_fallback), ("http://gw:9890", 600))
        self.assertNotIn("'k'", repr(ok))  # the key is not printed · ключ не печатается
        self.assertEqual(ok.problems(), [])  # with the gateway the bot is optional · со шлюзом бот необязателен
        self.assertTrue(Config.from_env({"TV_URL": "http://gw", "GITHUB_USER": "u"}).problems())      # no key · нет ключа
        self.assertTrue(Config.from_env({"TV_URL": "http://gw", "TV_TOKEN": "k", "TG_BOT_TOKEN": "t", "GITHUB_USER": "u"}).problems())
        # EN: the exporter
        # RU: экспортёр
        self.assertEqual(Config.from_env({"TV_URL": "http://gw", "GITHUB_USER": "u"}).problems(need_telegram=False), [])
        self.assertEqual(Config.from_env({"TV_FALLBACK_AFTER": "60"}).tv_fallback, 60)
        self.assertIn("TG_BOT_TOKEN is not set", Config.from_env({}).problems())


if __name__ == "__main__":
    unittest.main()
