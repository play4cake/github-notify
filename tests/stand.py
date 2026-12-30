"""EN: A fake GitHub (port 8001) and a fake Telegram (port 8002) for tests of the container. CI starts it, see .github/workflows/ci.yml.

   A new star, a push and a merged PR appear after the first poll. GET http://127.0.0.1:8003 gives the texts that "Telegram" got.
RU: Поддельные GitHub (порт 8001) и Telegram (порт 8002) для тестов контейнера. Запускает CI, см. .github/workflows/ci.yml.

   После первого опроса появляются новая звезда, push и влитый PR. GET http://127.0.0.1:8003 отдаёт тексты, которые получил "Telegram".
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from tests.fakes import FakeGH, FakeTG

R = "octocat/hello-world"
gh, tg = FakeGH("0.0.0.0", 8001), FakeTG("0.0.0.0", 8002)
polls = []


def event(i, kind, payload):
    return {"id": str(i), "type": kind, "actor": {"login": "alice"}, "repo": {"name": R}, "payload": payload}


def events():
    polls.append(1)
    new = [event(2, "WatchEvent", {"action": "started"}),
           event(3, "PushEvent", {"ref": "refs/heads/main", "before": "a" * 40, "head": "b" * 40}),
           event(4, "PullRequestEvent", {"action": "merged", "number": 7, "pull_request": {"number": 7, "url": f"http://stand:8001/repos/{R}/pulls/7"}})]
    return 200, [event(1, "WatchEvent", {"action": "started"})] + (new if len(polls) > 1 else []), {}


gh.routes.update({
    "/user/repos": (200, [{"name": "hello-world", "full_name": R, "owner": {"login": "octocat"}, "stargazers_count": 42, "forks_count": 3,
                           "open_issues_count": 1, "default_branch": "main", "pushed_at": "2026-01-02T03:04:05Z", "private": False}], {}),
    f"/repos/{R}/events": events,
    f"/repos/{R}/compare/{'a' * 40}...{'b' * 40}": (200, {"status": "ahead", "total_commits": 1, "commits": [{"sha": "b" * 40, "commit": {"message": "Say hello"}}]}, {}),
    f"/repos/{R}/pulls/7": (200, {"number": 7, "title": "Add a greeting", "html_url": f"https://github.com/{R}/pull/7", "merged": True, "additions": 5, "deletions": 1, "changed_files": 2}, {}),
    f"/repos/{R}/actions/runs": (200, {"workflow_runs": []}, {}),
    f"/repos/{R}/pulls": (200, [], {}),
    f"/repos/{R}/releases": (200, [], {}),
    f"/repos/{R}/dependabot/alerts": (200, [], {}),
    f"/repos/{R}/secret-scanning/alerts": (200, [], {}),
    "/users/octocat": (200, {"followers": 5, "following": 1, "public_repos": 1}, {}),
    "/users/octocat/followers": (200, [], {}),
    "/search/issues": (200, {"total_count": 3, "items": []}, {"X-RateLimit-Resource": "search"}),
})


class Texts(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps(tg.texts, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 8003), Texts).serve_forever).start()
