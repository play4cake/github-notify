import time
import unittest

from github_notify import render, texts


def ev(t, payload=None, repo="octocat/demo", actor="alice", id="1"):
    return {"id": id, "type": t, "actor": {"login": actor}, "repo": {"name": repo}, "payload": payload or {}}


class Render(unittest.TestCase):
    def test_star(self):
        m = render.render_event(ev("WatchEvent", {"action": "started"}))
        self.assertIn("New star", m.text)
        self.assertIn("https://github.com/alice", m.text)
        self.assertIn("octocat/demo", m.text)

    def test_html_is_escaped(self):
        m = render.render_event(ev("IssueCommentEvent", {"action": "created", "issue": {"number": 3, "title": "a <b>x</b>"},
                                                         "comment": {"body": "<script>alert(1)</script> & co", "html_url": "https://x"}}))
        self.assertNotIn("<script>", m.text)
        self.assertIn("&lt;script&gt;", m.text)
        self.assertIn("&amp; co", m.text)
        self.assertIn("a &lt;b&gt;x&lt;/b&gt;", m.text)

    def test_long_text_is_cut_and_fits_telegram(self):
        m = render.render_event(ev("IssuesEvent", {"action": "opened", "issue": {"number": 1, "title": "t", "body": "z" * 50000, "html_url": "u"}}))
        self.assertLess(len(m.text), 1500)
        self.assertIn("…", m.text)

    def test_html_comments_stripped_from_body(self):
        m = render.render_event(ev("IssuesEvent", {"action": "opened", "issue": {"number": 1, "title": "t", "body": "<!-- template -->\nreal text", "html_url": "u"}}))
        self.assertNotIn("template", m.text)
        self.assertIn("real text", m.text)

    def test_markdown_is_cleaned(self):
        m = render.render_event(ev("ReleaseEvent", {"action": "published", "release": {"tag_name": "v1", "html_url": "u",
                                "body": "## Title\n**Bold** and `code` and [link](https://x.y)"}}))
        for bad in ("**", "`", "##", "https://x.y"):
            self.assertNotIn(bad, m.text)
        self.assertIn("Bold and code and link", m.text)

    def test_pr_merged_vs_closed(self):
        pr = {"number": 7, "title": "Fix", "html_url": "u", "merged": True}
        self.assertIn("PR merged", render.render_event(ev("PullRequestEvent", {"action": "closed", "pull_request": pr})).text)
        pr["merged"] = False
        self.assertIn("without a merge", render.render_event(ev("PullRequestEvent", {"action": "closed", "pull_request": pr})).text)

    def test_uninteresting_events_skipped(self):
        for t, p in (("IssuesEvent", {"action": "labeled", "issue": {}}),
                     ("IssueCommentEvent", {"action": "deleted", "issue": {}, "comment": {}}),
                     ("PullRequestEvent", {"action": "synchronize", "pull_request": {}}),
                     ("ReleaseEvent", {"action": "created", "release": {}}),
                     ("PushEvent", {"size": 0, "distinct_size": 0, "commits": []})):
            self.assertIsNone(render.render_event(ev(t, p)), t)

    def test_push_lists_commits(self):
        cs = [{"sha": f"{i:040x}", "message": f"commit {i}\n\nbody"} for i in range(8)]
        m = render.render_event(ev("PushEvent", {"ref": "refs/heads/main", "size": 8, "distinct_size": 8, "commits": cs}))
        self.assertIn("8 commits", m.text)
        self.assertIn("and 3 more", m.text)
        self.assertIn("<code>main</code>", m.text)
        self.assertNotIn("body", m.text)

    def test_release_and_review(self):
        m = render.render_event(ev("ReleaseEvent", {"action": "published", "release": {"tag_name": "v1.0.0", "name": "One", "html_url": "u", "prerelease": True}}))
        self.assertIn("pre-release", m.text)
        r = render.render_event(ev("PullRequestReviewEvent", {"action": "submitted", "review": {"state": "approved", "body": "ok"}, "pull_request": {"number": 2, "title": "T"}}))
        self.assertIn("✅", r.text)

    def test_events_as_github_sends_them_since_2025(self):
        # EN: no title, no link
        # RU: нет заголовка, нет ссылки
        pr = {"number": 7, "url": "https://api.github.com/repos/octocat/demo/pulls/7"}
        m = render.render_event(ev("PullRequestEvent", {"action": "merged", "pull_request": dict(pr)}))
        self.assertIn("PR merged", m.text)
        self.assertEqual(m.url, "https://github.com/octocat/demo/pull/7")
        r = {"action": "created", "review": {"state": "changes_requested", "body": "no"}, "pull_request": dict(pr)}
        self.assertIn("asks for changes", render.render_event(ev("PullRequestReviewEvent", r)).text)
        r["action"] = "updated"  # the same review again · то же ревью ещё раз
        self.assertIsNone(render.render_event(ev("PullRequestReviewEvent", r)))

    def test_push_without_commits_still_has_a_card(self):
        m = render.render_event(ev("PushEvent", {"ref": "refs/heads/main", "before": "a" * 40, "head": "b" * 40}))
        self.assertIn("Push", m.text)
        self.assertEqual(m.url, f"https://github.com/octocat/demo/compare/{'a' * 40}...{'b' * 40}")

    def test_forced_push(self):
        m = render.render_event(ev("PushEvent", {"ref": "refs/heads/main", "head": "b" * 40, "commits": [], "size": 0, "forced": True}))
        self.assertIn("Force push", m.text)

    def test_late_mark_goes_under_the_title(self):
        m = render.mark_late(render.render_event(ev("CreateEvent", {"ref_type": "branch", "ref": "fix"})), 25 * 3600 + 120)
        head, body = m.text.split("\n\n", 1)
        self.assertIn("🕓", head.splitlines()[-1])
        self.assertIn("25 hours ago", head)
        self.assertIn("alice", body)
        texts.set_lang("ru")
        try:
            self.assertEqual([render.ago(s) for s in (21 * 60, 3 * 3600, 2 * 86400)], ["21 минуту", "3 часа", "2 дня"])
        finally:
            texts.set_lang("en")

    def test_branch_name_is_not_damaged(self):
        self.assertEqual(render.branch("refs/heads/fix/refs/heads/x"), "fix/refs/heads/x")

    def test_value_of_a_found_secret_is_never_shown(self):
        m = render.secret_alert("a/b", {"secret_type": "token", "secret": "S3CRET", "html_url": "u"})
        self.assertNotIn("S3CRET", m.text)

    def test_invisible_characters_and_mentions(self):
        t = render.esc("a\x1b[31mb\u202ec @octocat")
        self.assertEqual(t, "a[31mbc @\u2060octocat")
        # EN: a name to copy stays as it is
        # RU: имя, которое копируют, остаётся как есть
        self.assertEqual(render.code("@types/node"), "<code>@types/node</code>")

    def test_long_workflow_name_is_cut(self):
        self.assertLess(len(render.ci_run("a/b", {"name": "x" * 9000}, "failure").text), 500)

    def test_hostile_text_is_fast(self):
        t0 = time.monotonic()
        render.quote("[" * 1_000_000); render.quote("<!--" * 250_000)
        self.assertLess(time.monotonic() - t0, 5)

    def test_russian(self):
        texts.set_lang("ru")
        try:
            self.assertIn("Новая звезда", render.render_event(ev("WatchEvent")).text)
            self.assertIn("Открыть на GitHub", render.render_event(ev("SomethingNewEvent")).label)
            self.assertIn("Слежу", render.startup("me", 3, ["CI"], [], None).text)
        finally:
            texts.set_lang("en")

    def test_unknown_event_has_fallback(self):
        self.assertIn("SomethingNewEvent", render.render_event(ev("SomethingNewEvent")).text)

    def test_ci_cards(self):
        run = {"name": "CI", "head_branch": "main", "event": "pull_request", "html_url": "u",
               "head_commit": {"message": "Fix\nmore"}, "actor": {"login": "bob"}}
        self.assertIn("CI failed", render.ci_run("a/b", run, "failure").text)
        self.assertIn("approval", render.ci_run("a/b", run, "action_required").text)
        self.assertTrue(render.ci_run("a/b", run, "success").silent)

    def test_alerts(self):
        d = render.dependabot("a/b", {"html_url": "u", "security_advisory": {"severity": "critical", "summary": "RCE", "cve_id": "CVE-1"},
                                       "dependency": {"package": {"name": "left-pad", "ecosystem": "npm"}}})
        self.assertIn("🔴", d.text)
        self.assertIn("left-pad", d.text)
        self.assertIn("secret", render.secret_alert("a/b", {"secret_type_display_name": "GitHub PAT"}).text)

    def test_footer_and_digest(self):
        self.assertIn("🖥 my-host · github-notify", render.footer("my-host"))
        self.assertIn("5 events more", render.digest(5, {"PushEvent": 5}).text)

    def test_startup_lists_degraded(self):
        m = render.startup("me", 14, ["CI"], ["alerts"], 2)
        self.assertIn("14", m.text)
        self.assertIn("alerts", m.text)
        self.assertTrue(m.silent)


if __name__ == "__main__":
    unittest.main()
