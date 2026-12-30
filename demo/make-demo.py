#!/usr/bin/env python3
"""EN: Invented numbers for the demo.

  make-demo.py history FILE   30 days for Prometheus (OpenMetrics)
  make-demo.py serve          the numbers of this moment, http://0.0.0.0:9000/exporter and /notify
RU: Выдуманные числа для демо.

  make-demo.py history ФАЙЛ   30 дней для Prometheus (OpenMetrics)
  make-demo.py serve          числа на этот момент, http://0.0.0.0:9000/exporter и /notify
"""
import math
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DAY, STEP, DAYS = 86400, 1800, 30
USER = "octocat"
# EN:     name            stars  +a day  forks  issues  PRs  views  downloads  language
# RU:     имя             звёзды +в день форки  issues  PR   просм. скачив.    язык
REPOS = [("tiny-server",   214,   4.1,   31,     6,     2,   1900,   820,     "Go"),
         ("weather-cli",    96,   1.7,   12,     2,     1,    740,   310,     "Python"),
         ("pixel-fonts",    58,   0.9,    7,     0,     0,    420,   150,     "CSS"),
         ("hello-world",    23,   0.3,    9,     1,     0,    160,     0,     "Shell"),
         ("dotfiles",       11,   0.1,    2,     0,     0,     60,     0,     "Shell")]
KINDS = (("WatchEvent", 7), ("PushEvent", 4), ("IssueCommentEvent", 3), ("PullRequestEvent", 2), ("ForkEvent", 1), ("ci", 1))
PARTS = {"repos": 300, "pulls": 300, "ci": 300, "releases": 1800, "traffic": 3600, "alerts": 1800, "user": 600, "activity": 1800}
PULL_SHARK = (2, 16, 128, 1024)
# EN:       kind of contribution and its share
# RU:       вид вклада и его доля
CONTRIB = (("commits", 0.55), ("pull_requests", 0.2), ("issues", 0.03), ("reviews", 0.07), ("repositories", 0.05), ("private", 0.1))


def wave(t, seed, days=7.0):
    """EN: From 0 to 1, smooth and the same at every start.
    RU: От 0 до 1, плавно и одинаково при каждом запуске.
    """
    return 0.5 + 0.3 * math.sin(2 * math.pi * t / DAY / days + seed) + 0.2 * math.sin(2 * math.pi * t / DAY / 2.3 + seed * 5)


def exporter(t, now):
    """EN: All samples at the moment t: (metric, labels, value).
    RU: Все значения на момент t: (метрика, метки, значение).
    """
    left = (now - t) / DAY                           # days to the end of the history · дней до конца истории
    out = []
    for i, (name, stars, rate, forks, issues, prs, views, down, language) in enumerate(REPOS):
        L = {"repo": f"{USER}/{name}"}
        add = lambda metric, value, **more: out.append((metric, {**L, **more}, value))
        add("github_repo_info", 1, language=language, license="MIT", visibility="public", archived="false", default_branch="main")
        add("github_repo_stars", int(stars - rate * left - 2 * wave(t, i, 5)))
        add("github_repo_forks", int(forks - rate * left / 8))
        add("github_repo_open_issues", max(0, round(issues + 2 * wave(t, i + 2, 9) - 1)) if issues else 0)
        add("github_repo_open_pull_requests", prs)
        add("github_repo_open_pull_requests_from_forks", min(prs, 1))
        add("github_repo_pushed_timestamp_seconds", int(t - (i + 1) * 9000 - 7200 * wave(t, i)))
        add("github_repo_traffic_views_14d", int(views * (0.6 + 0.6 * wave(t, i, 11))))
        add("github_repo_traffic_views_unique_14d", int(views * 0.3 * (0.6 + 0.6 * wave(t, i, 11))))
        add("github_repo_traffic_clones_14d", int(views * 0.12 * (0.6 + 0.6 * wave(t, i + 1, 11))))
        add("github_repo_traffic_clones_unique_14d", int(views * 0.06 * (0.6 + 0.6 * wave(t, i + 1, 11))))
        for site, share in (("github.com", 0.4), ("google.com", 0.3), ("news.ycombinator.com", 0.1)):
            add("github_repo_referrer_views_14d", int(views * share), referrer=site)
        for path, share in (("/", 0.5), ("/releases", 0.15), ("/issues", 0.1)):
            add("github_repo_path_views_14d", int(views * share), path=path)
        for severity in ("critical", "high", "medium", "low"):
            add("github_security_alerts_open", int(name == "weather-cli" and severity == "medium" and left < 4), type="dependabot", severity=severity)
        add("github_security_alerts_open", 0, type="secret_scanning", severity="secret")
        failed = int(5 * wave(t, i + 3, 6))
        add("github_ci_runs_recent", 48 - failed, conclusion="success")
        add("github_ci_runs_recent", failed, conclusion="failure")
        add("github_ci_runs_action_required", int(name == "tiny-server" and left < 1))
        add("github_ci_runs_in_progress", 0)
        for workflow in ("CI", "Release")[: 2 if down else 1]:
            W = {"workflow": workflow}
            add("github_ci_last_run_success", int(name != "pixel-fonts" or workflow != "CI"), **W)
            add("github_ci_last_run_timestamp_seconds", int(t - (i + 1) * 8800), **W)
            add("github_ci_last_run_duration_seconds", 42 + 31 * i, **W)
        add("github_repo_downloads_total", int(down * (1 - left / 60)))
        if down:
            add("github_repo_release_info", 1, tag=f"v1.{i + 2}.0", prerelease="false")
            add("github_repo_release_published_timestamp_seconds", int(now - (i * 6 + 3) * DAY))
            for asset, share in (("linux-amd64.tar.gz", 0.6), ("windows-amd64.zip", 0.4)):
                add("github_repo_release_downloads", int(down * share * (1 - left / 60)), tag=f"v1.{i + 2}.0", asset=f"{name}-{asset}")
    out += [("github_user_followers", {}, int(37 - left / 4)), ("github_exporter_up", {}, 1), ("github_api_rate_remaining", {}, int(4900 - t % 3600 / 3600 * 900))]
    merged = int(95 - left * 0.8)
    contrib = int(640 - left * 1.5 + 8 * wave(t, 7))
    goal = next(n for n in PULL_SHARK if n > merged)
    out += [("github_user_pull_requests", {"state": "merged"}, merged), ("github_user_pull_requests", {"state": "all"}, merged + 9),
            ("github_user_issues_opened", {}, int(14 - left / 10)), ("github_user_contributions_year", {}, contrib),
            ("github_user_achievement_tier", {"achievement": "pull_shark"}, sum(1 for n in PULL_SHARK if merged >= n)),
            ("github_user_achievement_next", {"achievement": "pull_shark"}, goal)]
    out += [("github_user_contributions_year_kind", {"kind": k}, int(contrib * share)) for k, share in CONTRIB]
    for part, every in PARTS.items():
        P = {"part": part}
        out += [("github_exporter_source_enabled", P, 1), ("github_exporter_part_last_success_timestamp_seconds", P, int(t - t % every % 600)),
                ("github_exporter_part_duration_seconds", P, round(0.8 + len(part) * 0.3, 1)), ("github_exporter_part_errors_total", P, int(part == "traffic"))]
    return out


