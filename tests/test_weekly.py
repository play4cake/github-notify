"""EN: Activity metrics, the weekly summary, the search and GraphQL.
RU: Метрики активности, сводка за неделю, поиск и GraphQL.
"""
import calendar
import time
import unittest
import urllib.parse

from github_notify import exporter, render, stats, texts
from github_notify.config import Config, _offset, _weekly
from github_notify.ghapi import GitHub
from github_notify.service import Service
from github_notify.state import State
from github_notify.telegram import Telegram

from .fakes import FakeGH, FakeTG

R1 = "octocat/demo"
NOW = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
OLD = "2020-01-01T00:00:00Z"


def search_route(f, counts):
    """EN: The answer of the search for the last query: the first key of counts it starts with -> total_count.
    RU: Ответ поиска на последний запрос: первый ключ counts, с которого тот начинается -> total_count.
    """
    def route():
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(f.queries[-1]).query).get("q", [""])[0]
        for k, v in counts.items():
            if q.startswith(k):
                return 200, {"total_count": v, "items": []}, {"X-RateLimit-Resource": "search"}
        return 200, {"total_count": 0, "items": []}, {"X-RateLimit-Resource": "search"}
    return route


def gql(total=500, commits=300):
    c = {"contributionCalendar": {"totalContributions": total}, "totalCommitContributions": commits, "totalPullRequestContributions": 80,
         "totalIssueContributions": 5, "totalPullRequestReviewContributions": 2, "totalRepositoryContributions": 25,
         "restrictedContributionsCount": 0}
    return lambda body: (200, {"data": {"user": {"contributionsCollection": c}}}, {})


def ev(i, t, actor="alice", payload=None, at=NOW):
    return {"id": str(i), "type": t, "actor": {"login": actor}, "repo": {"name": R1}, "payload": payload or {}, "created_at": at}


COUNTS = {"is:pr author:octocat is:merged merged:": 28, "is:pr author:octocat created:": 30, "is:pr user:octocat -author:": 4,
          "is:issue user:octocat created:": 1, "is:issue user:octocat closed:": 1, "is:pr author:octocat is:merged": 78,
          "is:pr author:octocat": 80, "is:issue author:octocat": 2}


class Search(unittest.TestCase):
    def setUp(self):
        self.gh = FakeGH()
        self.gh.routes["/search/issues"] = search_route(self.gh, COUNTS)
        self.gh.routes["/graphql"] = gql()
        self.api = GitHub(self.gh.url, "t")

    def tearDown(self):
        self.gh.close()

    def test_search_and_graphql_limits_do_not_replace_the_main_one(self):
        self.api.get("/nothing")                               # core: 4999 · основной лимит: 4999
        # EN: the search and GraphQL answer with their own limits
        # RU: поиск и GraphQL отвечают со своими лимитами
        self.gh.remaining = 29
        self.assertEqual(self.api.search_count("is:pr author:octocat is:merged"), 78)
        stats.contributions(self.api, "octocat")
        self.assertEqual(self.api.remaining, 4999)

    def test_contributions_and_tier(self):
        c = stats.contributions(self.api, "octocat", time.time() - 86400, time.time())
        self.assertEqual((c["total"], c["commits"], c["pull_requests"]), (500, 300, 80))
        self.assertIn("from", self.gh.posts[-1][1]["variables"])
        self.assertEqual(stats.tier(78), (2, 128))
        self.assertEqual(stats.tier(1), (0, 2))
        self.assertEqual(stats.tier(2000), (4, None))

    def test_graphql_without_a_token_is_a_permission_error(self):
        with self.assertRaises(PermissionError):
            stats.contributions(GitHub(self.gh.url, ""), "octocat")


class Activity(unittest.TestCase):
    def setUp(self):
        self.gh = FakeGH()
        r = {"name": "demo", "full_name": R1, "owner": {"login": "octocat"}, "stargazers_count": 1, "open_issues_count": 0, "default_branch": "main"}
        self.gh.routes["/user/repos"] = (200, [r], {})
        self.gh.routes["/search/issues"] = search_route(self.gh, COUNTS)
        self.gh.routes["/graphql"] = gql()
        self.exp = exporter.Exporter(Config(github_token="t", github_user="octocat", github_api=self.gh.url, status_port=0), GitHub(self.gh.url, "t"))

    def tearDown(self):
        self.gh.close()

    def test_activity_metrics(self):
        self.exp.collect("activity")
        m = self.exp.render()
        for line in ('github_user_pull_requests{state="merged"} 78', 'github_user_pull_requests{state="all"} 80', "github_user_issues_opened 2",
                     "github_user_contributions_year 500", 'github_user_contributions_year_kind{kind="commits"} 300',
                     'github_user_achievement_tier{achievement="pull_shark"} 2', 'github_user_achievement_next{achievement="pull_shark"} 128'):
            self.assertIn(line, m, line)

    def test_without_graphql_the_search_still_works(self):
        del self.gh.routes["/graphql"]
        self.exp.collect("activity")
        m = self.exp.render()
        self.assertIn('github_user_pull_requests{state="merged"} 78', m)
        self.assertNotIn("github_user_contributions_year ", m)
        self.assertEqual(self.exp.errors["activity"], 0)


