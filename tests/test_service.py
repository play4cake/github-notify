import time
import unittest
from unittest import mock

from github_notify.config import Config
from github_notify.ghapi import GitHub
from github_notify.service import Service
from github_notify.state import State
from github_notify.telegram import Telegram

from .fakes import FakeGH, FakeTG

R1 = "octocat/demo"


def repo(name="demo", stars=0):
    return {"name": name, "full_name": f"octocat/{name}", "owner": {"login": "octocat"}, "stargazers_count": stars,
            "private": False, "html_url": f"https://github.com/octocat/{name}", "description": "d"}


def ev(i, t="WatchEvent", actor="alice", payload=None, r=R1):
    return {"id": str(i), "type": t, "actor": {"login": actor}, "repo": {"name": r}, "payload": payload or {}}


class Base(unittest.TestCase):
    def setUp(self):
        self.gh, self.tg = FakeGH(), FakeTG()
        self.gh.routes["/user/repos"] = lambda: (200, [repo()], {})
        self.set_events([ev(1), ev(2)])
        self.gh.routes[f"/repos/{R1}/actions/runs"] = (200, {"workflow_runs": []}, {})
        self.gh.routes["/users/octocat/followers"] = (200, [], {})
        # EN: the weekly summary
        # RU: сводка за неделю
        self.gh.routes["/search/issues"] = (200, {"total_count": 0, "items": []}, {"X-RateLimit-Resource": "search"})
        self.cfg = Config(github_token="t", github_user="octocat", tg_token="T", tg_chat="1", tg_api=self.tg.url, github_api=self.gh.url,
                          host_label="my-host", watch_alerts=False, watch_notifications="off")
        self.make()

    def make(self, **kw):
        for k, v in kw.items():
            setattr(self.cfg, k, v)
        if getattr(self, "st", None):
            self.st.close()
        self.st = State(":memory:")
        self.svc = Service(self.cfg, GitHub(self.gh.url, "t"), self.st, Telegram(self.tg.url, "T", "1"))

    def set_events(self, evs):
        self.gh.routes[f"/repos/{R1}/events"] = lambda: (200, list(evs), {})

    def tearDown(self):
        self.gh.close(); self.tg.close(); self.st.close()

    def run_pass(self):
        self.svc.pass_once()
        return self.tg.texts


class Events(Base):
    def test_baseline_is_silent_then_new_event_sent(self):
        self.assertEqual(self.run_pass(), [])                      # nothing about the past · ничего о прошлом
        self.set_events([ev(1), ev(2), ev(3, "ForkEvent", "bob", {"forkee": {"full_name": "bob/demo"}})])
        t = self.run_pass()
        self.assertEqual(len(t), 1)
        self.assertIn("Fork", t[0])
        self.assertIn("🖥 my-host · github-notify", t[0])
        self.assertTrue(self.tg.requests[0][1]["reply_markup"]["inline_keyboard"][0][0]["url"].startswith("https://github.com/bob"))
        self.assertFalse(self.tg.requests[0][1]["disable_notification"])

    def test_no_duplicates_on_next_pass(self):
        self.run_pass()
        self.set_events([ev(1), ev(2), ev(3)])
        self.run_pass(); self.run_pass()
        self.assertEqual(len(self.tg.requests), 1)

    def test_own_activity_is_silent(self):
        self.run_pass()
        self.set_events([ev(1), ev(2), ev(3, "ForkEvent", "octocat", {"forkee": {"full_name": "x/y"}}), ev(4, "ForkEvent", "bob", {"forkee": {"full_name": "bob/y"}})])
        self.run_pass()
        silent = {("x/y" in b["text"]): b["disable_notification"] for _, b in self.tg.requests}
        self.assertEqual(len(self.tg.requests), 2)
        self.assertTrue(silent[True]); self.assertFalse(silent[False])

    def test_own_activity_off_and_ignored_actor(self):
        self.make(own_activity="off")
        self.run_pass()
        push = {"ref": "refs/heads/main", "size": 1, "distinct_size": 1, "commits": [{"sha": "a" * 40, "message": "m"}]}
        self.set_events([ev(1), ev(2), ev(3, "PushEvent", "octocat", push), ev(4, "PushEvent", "github-actions[bot]", push)])
        self.assertEqual(self.run_pass(), [])
        self.assertEqual(self.svc.counters["events_muted"], 2)

    def test_etag_used_and_304_is_cheap(self):
        self.gh.etags[f"/repos/{R1}/events"] = '"abc"'
        self.run_pass()
        self.svc.next_at.clear()
        self.run_pass()
        hdrs = [h for p, h in self.gh.calls if p.endswith("/events")]
        self.assertEqual(hdrs[1].get("If-None-Match"), '"abc"')
        self.assertEqual(self.tg.requests, [])

    def test_new_repo_and_dropped_star(self):
        self.gh.routes["/user/repos"] = lambda: (200, [repo(stars=5)], {})
        self.run_pass()
        self.gh.routes["/user/repos"] = lambda: (200, [repo(stars=4), repo("fresh")], {})
        self.gh.routes["/repos/octocat/fresh/events"] = (200, [], {})
        self.gh.routes["/repos/octocat/fresh/actions/runs"] = (200, {"workflow_runs": []}, {})
        self.svc.next_at.clear()
        t = "\n".join(self.run_pass())
        self.assertIn("A star was removed", t)
        self.assertIn("New repository", t)

    def test_followers(self):
        self.gh.routes["/users/octocat/followers"] = (200, [{"login": "ann"}], {})
        self.run_pass()
        self.gh.routes["/users/octocat/followers"] = (200, [{"login": "ann"}, {"login": "bob"}], {})
        self.svc.next_at.clear()
        self.assertIn("New follower", self.run_pass()[0])
        self.gh.routes["/users/octocat/followers"] = (200, [{"login": "bob"}], {})
        self.svc.next_at.clear()
        self.assertIn("Unfollowed you", self.run_pass()[-1])