def notify(t, now):
    hours = (t - (now - DAYS * DAY)) / 3600
    out = [("github_notify_up", {}, 1), ("github_notify_info", {"version": "1.4.0"}, 1), ("github_notify_outbox", {}, 0), ("github_notify_repos", {}, len(REPOS)),
           ("github_notify_uptime_seconds", {}, int(hours * 3600)), ("github_notify_github_rate_remaining", {}, int(4890 - t % 3600 / 3600 * 900)),
           ("github_notify_source_disabled", {"source": "notifications"}, 1)]
    out += [("github_notify_sent_total", {"kind": k}, int(hours / 24 * n + 3 * wave(t, n, 1))) for k, n in KINDS]
    out += [("github_notify_events_total", {"what": w}, int(hours / 24 * n)) for w, n in (("gh_errors", 0.5), ("tg_errors", 0.2), ("pass_errors", 0))]
    # EN: delivery: through the optional gateway, by the bot when the gateway refused, and events that GitHub showed late
    # RU: доставка: через необязательный шлюз, через бота, когда шлюз отказал, и события, которые GitHub показал с опозданием
    sent = sum(n for _, n in KINDS)
    out += [("github_notify_events_total", {"what": w}, int(hours / 24 * n)) for w, n in
            (("sent_gateway", sent - 1), ("sent_direct", 0), ("sent_fallback", 0.6), ("events_late", 0.4))]
    return out


JOBS = {"github-exporter": exporter, "github-notify": notify}


def line(name, labels, value, stamp=""):
    return f"{name}{{{','.join(f'{k}=\"{v}\"' for k, v in labels.items())}}} {value}{stamp}\n"


def history(path):
    now = int(time.time())
    series = {}
    for t in range(now - DAYS * DAY, now, STEP):
        for job, samples in JOBS.items():
            extra = {"job": job, "instance": f"{job}:8080"}
            for name, labels, value in samples(t, now) + [("up", {}, 1)]:
                series.setdefault(name, {}).setdefault(line("", {**labels, **extra}, "").strip(), []).append((value, t))
    with open(path, "w", encoding="utf-8") as f:
        for name, rows in series.items():
            f.write(f"# TYPE {name} unknown\n")
            for labels, points in rows.items():
                f.writelines(f"{name}{labels} {v} {t}\n" for v, t in points)
        f.write("# EOF\n")


class Page(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        samples = JOBS.get("github-" + self.path.strip("/"))
        t = time.time()
        body = "".join(line(*s) for s in samples(t, t)).encode() if samples else b""
        self.send_response(200 if samples else 404)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    if sys.argv[1:2] == ["history"]:
        history(sys.argv[2])
    else:
        ThreadingHTTPServer(("0.0.0.0", 9000), Page).serve_forever()