class Weekly(unittest.TestCase):
    def setUp(self):
        self.gh, self.tg = FakeGH(), FakeTG()
        R = self.gh.routes
        R["/user/repos"] = (200, [{"name": "demo", "full_name": R1, "owner": {"login": "octocat"}, "stargazers_count": 5, "forks_count": 1}], {})
        R[f"/repos/{R1}/events"] = (200, [ev(1, "WatchEvent"), ev(2, "IssueCommentEvent", "bob", {"action": "created"}),
                                          ev(3, "IssueCommentEvent", "octocat", {"action": "created"}), ev(4, "PushEvent", "octocat"),
                                          ev(5, "IssueCommentEvent", "github-actions[bot]", {"action": "created"}),
                                          ev(6, "WatchEvent", at=OLD)], {})
        R[f"/repos/{R1}/actions/runs"] = (200, {"total_count": 2, "workflow_runs": []}, {})
        R["/users/octocat/followers"] = (200, [{"login": "x"}], {})
        R["/search/issues"] = search_route(self.gh, COUNTS)
        R["/graphql"] = gql(total=45, commits=10)
        self.cfg = Config(github_token="t", github_user="octocat", tg_token="T", tg_chat="1", tg_api=self.tg.url, github_api=self.gh.url,
                          host_label="my-host", watch_alerts=False, watch_notifications="off", startup_message=False)
        self.st = State(":memory:")
        self.svc = Service(self.cfg, GitHub(self.gh.url, "t"), self.st, Telegram(self.tg.url, "T", "1"))

    def tearDown(self):
        self.gh.close(); self.tg.close(); self.st.close()
        texts.set_lang("en")

    def cards(self):
        return [t for t in self.tg.texts if "GitHub this week" in t]

    def test_slot_is_the_last_sunday_noon(self):
        # EN: Sunday 13:00 UTC -> this Sunday 12:00
        # RU: воскресенье 13:00 UTC -> это воскресенье 12:00
        t = calendar.timegm((2026, 12, 27, 13, 0, 0))
        self.assertEqual(self.svc.weekly_slot(t), calendar.timegm((2026, 12, 27, 12, 0, 0)))
        # EN: Sunday 11:00 -> the Sunday before
        # RU: воскресенье 11:00 -> предыдущее воскресенье
        t = calendar.timegm((2026, 12, 27, 11, 0, 0))
        self.assertEqual(self.svc.weekly_slot(t), calendar.timegm((2026, 12, 20, 12, 0, 0)))
        t = calendar.timegm((2026, 12, 23, 12, 0, 0))           # Wednesday · среда
        self.assertEqual(self.svc.weekly_slot(t), calendar.timegm((2026, 12, 20, 12, 0, 0)))

    def test_slot_with_an_offset(self):
        self.cfg.weekly_tz, self.cfg.weekly_at = _offset("+05:30"), _weekly("mon 09:30")
        # EN: Monday 10:00 at +05:30 -> today 09:30 = 04:00 UTC
        # RU: понедельник 10:00 при +05:30 -> сегодня 09:30 = 04:00 UTC
        t = calendar.timegm((2026, 12, 28, 4, 30, 0))
        self.assertEqual(self.svc.weekly_slot(t), calendar.timegm((2026, 12, 28, 4, 0, 0)))
        # EN: Sunday 21:00 UTC is already Monday 02:30 at +05:30
        # RU: воскресенье 21:00 UTC - это уже понедельник 02:30 при +05:30
        t = calendar.timegm((2026, 12, 27, 21, 0, 0))
        self.assertEqual(self.svc.weekly_slot(t), calendar.timegm((2026, 12, 21, 4, 0, 0)))

    def test_first_run_is_the_baseline_then_one_message_a_week(self):
        self.svc.pass_once()  # the first pass only remembers · первый проход только запоминает
        self.assertEqual(self.cards(), [])
        self.assertIsNotNone(self.st.get("weekly:snap"))
        slot = self.svc.weekly_slot()
        snap = dict(self.st.get("weekly:snap"), t=slot - 7 * 86400 + 60, stars=3, followers=0, merged=50)
        self.st.set("weekly:snap", snap)
        self.st.set("weekly:last", slot - 7 * 86400)             # as if a week has passed · как будто прошла неделя
        self.svc.pass_once()
        self.assertEqual(len(self.cards()), 1)
        c = self.cards()[0]
        for part in ("Your PRs merged: <b>28</b> · opened 30", "PRs from other people to your repositories: 4", "Issues: opened 1 · closed 1",
                     "⭐ stars +2", "👥 followers +1", "Comments: 2 (from other people 1)", "Pushes: 1", "Failed CI runs: 2",
                     "Contributions this week: <b>45</b>", "PRs merged 78", "Pull Shark x3: 78/128, 50 to go", "🖥 my-host"):
            self.assertIn(part, c, part)
        self.assertNotIn("github-actions", c)
        self.assertEqual(self.tg.requests[-1][1]["reply_markup"]["inline_keyboard"][0][0]["url"], "https://github.com/octocat")
        self.assertFalse(self.tg.requests[-1][1]["disable_notification"])
        self.svc.pass_once()  # the same week: no second message · та же неделя: второго сообщения нет
        self.assertEqual(len(self.cards()), 1)

    def test_first_message_after_the_baseline_covers_the_whole_week(self):
        # EN: the snapshot is from now, the period started at the last slot
        # RU: снимок сделан сейчас, а период начался с прошлого срока
        self.svc.pass_once()
        slot = self.svc.weekly_slot()
        self.st.set("weekly:last", slot - 7 * 86400)
        self.svc.pass_once()
        c = self.cards()[0]
        # EN: from the WatchEvent of the week, not from the snapshot
        # RU: из WatchEvent за неделю, а не из снимка
        self.assertIn("⭐ stars +1", c)
        # EN: no honest snapshot, no delta of followers
        # RU: нет честного снимка - нет и разницы подписчиков
        self.assertNotIn("followers", c)
        self.assertIn(texts.day(time.gmtime(slot - 7 * 86400)) + "–", c)

    def test_weekly_is_not_squeezed_into_the_digest(self):
        self.svc.refresh_repos()
        for i in range(20):
            self.st.enqueue(f"e{i}", None, None, True, "event")
        self.st.enqueue(render.weekly("octocat", {"since": 0, "until": 86400, "merged": 1}, 0).text, None, None, False, "weekly")
        self.svc.flush()
        self.assertEqual(len(self.cards()), 1)

    def test_parts_that_failed_are_left_out_not_zero(self):
        m = render.weekly("octocat", {"since": 0, "until": 86400, "merged": 3}, 0)
        self.assertIn("Your PRs merged: <b>3</b>", m.text)
        for absent in ("CI", "Contributions", "Comments", "stars"):
            self.assertNotIn(absent, m.text)
        self.assertEqual((m.kind, m.silent, m.label), ("weekly", False, "Profile on GitHub"))
        self.assertIn("Jan 1–Jan 2", m.text)

    def test_russian(self):
        texts.set_lang("ru")
        m = render.weekly("octocat", {"since": 0, "until": 86400, "merged": 78, "merged_total": 78, "ci_failed": 0}, 0)
        for part in ("GitHub за неделю</b> · 01.01–02.01", "Влито ваших PR: <b>78</b>", "CI: без падений", "влито PR 78",
                     "Pull Shark x3: 78/128 - ещё 50"):
            self.assertIn(part, m.text, part)
        self.assertEqual(m.label, "Профиль на GitHub")
        self.assertIn("Тихая неделя", render.weekly("octocat", {"since": 0, "until": 86400}, 0).text)

    def test_config(self):
        self.assertEqual(_weekly("sun 12:00"), (6, 12, 0))
        self.assertEqual(_weekly("Mon 9:05"), (0, 9, 5))
        self.assertIsNone(_weekly("off"))
        with self.assertRaises(SystemExit):
            _weekly("sunday noon")
        self.assertEqual(_offset("+03:00"), 10800)
        self.assertEqual(_offset("-3"), -10800)
        self.assertEqual(_offset("+0530"), 19800)
        with self.assertRaises(SystemExit):
            _offset("Europe/Berlin")
        self.assertEqual((Config.from_env({}).weekly_at, Config.from_env({}).weekly_tz), ((6, 12, 0), 0))
        self.assertIsNone(Config.from_env({"WEEKLY_AT": "off"}).weekly_at)
        self.assertEqual(Config.from_env({"WEEKLY_TZ": "+02:00"}).weekly_tz, 7200)


if __name__ == "__main__":
    unittest.main()
