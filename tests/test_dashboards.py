"""EN: The dashboards and the demo must use only metrics that the service really has.
RU: Дашборды и демо должны использовать только метрики, которые у службы действительно есть.
"""
import json
import pathlib
import re
import unittest

from github_notify import exporter, server
from github_notify.config import Config
from github_notify.service import Service

ROOT = pathlib.Path(__file__).resolve().parent.parent
NAME = re.compile(r"\bgithub_[a-z0-9_]+")


class FakeState:
    outbox_size = staticmethod(lambda: 0)


def real_metrics():
    svc = Service(Config(), type("GH", (), {"requests": 1, "remaining": 1})(), FakeState(), None)
    svc.last_ok = svc.started
    svc.sent_by_kind["x"] += 1
    svc.counters["x"] += 1
    svc.disabled["x"] = "y"
    return set(exporter.META) | {re.match(r"\w+", l).group() for l in server.metrics_text(svc).splitlines() if not l.startswith("#")}


class Dashboards(unittest.TestCase):
    def test_metrics_exist(self):
        real = real_metrics()
        for lang in ("en", "ru"):
            dash = json.loads((ROOT / f"dashboards/github-{lang}.json").read_text(encoding="utf-8"))
            used = {m for p in dash["panels"] for q in p.get("targets", []) for m in NAME.findall(q["expr"])}
            self.assertGreater(len(used), 25)
            self.assertEqual(used - real, set(), lang)

    def test_rows_of_tables_can_be_joined(self):
        dash = json.loads((ROOT / "dashboards/github-en.json").read_text(encoding="utf-8"))
        for p in dash["panels"]:
            if p["type"] == "table" and len(p["targets"]) > 1:
                for q in p["targets"]:
                    # EN: else the name of the metric splits the rows
                    # RU: иначе имя метрики разделит строки
                    self.assertRegex(q["expr"], r" by \(", p["title"])

    def test_demo_and_alerts_use_real_metrics(self):
        real = real_metrics()
        for f in ("demo/make-demo.py", "deploy/prometheus/alerts.yml"):
            used = set(NAME.findall((ROOT / f).read_text(encoding="utf-8")))
            self.assertEqual(used - real, set(), f)


if __name__ == "__main__":
    unittest.main()
