"""EN: Prometheus exporter: statistics of GitHub repositories for the dashboard.

   A scrape gets the metrics from memory at once. GitHub is asked in the background, every part at its own pace.
   Nothing is kept on the disk: after a restart everything is collected again, the history is in Prometheus.
RU: Экспортёр Prometheus: статистика репозиториев GitHub для дашборда.

   Метрики отдаются сразу из памяти. GitHub опрашивается в фоне, каждый раздел в своём темпе.
   На диске ничего не хранится: после перезапуска всё собирается заново, история остаётся в Prometheus.
"""
from __future__ import annotations

import calendar
import json
import threading
import time
from collections import Counter, defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__, stats
from .config import Config
from .ghapi import GHError, GitHub, RateLimited
from .logsetup import log
from .quiet import Quiet

# part -> how often to collect it, seconds · раздел -> как часто его собирать, секунды
PARTS = {"repos": 300, "pulls": 300, "ci": 300, "releases": 1800, "traffic": 3600, "alerts": 1800, "user": 600,
         # EN: PRs and issues of the user (search, its own limit of 30 a minute) and contributions (GraphQL)
         # RU: PR и issues пользователя (поиск, у него свой лимит 30 в минуту) и вклад (GraphQL)
         "activity": 1800}

META = {
    "github_repo_info": ("gauge", "Always 1, the labels describe the repository"),
    "github_repo_stars": ("gauge", "Stars"),
    "github_repo_forks": ("gauge", "Forks"),
    "github_repo_size_kilobytes": ("gauge", "Size of the repository"),
    "github_repo_pushed_timestamp_seconds": ("gauge", "Time of the last push"),
    "github_repo_created_timestamp_seconds": ("gauge", "Time of creation"),
    "github_repo_open_pull_requests": ("gauge", "Open pull requests"),
    "github_repo_open_pull_requests_from_forks": ("gauge", "Open pull requests from forks of other people"),
    "github_repo_open_issues": ("gauge", "Open issues without pull requests"),
    "github_repo_release_info": ("gauge", "Always 1, the labels describe the latest release"),
    "github_repo_release_published_timestamp_seconds": ("gauge", "Time of the latest release"),
    "github_repo_release_downloads": ("gauge", "Downloads of every file of the latest 3 releases"),
    "github_repo_downloads_total": ("gauge", "Downloads of all files of the latest 5 releases"),
    "github_ci_last_run_info": ("gauge", "Always 1, the labels describe the last finished run of the workflow"),
    "github_ci_last_run_success": ("gauge", "1 = the last run of the workflow passed"),
    "github_ci_last_run_timestamp_seconds": ("gauge", "Time of the last run of the workflow"),
    "github_ci_last_run_duration_seconds": ("gauge", "How long the last run took"),
    "github_ci_runs_recent": ("gauge", "Runs by result, among the latest 50"),
    "github_ci_runs_in_progress": ("gauge", "Runs that wait or work now"),
    "github_ci_runs_action_required": ("gauge", "Runs that wait for your approval"),
    "github_repo_traffic_views_14d": ("gauge", "Views in 14 days"),
    "github_repo_traffic_views_unique_14d": ("gauge", "Unique visitors in 14 days"),
    "github_repo_traffic_clones_14d": ("gauge", "Clones in 14 days"),
    "github_repo_traffic_clones_unique_14d": ("gauge", "Unique cloners in 14 days"),
    "github_repo_referrer_views_14d": ("gauge", "Views by the site people came from, 14 days"),
    "github_repo_path_views_14d": ("gauge", "Views by page, 14 days"),
    "github_security_alerts_open": ("gauge", "Open security alerts"),
    "github_user_followers": ("gauge", "Followers of the user"),
    "github_user_following": ("gauge", "Accounts the user follows"),
    "github_user_public_repos": ("gauge", "Public repositories of the user"),
    "github_user_pull_requests": ("gauge", "Pull requests of the user in all repositories on GitHub: state=merged or all"),
    "github_user_issues_opened": ("gauge", "Issues opened by the user in all repositories"),
    "github_user_contributions_year": ("gauge", "Contributions in the last 12 months, as in the calendar of the profile"),
    "github_user_contributions_year_kind": ("gauge", "Contributions in the last 12 months by kind: commits, pull_requests, issues, reviews, repositories, private"),
    "github_user_achievement_tier": ("gauge", "The tier of the achievement reached (0..4), counted from the numbers"),
    "github_user_achievement_next": ("gauge", "How many are needed for the next tier of the achievement (no metric = all tiers are taken)"),
    "github_exporter_up": ("gauge", "1 = the list of repositories was updated not long ago"),
    "github_exporter_info": ("gauge", "Version of the exporter"),
    "github_exporter_source_enabled": ("gauge", "0 = the part is off, the token has no rights for it"),
    "github_exporter_part_last_success_timestamp_seconds": ("gauge", "When the part was collected without errors"),
    "github_exporter_part_duration_seconds": ("gauge", "How long the part took the last time"),
    "github_exporter_part_errors_total": ("counter", "Errors by part"),
    "github_api_rate_remaining": ("gauge", "Requests to the GitHub API left in this hour"),
    "github_api_requests_total": ("counter", "Requests to the GitHub API since the start"),
}