class Late(Base):
    """EN: GitHub once put events into the API about 25 hours late; they looked like news.
    RU: Однажды GitHub отдал события в API примерно на 25 часов позже; они выглядели как новости.
    """
    def at(self, i, sec_ago):
        e = ev(i, "CreateEvent", "octocat", {"ref_type": "branch", "ref": f"b{i}"})
        e["created_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - sec_ago))
        return e

    def test_old_event_is_marked_fresh_is_not(self):
        self.run_pass()
        self.set_events([ev(1), ev(2), self.at(3, 25 * 3600), self.at(4, 60)])
        t = {("b3" in x): x for x in self.run_pass()}
        self.assertIn("Late: this happened 25 hours ago", t[True])
        self.assertNotIn("Late:", t[False])
        self.assertEqual(self.svc.counters["events_late"], 1)

    def test_no_date_or_switched_off_means_no_mark(self):
        self.make(late_after=0)
        self.run_pass()
        self.set_events([ev(1), ev(2), self.at(3, 25 * 3600), ev(5, "ForkEvent", "bob", {"forkee": {"full_name": "bob/d"}})])
        self.assertFalse(any("Late:" in x for x in self.run_pass()))
        self.assertIsNone(Service.age({"created_at": "yesterday"}))


class Enrich(Base):
    def test_trimmed_pr_is_completed_from_api(self):
        self.run_pass()
        # EN: what GitHub sends: no title, no html_url
        # RU: что присылает GitHub: нет title, нет html_url
        pr = {"number": 7, "url": f"{self.gh.url}/repos/{R1}/pulls/7"}
        self.set_events([ev(1), ev(2), ev(3, "PullRequestEvent", "bob", {"action": "opened", "pull_request": pr})])
        self.gh.routes[f"/repos/{R1}/pulls/7"] = (200, {"number": 7, "title": "Add thing", "html_url": "https://github.com/octocat/demo/pull/7",
                                                       "merged": False, "additions": 5, "deletions": 1, "changed_files": 2, "body": ""}, {})
        t = self.run_pass()[0]
        self.assertIn("Add thing", t); self.assertIn("+5 −1", t)
        self.assertEqual(self.tg.requests[0][1]["reply_markup"]["inline_keyboard"][0][0]["url"], "https://github.com/octocat/demo/pull/7")

    def test_enrich_failure_still_sends_with_fallback_link(self):
        self.run_pass()
        pr = {"number": 8, "url": f"{self.gh.url}/repos/{R1}/pulls/8"}
        self.set_events([ev(1), ev(2), ev(3, "PullRequestEvent", "bob", {"action": "opened", "pull_request": pr})])
        self.run_pass()                                           # 404
        self.assertEqual(self.tg.requests[0][1]["reply_markup"]["inline_keyboard"][0][0]["url"], "https://github.com/octocat/demo/pull/8")


class Push(Base):
    def push(self, **kw):
        self.run_pass()
        self.set_events([ev(1), ev(2), ev(3, "PushEvent", "bob", {"ref": "refs/heads/main", "before": "a" * 40, "head": "b" * 40, **kw})])

    def test_commits_come_from_compare(self):
        self.push()
        self.gh.routes[f"/repos/{R1}/compare/{'a' * 40}...{'b' * 40}"] = (200, {"status": "ahead", "total_commits": 2, "commits": [
            {"sha": "c" * 40, "commit": {"message": "First\n\nbody"}}, {"sha": "b" * 40, "commit": {"message": "Second"}}]}, {})
        text = self.run_pass()[0]
        for part in ("2 commits", "First", "Second", "bbbbbbb"):
            self.assertIn(part, text)
        self.assertNotIn("body", text)

    def test_force_push_is_named(self):
        self.push()
        self.gh.routes[f"/repos/{R1}/compare/{'a' * 40}...{'b' * 40}"] = (200, {"status": "behind", "total_commits": 0, "commits": []}, {})
        self.assertIn("Force push", self.run_pass()[0])

    def test_no_rights_for_compare_still_sends(self):
        self.push()                                            # 404
        self.assertIn("Push", self.run_pass()[0])


class Stop(Base):
    def test_stopping_service_starts_nothing_new(self):
        self.run_pass()
        self.gh.calls.clear()
        self.svc.stop.set()
        self.svc.pass_once()
        self.assertEqual([p for p, _ in self.gh.calls if p.startswith("/repos/")], [])


class CI(Base):
    def runs(self, *rs):
        self.gh.routes[f"/repos/{R1}/actions/runs"] = lambda: (200, {"workflow_runs": list(rs)}, {})

    @staticmethod
    def ci_run(i, status="completed", conclusion="success"):
        return {"id": i, "name": "CI", "status": status, "conclusion": conclusion, "head_branch": "main", "event": "push",
                "html_url": "u", "head_commit": {"message": "m"}, "actor": {"login": "bob"}}

    def test_failure_and_approval_notified_success_not(self):
        self.runs(self.ci_run(1, conclusion="failure"))
        self.run_pass()                                        # the past · прошлое
        self.runs(self.ci_run(1, conclusion="failure"), self.ci_run(2, conclusion="failure"),
                  self.ci_run(3, conclusion="success"), self.ci_run(4, status="action_required", conclusion=None),
                  self.ci_run(5, status="in_progress", conclusion=None))
        t = "\n".join(self.run_pass())
        self.assertIn("CI failed", t); self.assertIn("approval", t)
        self.assertEqual(len(self.tg.requests), 2)

    def test_ci_success_when_enabled_is_silent(self):
        self.make(notify_ci_success=True)
        self.runs(); self.run_pass()
        self.runs(self.ci_run(9))
        self.run_pass()
        self.assertTrue(self.tg.requests[0][1]["disable_notification"])

    def test_one_repository_without_ci_does_not_stop_the_others(self):
        self.gh.routes["/user/repos"] = (200, [repo(), repo("gone")], {})
        self.gh.routes["/repos/octocat/gone/events"] = (200, [], {})
        self.run_pass()                                        # the runs of "gone" give 404 · запуски "gone" дают 404
        self.assertEqual(self.svc.disabled, {})
        self.runs(self.ci_run(2, conclusion="failure"))
        self.assertIn("CI failed", self.run_pass()[0])

    def test_ci_without_access_is_disabled_not_fatal(self):
        del self.gh.routes[f"/repos/{R1}/actions/runs"]       # 404
        self.run_pass()
        self.assertIn("ci", self.svc.disabled)
        self.run_pass()
        self.assertTrue(self.svc.off("ci"))
        self.svc.next_at["ci"] = 0                             # a day later: one more try · через сутки: ещё одна попытка
        self.assertFalse(self.svc.off("ci"))


class Alerts(Base):
    def test_alerts_baseline_then_new(self):
        self.make(watch_alerts=True)
        a = lambda n: {"number": n, "html_url": "u", "security_advisory": {"severity": "high", "summary": "s"}, "dependency": {"package": {"name": "p", "ecosystem": "pip"}}}
        self.gh.routes[f"/repos/{R1}/dependabot/alerts"] = lambda: (200, [a(1)], {})
        self.gh.routes[f"/repos/{R1}/secret-scanning/alerts"] = (200, [], {})
        self.run_pass()
        self.assertEqual(self.tg.requests, [])
        self.gh.routes[f"/repos/{R1}/dependabot/alerts"] = lambda: (200, [a(1), a(2)], {})
        self.svc.next_at.clear()
        self.assertIn("Dependabot", self.run_pass()[0])

    def test_no_rights_disables_source(self):
        self.make(watch_alerts=True)
        self.gh.routes[f"/repos/{R1}/dependabot/alerts"] = (403, {"message": "Resource not accessible"}, {})
        self.gh.routes[f"/repos/{R1}/secret-scanning/alerts"] = (403, {}, {})
        self.run_pass()
        self.assertIn("dependabot", self.svc.disabled)


    def test_one_repository_without_alerts_does_not_stop_the_others(self):
        self.make(watch_alerts=True)
        self.gh.routes["/user/repos"] = (200, [repo("gone"), repo()], {})
        self.gh.routes[f"/repos/{R1}/dependabot/alerts"] = (200, [], {})
        self.gh.routes[f"/repos/{R1}/secret-scanning/alerts"] = (404, {"message": "Secret scanning is disabled on this repository."}, {})
        self.run_pass()
        self.assertEqual(set(self.svc.disabled) & {"dependabot", "secrets"}, set())

    def test_github_is_asked_to_hide_the_secret(self):
        self.make(watch_alerts=True)
        self.gh.routes[f"/repos/{R1}/secret-scanning/alerts"] = (200, [], {})
        self.run_pass()
        self.assertTrue([q for q in self.gh.queries if "secret-scanning" in q and "hide_secret=true" in q])


class Excluded(Base):
    def test_name_in_any_form(self):
        for name in ("demo", "DEMO", "octocat/demo", "Octocat/Demo"):
            self.make(exclude_repos=Config(exclude_repos=[name]).exclude_repos)
            self.svc.refresh_repos()
            self.assertEqual(self.svc.repos, [], name)

    def test_wrong_name_is_reported(self):
        self.make(exclude_repos=["dmeo"])
        with self.assertLogs("github-notify", "WARNING") as cm:
            self.svc.refresh_repos()
        self.assertIn("dmeo", cm.output[0])

    def test_personal_notifications_are_filtered_too(self):
        self.make(watch_notifications="on", exclude_repos=["private-one"])
        note = lambda i, r: {"id": str(i), "updated_at": "2026-12-16T00:00:00Z", "reason": "mention", "subject": {"title": f"title {i}", "type": "Issue"},
                             "repository": {"full_name": r}}
        self.gh.routes["/notifications"] = (200, [], {})
        self.run_pass()
        self.gh.routes["/notifications"] = (200, [note(1, "octocat/private-one"), note(2, "alice/open")], {})
        text = "\n".join(self.run_pass())
        self.assertIn("title 2", text); self.assertNotIn("title 1", text)


class Delivery(Base):
    def push_event(self):
        self.run_pass()
        self.set_events([ev(1), ev(2), ev(3, "ForkEvent", "bob", {"forkee": {"full_name": "bob/d"}})])

    def test_telegram_down_keeps_message_and_retries(self):
        self.push_event()
        self.tg.script = [(500, {"ok": False})]
        self.run_pass()
        self.assertEqual(self.st.outbox_size(), 1)
        self.run_pass()
        self.assertEqual(self.st.outbox_size(), 0)
        self.assertEqual(len(self.tg.requests), 2)             # the first try and one more · первая попытка и ещё одна

    def test_rate_limit_waits_and_keeps(self):
        self.push_event()
        self.tg.script = [(429, {"parameters": {"retry_after": 1}})]
        self.svc.stop.wait = lambda *_: False                  # don't really wait · на самом деле не ждём
        self.svc.pass_once()
        self.assertEqual(self.st.outbox_size(), 1)

    def test_broken_html_falls_back_to_plain_text(self):
        self.push_event()
        self.tg.script = [(400, {"description": "Bad Request: can't parse entities"})]
        self.run_pass()
        self.assertNotIn("parse_mode", self.tg.requests[1][1])
        self.assertNotIn("<b>", self.tg.requests[1][1]["text"])
        self.assertEqual(self.st.outbox_size(), 0)

    def test_flood_becomes_digest(self):
        self.make(max_per_pass=4)
        self.run_pass()
        self.set_events([ev(1), ev(2)] + [ev(i, "ForkEvent", "bob", {"forkee": {"full_name": f"bob/{i}"}}) for i in range(10, 20)])
        t = self.run_pass()
        self.assertEqual(len(t), 4)
        self.assertIn("7 events more", t[-1])

    def test_flood_never_hides_an_alert(self):
        self.make(max_per_pass=3)
        for i in range(10):
            self.st.enqueue(f"comment {i}", None, None, False, "IssueCommentEvent")
        self.st.enqueue("secret found", None, None, False, "alert")
        t = self.run_pass()
        self.assertEqual(len(t), 4)
        self.assertTrue(any("secret found" in x for x in t))

    def test_huge_page_of_events_is_asked_in_parts(self):
        self.run_pass()
        with mock.patch("github_notify.ghapi.MAX_BYTES", 3000):
            many = [ev(i, "IssueCommentEvent", "bob", {"action": "created", "issue": {"number": 1, "title": "t"}, "comment": {"body": "x" * 200}}) for i in range(20, 10, -1)]
            self.gh.routes[f"/repos/{R1}/events"] = lambda: (200, many[:int(self.gh.queries[-1].split("per_page=")[1])], {})
            self.assertEqual(len(self.run_pass()), 3)

    def test_permanent_error_dropped_after_three_tries(self):
        self.push_event()
        self.tg.script = [(403, {"description": "bot was kicked"})] * 5
        for _ in range(5):
            self.run_pass()
        self.assertEqual(self.st.outbox_size(), 0)
        self.assertEqual(self.svc.counters["tg_errors"], 4)

    def test_token_never_in_error_text(self):
        self.push_event()
        self.tg.close(); self.tg = FakeTG()                    # nobody answers · никто не отвечает
        self.svc.tg = Telegram("http://127.0.0.1:1", "SECRET-TOKEN", "1")
        self.run_pass()
        row = self.st.db.execute("SELECT last_error FROM outbox").fetchone()
        self.assertNotIn("SECRET-TOKEN", row[0] or "")


class DryRun(Base):
    def test_dry_run_shows_cards_without_side_effects(self):
        st = State(":memory:")
        svc = Service(self.cfg, GitHub(self.gh.url, "t"), st, None, dry_run=True)
        svc.pass_once()
        st.close()
        self.assertTrue(svc.printed)
        self.assertEqual(self.tg.requests, [])


class QuietLogs(Base):
    def test_repeated_failure_logged_once_then_recovery(self):
        self.gh.routes[f"/repos/{R1}/events"] = (500, {"message": "boom"}, {})
        with self.assertLogs("github-notify", "INFO") as cm:
            self.run_pass(); self.run_pass(); self.run_pass()
        warns = [r for r in cm.records if r.levelname == "WARNING"]
        self.assertEqual(len(warns), 1)                       # not once a minute · не раз в минуту
        self.set_events([ev(1), ev(2)])
        with self.assertLogs("github-notify", "INFO") as cm:
            self.run_pass()
        self.assertTrue(any("works again" in r.getMessage() for r in cm.records))

    def test_sent_message_has_one_informative_line(self):
        self.run_pass()
        self.set_events([ev(1), ev(2), ev(3, "ForkEvent", "bob", {"forkee": {"full_name": "bob/d"}})])
        with self.assertLogs("github-notify", "INFO") as cm:
            self.run_pass()
        lines = [r.getMessage() for r in cm.records if "sent [" in r.getMessage()]
        self.assertEqual(len(lines), 1)
        self.assertIn("Fork", lines[0]); self.assertIn("octocat/demo", lines[0]); self.assertNotIn("<", lines[0])

    def test_quiet_pass_logs_nothing_at_info(self):
        self.run_pass()
        with self.assertNoLogs("github-notify", "INFO"):
            self.run_pass()


if __name__ == "__main__":
    unittest.main()
