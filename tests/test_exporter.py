import re
import time
import unittest
import urllib.error
import urllib.request

from github_notify import exporter
from github_notify.config import Config
from github_notify.ghapi import GitHub

from .fakes import FakeGH

N = "octocat/demo"
RUN = lambda i, c, wf="CI", br="main", st="completed": {"id": i, "name": wf, "status": st, "conclusion": c, "head_branch": br, "event": "push",
                                                           "created_at": f"2026-12-16T0{i}:00:00Z", "run_started_at": f"2026-12-16T0{i}:00:00Z", "updated_at": f"2026-12-16T0{i}:01:30Z"}


class Exp(unittest.TestCase):
    def setUp(self):
        self.gh = FakeGH()
        r = {"name": "demo", "full_name": N, "owner": {"login": "octocat"}, "stargazers_count": 7, "forks_count": 2, "size": 321,
             "open_issues_count": 5, "language": "Python", "license": {"spdx_id": "MIT"}, "private": False, "archived": False,
             "default_branch": "main", "pushed_at": "2026-12-16T03:00:00Z", "created_at": "2026-12-01T00:00:00Z"}
        R = self.gh.routes
        R["/user/repos"] = (200, [r], {})
        R[f"/repos/{N}/pulls"] = (200, [{"head": {"repo": {"full_name": N}}}, {"head": {"repo": {"full_name": "bob/demo"}}}], {})
        R[f"/repos/{N}/releases"] = (200, [{"tag_name": "v1.0.0", "prerelease": False, "draft": False, "published_at": "2026-12-16T01:00:00Z",
                                            "assets": [{"name": "a.zip", "download_count": 11}, {"name": "b.zip", "download_count": 4}]}], {})
        R[f"/repos/{N}/actions/runs"] = (200, {"workflow_runs": [RUN(3, "failure"), RUN(2, "success"), RUN(1, "success", br="fix"),
                                                                  RUN(4, "action_required", st="completed", br="fork-pr"), RUN(5, None, st="in_progress")]}, {})
        R[f"/repos/{N}/traffic/views"] = (200, {"count": 120, "uniques": 30}, {})
        R[f"/repos/{N}/traffic/clones"] = (200, {"count": 40, "uniques": 9}, {})
        R[f"/repos/{N}/traffic/popular/referrers"] = (200, [{"referrer": "google.com", "count": 50, "uniques": 20}], {})
        R[f"/repos/{N}/traffic/popular/paths"] = (200, [{"path": f"/{N}", "count": 90}, {"path": f"/{N}/issues", "count": 10}], {})
        R[f"/repos/{N}/dependabot/alerts"] = (200, [{"security_advisory": {"severity": "high"}}, {"security_advisory": {"severity": "high"}}, {"security_advisory": {"severity": "low"}}], {})
        R[f"/repos/{N}/secret-scanning/alerts"] = (200, [{}], {})
        R["/users/octocat"] = (200, {"followers": 3, "following": 1, "public_repos": 14}, {})
        # EN: the part activity
        # RU: раздел activity
        R["/search/issues"] = (200, {"total_count": 3, "items": []}, {"X-RateLimit-Resource": "search"})
        R["/graphql"] = (200, {"data": {"user": {"contributionsCollection": {"contributionCalendar": {"totalContributions": 9}}}}}, {})
        self.cfg = Config(github_token="t", github_user="octocat", github_api=self.gh.url, status_port=0)
        self.exp = exporter.Exporter(self.cfg, GitHub(self.gh.url, "t"))

    def tearDown(self):
        self.gh.close()

    def all(self):
        self.exp.tick()
        return self.exp.render()

    def test_metrics_values(self):
        m = self.all()
        for line in (f'github_repo_stars{{repo="{N}"}} 7', f'github_repo_forks{{repo="{N}"}} 2',
                     f'github_repo_open_pull_requests{{repo="{N}"}} 2', f'github_repo_open_pull_requests_from_forks{{repo="{N}"}} 1',
                     # EN: 5 in the API minus 2 pull requests
                     # RU: 5 в API минус 2 pull request
                     f'github_repo_open_issues{{repo="{N}"}} 3',
                     f'github_repo_downloads_total{{repo="{N}"}} 15',
                     f'github_repo_release_downloads{{repo="{N}",tag="v1.0.0",asset="a.zip"}} 11',
                     # EN: the last one on main failed
                     # RU: последний на main упал
                     f'github_ci_last_run_success{{repo="{N}",workflow="CI"}} 0',
                     f'github_ci_runs_in_progress{{repo="{N}"}} 1', f'github_ci_runs_action_required{{repo="{N}"}} 1',
                     f'github_ci_last_run_duration_seconds{{repo="{N}",workflow="CI"}} 90',
                     f'github_repo_traffic_views_14d{{repo="{N}"}} 120', f'github_repo_traffic_clones_unique_14d{{repo="{N}"}} 9',
                     f'github_repo_referrer_views_14d{{repo="{N}",referrer="google.com"}} 50',
                     f'github_repo_path_views_14d{{repo="{N}",path="/issues"}} 10', f'github_repo_path_views_14d{{repo="{N}",path="/"}} 90',
                     f'github_security_alerts_open{{repo="{N}",type="dependabot",severity="high"}} 2',
                     f'github_security_alerts_open{{repo="{N}",type="secret_scanning",severity="secret"}} 1',
                     "github_user_followers 3", "github_exporter_up 1"):
            self.assertIn(line, m, line)

    def test_exposition_format_is_valid(self):
        m = self.all()
        pat = re.compile(r'^(# (HELP|TYPE) \w+ .*|\w+(\{([a-z_]+="[^"]*",?)*\})? -?[0-9.e+]+)$')
        bad = [l for l in m.splitlines() if not pat.match(l)]
        self.assertEqual(bad, [])
        seen = set()
        # EN: TYPE comes once for a metric and before its values
        # RU: TYPE для метрики один раз и перед её значениями
        for l in m.splitlines():
            if l.startswith("# TYPE"):
                name = l.split()[2]
                self.assertNotIn(name, seen); seen.add(name)

    def test_numbers_keep_all_digits(self):
        # EN: a short format gives 1.79747e+09, hours away
        # RU: короткий формат даёт 1.79747e+09, это ошибка на часы
        self.assertEqual(exporter.num(1797468072), "1797468072")
        self.assertEqual(exporter.num(1797468072.1239), "1797468072.124")
        self.assertEqual(exporter.num(0.5), "0.5")
        self.assertIn(f'github_repo_pushed_timestamp_seconds{{repo="{N}"}} 1797390000\n', self.all())

    def test_runs_of_github_itself_are_not_workflows(self):
        bot = {**RUN(6, "failure", wf="github_actions in /. - Update #123"), "path": "dynamic/dependabot/dependabot-updates"}
        self.gh.routes[f"/repos/{N}/actions/runs"] = (200, {"workflow_runs": [bot, RUN(2, "success")]}, {})
        self.assertNotIn("Update #123", self.all())

    def test_stop_between_parts(self):
        self.exp.stop.set()
        self.exp.tick()
        self.assertEqual(self.exp.last_success["pulls"], 0)

    def test_label_escaping(self):
        self.assertEqual(exporter.esc_label('a"b\\c\nd'), 'a\\"b\\\\c d')

    def test_traffic_without_rights_is_disabled_others_work(self):
        self.gh.routes[f"/repos/{N}/traffic/views"] = (403, {"message": "Must have push access"}, {})
        m = self.all()
        self.assertIn('github_exporter_source_enabled{part="traffic"} 0', m)
        self.assertNotIn("github_repo_traffic_views_14d", m)
        self.assertIn(f'github_repo_stars{{repo="{N}"}} 7', m)
        self.assertIn("traffic", self.exp.disabled)

    def test_fork_with_the_same_branch_name_says_nothing_about_ours(self):
        fork = {**RUN(7, "failure"), "head_repository": {"full_name": "bob/demo"}}
        pr = {**RUN(8, "failure"), "event": "pull_request"}
        self.gh.routes[f"/repos/{N}/actions/runs"] = (200, {"workflow_runs": [pr, fork, RUN(2, "success")]}, {})
        self.assertIn(f'github_ci_last_run_success{{repo="{N}",workflow="CI"}} 1', self.all())

    def test_no_access_to_alerts_is_not_a_zero(self):
        self.gh.routes[f"/repos/{N}/secret-scanning/alerts"] = (404, {"message": "Not Found"}, {})
        m = self.all()
        self.assertNotIn('type="secret_scanning"', m)
        self.assertIn('type="dependabot"', m)
        self.gh.routes[f"/repos/{N}/dependabot/alerts"] = (403, {"message": "Forbidden"}, {})
        self.exp.next_at["alerts"] = 0
        self.all()
        self.assertIn("alerts", self.exp.disabled)

    def test_one_repository_that_refuses_is_skipped(self):
        gone = {"name": "gone", "full_name": "octocat/gone", "owner": {"login": "octocat"}}
        self.gh.routes["/user/repos"] = (200, [*self.gh.routes["/user/repos"][1], gone], {})
        m = self.all()  # every request about "gone" gives 404 · каждый запрос про "gone" даёт 404
        self.assertEqual((self.exp.disabled, dict(self.exp.errors)), ({}, {}))
        self.assertIn(f'github_repo_downloads_total{{repo="{N}"}} 15', m)
        self.assertIn(f'github_repo_traffic_views_14d{{repo="{N}"}} 120', m)

    def test_only_the_needed_fields_stay_in_memory(self):
        self.gh.routes[f"/repos/{N}/pulls"] = (200, [{"head": {"repo": {"full_name": N}}, "body": "LONG TEXT"}], {})
        self.all()
        self.assertNotIn("LONG TEXT", repr(self.exp.cache) + repr(self.exp.repos))

    def test_failing_part_is_isolated(self):
        self.gh.routes[f"/repos/{N}/pulls"] = (500, {}, {})
        m = self.all()
        self.assertIn('github_exporter_part_errors_total{part="pulls"} 1', m)
        self.assertIn(f'github_repo_stars{{repo="{N}"}} 7', m)
        self.assertIn(f'github_repo_downloads_total{{repo="{N}"}} 15', m)
        self.assertIn("github_exporter_up 1", m)

    def test_removed_repo_disappears(self):
        self.all()
        self.gh.routes["/user/repos"] = (200, [], {})
        self.exp.next_at["repos"] = 0
        self.exp.tick()                                       # the list is empty now · теперь список пуст
        self.assertNotIn(f'repo="{N}"', self.exp.render())
        self.assertFalse([k for k in self.exp.cache if N in k])

    def test_etag_304_reuses_cache(self):
        self.gh.etags[f"/repos/{N}/releases"] = '"r1"'
        self.all()
        self.exp.next_at = {p: 0.0 for p in exporter.PARTS}
        m = self.all()
        sent = [h.get("If-None-Match") for p, h in self.gh.calls if p.endswith("/releases")]
        self.assertEqual(sent[-1], '"r1"')
        self.assertIn(f'github_repo_downloads_total{{repo="{N}"}} 15', m)   # from the cache · из кэша

    def test_unhealthy_when_repos_never_collected(self):
        self.exp.started = time.time() - 3600
        self.assertFalse(self.exp.healthy())
        self.assertIn("github_exporter_up 0", self.exp.render())

    def test_http_endpoints(self):
        self.all()
        srv = exporter.serve(self.exp, "127.0.0.1", 0)
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            with urllib.request.urlopen(base + "/metrics") as f:
                self.assertIn("github_repo_stars", f.read().decode())
            with urllib.request.urlopen(base + "/health") as f:
                self.assertEqual(f.status, 200)
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(base + "/x")
            cm.exception.close()
        finally:
            srv.shutdown()

    def test_quiet_logging_on_repeated_failure(self):
        self.gh.routes[f"/repos/{N}/releases"] = (500, {}, {})
        with self.assertLogs("github-notify", "INFO") as cm:
            for _ in range(3):
                self.exp.next_at = {p: 0.0 for p in exporter.PARTS}
                self.exp.tick()
        self.assertEqual(len([r for r in cm.records if r.levelname == "WARNING"]), 1)


if __name__ == "__main__":
    unittest.main()