def esc_label(v) -> str:
    return str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def num(v: float) -> str:
    """EN: All digits: the short format of Python turns the time 1797468072 into 1.79747e+09, hours away.
    RU: Все цифры: короткий формат Python превращает время 1797468072 в 1.79747e+09, это ошибка на часы.
    """
    return str(int(v)) if float(v).is_integer() else repr(round(float(v), 3))


def ts(s: str | None) -> float | None:
    try:
        return float(calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ")))
    except (TypeError, ValueError):
        return None


class Exporter(Quiet):
    def __init__(self, cfg: Config, gh: GitHub):
        self._quiet_init()
        self.cfg, self.gh = cfg, gh
        self.started = time.time()
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.samples: dict[str, list[tuple[str, dict, float]]] = {p: [] for p in PARTS}
        self.next_at = {p: 0.0 for p in PARTS}
        self.last_success = {p: 0.0 for p in PARTS}
        self.duration = {p: 0.0 for p in PARTS}
        self.errors: Counter = Counter()
        self.disabled: dict[str, str] = {}
        self.etags: dict[str, str] = {}
        self.cache: dict[str, object] = {}       # answers for 304 · ответы на случай 304
        self.repos: list[dict] = []
        self.passes = 0
        self.hb_at = time.time()

    # --- requests · запросы
    def get_cached(self, path: str, params: dict | None, keep, kind: type = list):
        """EN: GET with an ETag: 304 costs nothing, we return the answer from the last time.
           `keep` takes what we need out of the answer, only that stays in memory. The whole answers would fill it.
        RU: GET с ETag: 304 ничего не стоит, возвращаем ответ с прошлого раза.
           `keep` берёт из ответа нужное, в памяти остаётся только это. Целые ответы заняли бы её всю.
        """
        key = path + str(params)
        r = self.gh.get(path, params, etag=self.etags.get(key, ""))
        if r.status == 304 and key in self.cache:
            return 200, self.cache[key]
        if r.status != 200:
            return r.status, None
        if not isinstance(r.data, kind):
            raise GHError(f"{path}: an unexpected answer")
        self.etags[key] = r.etag
        self.cache[key] = keep(r.data)
        return 200, self.cache[key]

    def disable(self, part: str, why: str) -> None:
        if part not in self.disabled:
            log.warning("%s is off: %s", part, why)
        self.disabled[part] = why
        self.next_at[part] = time.time() + 86400

    def every_repo(self, fn) -> list:
        """EN: One repository may refuse: it was deleted a minute ago or has the feature turned off. The part goes off only when all refuse.
        RU: Один репозиторий может отказать: его только что удалили или в нём выключена эта функция. Раздел отключается, только когда отказали все.
        """
        out, refused, why = [], 0, None
        for r in self.repos:
            if self.stop.is_set():
                break
            try:
                out += fn(r)
            except PermissionError as e:
                refused, why = refused + 1, e
        if why and refused == len(self.repos):
            raise why
        return out

    # --- parts · разделы
    def c_repos(self) -> list:
        if self.cfg.github_token:
            items = self.gh.pages("/user/repos", {"affiliation": "owner"})
        else:
            items = self.gh.pages(f"/users/{self.cfg.github_user}/repos")
        items = self.cfg.mine(items)
        for name in self.cfg.unknown(items):
            self.warn_once(f"name:{name}", f"GITHUB_REPOS or EXCLUDE_REPOS: you have no repository {name}, check the name")
        items = [r for r in items if self.cfg.wanted(r["full_name"])]
        self.repos = [{k: r.get(k) for k in ("full_name", "default_branch", "open_issues_count")} for r in items]
        paths = tuple(f"/repos/{r['full_name']}/" for r in items)
        for key in [k for k in self.cache if k.startswith("/repos/") and not k.startswith(paths)]:
            self.cache.pop(key)                  # the repository is gone · репозитория больше нет
            self.etags.pop(key, None)
        out = []
        for r in items:
            L = {"repo": r["full_name"]}
            out.append(("github_repo_info", {**L, "language": r.get("language") or "", "license": (r.get("license") or {}).get("spdx_id") or "",
                                              "visibility": "private" if r.get("private") else "public",
                                              "archived": str(bool(r.get("archived"))).lower(), "default_branch": r.get("default_branch") or ""}, 1))
            out += [("github_repo_stars", L, r.get("stargazers_count", 0)), ("github_repo_forks", L, r.get("forks_count", 0)),
                    ("github_repo_size_kilobytes", L, r.get("size", 0))]
            for name, key in (("github_repo_pushed_timestamp_seconds", "pushed_at"), ("github_repo_created_timestamp_seconds", "created_at")):
                v = ts(r.get(key))
                if v is not None:
                    out.append((name, L, v))
        return out

    def c_pulls(self) -> list:
        def one(r: dict) -> list:
            n = r["full_name"]
            st, heads = self.get_cached(f"/repos/{n}/pulls", {"state": "open", "per_page": 100},
                                        lambda d: [((p.get("head") or {}).get("repo") or {}).get("full_name") for p in d])
            if st in (403, 404):
                raise PermissionError(f"no access to pulls ({st}), the token needs Pull requests: read")
            if st != 200:
                raise GHError(f"{n}/pulls: HTTP {st}")
            return [("github_repo_open_pull_requests", {"repo": n}, len(heads)),
                    ("github_repo_open_pull_requests_from_forks", {"repo": n}, sum(1 for h in heads if h not in (None, n))),
                    # EN: open_issues_count of the API = issues + pull requests
                    # RU: open_issues_count в API = issues + pull request
                    ("github_repo_open_issues", {"repo": n}, max(0, (r["open_issues_count"] or 0) - len(heads)))]
        return self.every_repo(one)

    def c_releases(self) -> list:
        def slim(d: list) -> list:
            return [(x.get("tag_name", ""), bool(x.get("prerelease")), ts(x.get("published_at")),
                     [(a.get("name", ""), a.get("download_count", 0)) for a in x.get("assets", [])]) for x in d if not x.get("draft")]

        def one(r: dict) -> list:
            n = r["full_name"]
            st, releases = self.get_cached(f"/repos/{n}/releases", {"per_page": 5}, slim)
            if st in (403, 404):
                raise PermissionError(f"no access to releases ({st}), the token needs Contents: read")
            if st != 200:
                raise GHError(f"{n}/releases: HTTP {st}")
            out = [("github_repo_release_downloads", {"repo": n, "tag": tag, "asset": name}, count)
                   for tag, _, _, files in releases[:3] for name, count in files]
            out.append(("github_repo_downloads_total", {"repo": n}, sum(count for *_, files in releases for _, count in files)))
            if releases:
                tag, pre, published, _ = releases[0]
                out.append(("github_repo_release_info", {"repo": n, "tag": tag, "prerelease": str(pre).lower()}, 1))
                if published is not None:
                    out.append(("github_repo_release_published_timestamp_seconds", {"repo": n}, published))
            return out
        return self.every_repo(one)

    def c_ci(self) -> list:
        def one(r: dict) -> list:
            n, main = r["full_name"], r["default_branch"] or "main"

            def slim(d: dict) -> list:
                fields = ("status", "conclusion", "name", "head_branch", "event", "created_at", "run_started_at", "updated_at", "path")
                return [{**{k: x.get(k) for k in fields}, "head": (x.get("head_repository") or {}).get("full_name")} for x in d.get("workflow_runs", [])]

            st, runs = self.get_cached(f"/repos/{n}/actions/runs", {"per_page": 50}, slim, dict)
            if st in (403, 404):
                raise PermissionError(f"no access to Actions ({st}), the token needs Actions: read")
            if st != 200:
                raise GHError(f"{n}/actions/runs: HTTP {st}")
            out = [("github_ci_runs_recent", {"repo": n, "conclusion": c}, v)
                   for c, v in Counter(x["conclusion"] or x["status"] or "?" for x in runs).items()]
            out.append(("github_ci_runs_in_progress", {"repo": n}, sum(1 for x in runs if x["status"] in ("queued", "in_progress", "waiting", "pending"))))
            out.append(("github_ci_runs_action_required", {"repo": n}, sum(1 for x in runs if "action_required" in (x["conclusion"], x["status"]))))
            seen = set()
            for x in sorted(runs, key=lambda y: y["created_at"] or "", reverse=True):
                if (x["path"] or "").startswith("dynamic/"):
                    # EN: runs of GitHub itself (Dependabot): every one has a new name
                    # RU: запуски самого GitHub (Dependabot): у каждого новое имя
                    continue
                if x["head_branch"] != main or x["head"] not in (None, n) or (x["event"] or "").startswith("pull_request"):
                    # EN: somebody's fork has a branch "main" too, its runs say nothing about ours
                    # RU: в чужом форке тоже есть ветка "main", её запуски ничего не говорят о нашей
                    continue
                wf = x["name"] or "workflow"
                if wf in seen or x["status"] != "completed" or x["conclusion"] in (None, "skipped", "neutral"):
                    continue
                seen.add(wf)
                L = {"repo": n, "workflow": wf}
                out.append(("github_ci_last_run_info", {**L, "conclusion": x["conclusion"], "event": x["event"] or "", "branch": main}, 1))
                out.append(("github_ci_last_run_success", L, int(x["conclusion"] == "success")))
                t0, t1 = ts(x["run_started_at"] or x["created_at"]), ts(x["updated_at"])
                if t0 and t1:
                    out += [("github_ci_last_run_timestamp_seconds", L, t1), ("github_ci_last_run_duration_seconds", L, max(0, t1 - t0))]
            return out
        return self.every_repo(one)

    def c_traffic(self) -> list:
        def one(r: dict) -> list:
            n, out = r["full_name"], []
            for kind in ("views", "clones"):
                st, d = self.get_cached(f"/repos/{n}/traffic/{kind}", None, lambda d: (d.get("count", 0), d.get("uniques", 0)), dict)
                if st in (403, 404):
                    raise PermissionError(f"no access to traffic ({st}), the token needs Administration: read")
                if st != 200:
                    raise GHError(f"{n}/traffic/{kind}: HTTP {st}")
                out += [(f"github_repo_traffic_{kind}_14d", {"repo": n}, d[0]), (f"github_repo_traffic_{kind}_unique_14d", {"repo": n}, d[1])]
            st, d = self.get_cached(f"/repos/{n}/traffic/popular/referrers", None, lambda d: [(x.get("referrer") or "", x.get("count", 0)) for x in d[:10]])
            out += [("github_repo_referrer_views_14d", {"repo": n, "referrer": name[:80]}, count) for name, count in d or []]
            st, d = self.get_cached(f"/repos/{n}/traffic/popular/paths", None, lambda d: [(x.get("path") or "", x.get("count", 0)) for x in d[:10]])
            out += [("github_repo_path_views_14d", {"repo": n, "path": (path.replace(f"/{n}", "", 1) or "/")[:80]}, count) for path, count in d or []]
            return out
        return self.every_repo(one)

    def c_alerts(self) -> list:
        """EN: No access = no metric. A zero would say that everything is fine.
        RU: Нет доступа = нет метрики. Ноль означал бы, что всё хорошо.
        """
        types = (("dependabot", "dependabot/alerts", {}, ("critical", "high", "medium", "low"),
                  lambda d: Counter(((a.get("security_advisory") or {}).get("severity") or "").lower() for a in d)),
                 # EN: GitHub puts the found secret itself into the answer, we don't want it
                 # RU: GitHub кладёт в ответ сам найденный секрет, нам он не нужен
                 ("secret_scanning", "secret-scanning/alerts", {"hide_secret": "true"}, ("secret",), lambda d: {"secret": len(d)}))

        def one(r: dict) -> list:
            n, out = r["full_name"], []
            for kind, path, extra, severities, slim in types:
                st, found = self.get_cached(f"/repos/{n}/{path}", {"state": "open", "per_page": 100, **extra}, slim)
                if st == 200:
                    out += [("github_security_alerts_open", {"repo": n, "type": kind, "severity": s}, found.get(s, 0)) for s in severities]
                elif st not in (403, 404):
                    raise GHError(f"{n}/{path}: HTTP {st}")
            if not out:
                raise PermissionError("no access to security alerts, the token needs the rights to read them")
            return out

        out = self.every_repo(one)
        for kind, *_ in types:
            if not any(labels["type"] == kind for _, labels, _ in out):
                self.warn_once(f"alerts:{kind}", f"no access to {kind} alerts, they are not in the metrics")
        return out

    def c_user(self) -> list:
        names = ("followers", "following", "public_repos")
        st, d = self.get_cached(f"/users/{self.cfg.github_user}", None, lambda d: {k: d.get(k, 0) for k in names}, dict)
        if st != 200:
            raise GHError(f"user: HTTP {st}")
        return [(f"github_user_{k}", {}, d[k]) for k in names]

    def c_activity(self) -> list:
        """EN: PRs and issues of the user (the GitHub search) and contributions of 12 months (GraphQL). Without GraphQL only the search.
        RU: PR и issues пользователя (поиск GitHub) и вклад за 12 месяцев (GraphQL). Без GraphQL только поиск.
        """
        u = self.cfg.github_user
        n = stats.totals(self.gh, u)
        out = [("github_user_pull_requests", {"state": "merged"}, n["merged"]), ("github_user_pull_requests", {"state": "all"}, n["prs"]),
               ("github_user_issues_opened", {}, n["issues"])]
        got, goal = stats.tier(n["merged"])
        A = {"achievement": "pull_shark"}
        out.append(("github_user_achievement_tier", A, got))
        if goal is not None:
            out.append(("github_user_achievement_next", A, goal))
        try:
            c = stats.contributions(self.gh, u)
        except (PermissionError, GHError) as e:
            # EN: the search is done, the part is useful without the contributions too
            # RU: поиск уже выполнен, раздел полезен и без вклада
            self.warn_once("contrib", f"contributions are not available: {e}")
            return out
        out.append(("github_user_contributions_year", {}, c["total"]))
        out += [("github_user_contributions_year_kind", {"kind": k}, c[k]) for k in stats.KINDS]
        self.recovered("contrib", "contributions")
        return out

    # --- the loop · цикл
    def collect(self, part: str) -> None:
        t0 = time.time()
        try:
            res = getattr(self, "c_" + part)()
        except RateLimited:
            raise
        except PermissionError as e:
            self.disable(part, str(e))
            return
        except GHError as e:
            self.errors[part] += 1
            self.warn_once("part:" + part, f"{part}: {e}")
            self.next_at[part] = time.time() + 60
            return
        with self.lock:
            self.samples[part] = res
        self.last_success[part] = time.time()
        self.duration[part] = time.time() - t0
        self.next_at[part] = time.time() + PARTS[part]
        self.recovered("part:" + part, part)
        self.disabled.pop(part, None)

    def tick(self) -> None:
        now = time.time()
        if now >= self.next_at["repos"]:
            self.collect("repos")
        if not self.repos:
            # EN: no repositories: their old numbers must go too
            # RU: репозиториев нет: их старые числа тоже должны исчезнуть
            with self.lock:
                self.samples = {p: [] for p in PARTS}
            return
        for part in PARTS:
            if self.stop.is_set():
                return
            if part != "repos" and now >= self.next_at[part]:
                self.collect(part)
        self.passes += 1
        if now - self.hb_at >= self.cfg.heartbeat_every:
            self.hb_at = now
            log.info("alive: repositories %s, requests to GitHub %s, errors %s, requests left %s%s", len(self.repos),
                     self.gh.requests, sum(self.errors.values()), self.gh.remaining,
                     ("; off: " + ", ".join(self.disabled)) if self.disabled else "")

    def run(self) -> None:
        c = self.cfg
        log.info("github-exporter %s started: user %s, GitHub token: %s, port %s", __version__, c.github_user,
                 "yes" if c.github_token else "NO (60 requests an hour, no traffic and alerts)", c.status_port)
        while not self.stop.is_set():
            wait = 20
            try:
                self.tick()
            except RateLimited as e:
                wait = max(30, min(e.reset - time.time() + 5, 3600))
                self.warn_once("ratelimit", f"{e}; waiting {wait:.0f} s")
            except Exception:
                self.errors["tick"] += 1
                if self._warned.get("tick", 0) == 0:
                    log.exception("the loop failed (repeats are only in DEBUG)")
                self._warned["tick"] = self._warned.get("tick", 0) + 1
            self.stop.wait(wait)
        log.info("stopped")

    # --- output · вывод
    def healthy(self) -> bool:
        return time.time() - (self.last_success["repos"] or self.started) <= self.cfg.health_max_age

    def render(self) -> str:
        by: dict[str, list[tuple[dict, float]]] = defaultdict(list)
        with self.lock:
            for part in PARTS:
                for name, labels, v in self.samples[part]:
                    by[name].append((labels, v))
        by["github_exporter_up"].append(({}, int(self.healthy())))
        by["github_exporter_info"].append(({"version": __version__}, 1))
        by["github_api_requests_total"].append(({}, self.gh.requests))
        if self.gh.remaining is not None:
            by["github_api_rate_remaining"].append(({}, self.gh.remaining))
        for part in PARTS:
            by["github_exporter_source_enabled"].append(({"part": part}, 0 if part in self.disabled else 1))
            by["github_exporter_part_errors_total"].append(({"part": part}, self.errors[part]))
            if self.last_success[part]:
                by["github_exporter_part_last_success_timestamp_seconds"].append(({"part": part}, self.last_success[part]))
                by["github_exporter_part_duration_seconds"].append(({"part": part}, round(self.duration[part], 3)))
        out = []
        for name in sorted(by):
            typ, help_ = META.get(name, ("gauge", ""))
            out += [f"# HELP {name} {help_}", f"# TYPE {name} {typ}"]
            for labels, v in by[name]:
                lab = ",".join(f'{k}="{esc_label(x)}"' for k, x in labels.items())
                out.append(f"{name}{{{lab}}} {num(v)}" if lab else f"{name} {num(v)}")
        return "\n".join(out) + "\n"

    def status(self) -> dict:
        return {"ok": self.healthy(), "repos": len(self.repos), "disabled_sources": self.disabled,
                "github_rate_remaining": self.gh.remaining, "uptime_s": int(time.time() - self.started),
                "last_success_age_s": {p: int(time.time() - t) for p, t in self.last_success.items() if t}}


def make_handler(exp: Exporter):
    class H(BaseHTTPRequestHandler):
        timeout = 10  # a silent connection must not hold a thread · молчащее соединение не должно держать поток

        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype):
            b = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if self.path == "/metrics":
                self._send(200, exp.render(), "text/plain; version=0.0.4")
            elif self.path == "/health":
                ok = exp.healthy()
                self._send(200 if ok else 503, "ok\n" if ok else "unhealthy\n", "text/plain")
            elif self.path == "/status":
                self._send(200, json.dumps(exp.status(), ensure_ascii=False, indent=1) + "\n", "application/json")
            else:
                self._send(404, "not found\n", "text/plain")
    return H


def serve(exp: Exporter, bind: str, port: int) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer((bind, port), make_handler(exp))
    threading.Thread(target=srv.serve_forever, daemon=True, name="metrics").start()
    return srv
