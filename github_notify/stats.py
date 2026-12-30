"""EN: Numbers for the exporter and for the weekly summary: counters of the GitHub search, contributions
   (GraphQL contributionsCollection), the progress of the Pull Shark achievement and the statistics of a week.
   Only reads, keeps no state.
RU: Числа для экспортёра и для сводки за неделю: счётчики поиска GitHub, вклад
   (GraphQL contributionsCollection), прогресс достижения Pull Shark и статистика за неделю.
   Только читает, состояния не хранит.
"""
from __future__ import annotations

import calendar
import time
from collections import Counter

from .ghapi import GHError, GitHub

# EN: Pull Shark: merged pull requests of the user, in any repository. Tiers x1..x4 as GitHub documents them.
# RU: Pull Shark: влитые pull request пользователя, в любом репозитории. Уровни x1..x4 по документации GitHub.
PULL_SHARK = (2, 16, 128, 1024)

CONTRIB = """query($login: String!, $from: DateTime, $to: DateTime) {
  user(login: $login) { contributionsCollection(from: $from, to: $to) {
    contributionCalendar { totalContributions }
    totalCommitContributions totalPullRequestContributions totalIssueContributions
    totalPullRequestReviewContributions totalRepositoryContributions restrictedContributionsCount } } }"""
KINDS = {"commits": "totalCommitContributions", "pull_requests": "totalPullRequestContributions",
         "issues": "totalIssueContributions", "reviews": "totalPullRequestReviewContributions",
         "repositories": "totalRepositoryContributions", "private": "restrictedContributionsCount"}
COMMENTS = ("IssueCommentEvent", "PullRequestReviewCommentEvent", "CommitCommentEvent")


def iso(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def ts(s) -> float | None:
    try:
        return float(calendar.timegm(time.strptime(str(s), "%Y-%m-%dT%H:%M:%SZ")))
    except (TypeError, ValueError):
        return None


def tier(n: int, tiers=PULL_SHARK) -> tuple[int, int | None]:
    """EN: (the tier reached 0..4, the next goal or None when all are taken).
    RU: (достигнутый уровень 0..4, следующая цель или None, когда взяты все).
    """
    got = sum(1 for t in tiers if n >= t)
    return got, (tiers[got] if got < len(tiers) else None)


def contributions(gh: GitHub, user: str, frm: float | None = None, to: float | None = None) -> dict:
    """EN: Contributions: the total (as in the calendar of the profile) and by kind. Without dates, the last 12 months.
       PermissionError = no token.
    RU: Вклад: всего (как в календаре профиля) и по видам. Без дат - за последние 12 месяцев.
       PermissionError = нет токена.
    """
    v = {"login": user}
    if frm is not None:
        v["from"], v["to"] = iso(frm), iso(to or time.time())
    d = gh.graphql(CONTRIB, v)
    c = ((d.get("user") or {}).get("contributionsCollection")) or {}
    if not c:
        raise GHError("GraphQL: no contributionsCollection")
    out = {k: int(c.get(f) or 0) for k, f in KINDS.items()}
    out["total"] = int((c.get("contributionCalendar") or {}).get("totalContributions") or 0)
    return out


def totals(gh: GitHub, user: str) -> dict:
    """EN: Search counters for all the time: PRs of the user (merged and all), issues of the user.
    RU: Счётчики поиска за всё время: PR пользователя (влитые и все), issues пользователя.
    """
    return {"merged": gh.search_count(f"is:pr author:{user} is:merged"),
            "prs": gh.search_count(f"is:pr author:{user}"),
            "issues": gh.search_count(f"is:issue author:{user}")}


def repo_events(gh: GitHub, name: str, since: float, pages: int = 3) -> list:
    """EN: Events of a repository not older than since (the API gives up to 300 of the last 30 days).
    RU: События репозитория не старше since (API отдаёт до 300 за последние 30 дней).
    """
    out = []
    for page in range(1, pages + 1):
        r = gh.get(f"/repos/{name}/events", {"per_page": 100, "page": page})
        if r.status != 200 or not isinstance(r.data, list):
            break
        out += [e for e in r.data if (ts(e.get("created_at")) or 0) >= since]
        if len(r.data) < 100 or any((ts(e.get("created_at")) or 0) < since for e in r.data):
            break
    return out


def week(gh: GitHub, user: str, repos: list[str], since: float, until: float, ci: bool = True,
         ignore: tuple = ("github-actions[bot]",)) -> dict:
    """EN: Statistics of [since, until]: search (PRs, issues), events of your repositories, failed CI, contributions.
       A part that did not answer is left out of the dict, so the message doesn't show it, instead of showing a zero.
    RU: Статистика за [since, until]: поиск (PR, issues), события ваших репозиториев, упавшие CI, вклад.
       Раздел, который не ответил, не попадает в dict, поэтому в сообщении его нет, а не показан ноль.
    """
    s, me = iso(since), user.lower()
    d: dict = {"since": since, "until": until}
    q = {"merged": f"is:pr author:{user} is:merged merged:>={s}",
         "opened": f"is:pr author:{user} created:>={s}",
         "prs_others": f"is:pr user:{user} -author:{user} created:>={s}",
         "issues_opened": f"is:issue user:{user} created:>={s}",
         "issues_closed": f"is:issue user:{user} closed:>={s}"}
    for k, query in q.items():
        try:
            d[k] = gh.search_count(query)
        except GHError:
            pass
    ev, per_repo = Counter(), Counter()
    seen_repos = 0
    for name in repos:
        try:
            evs = repo_events(gh, name, since)
        except GHError:
            continue
        seen_repos += 1
        for e in evs:
            actor = ((e.get("actor") or {}).get("login") or "")
            if actor in ignore:
                continue
            t, p, own = e.get("type", ""), e.get("payload") or {}, actor.lower() == me
            if t in COMMENTS and p.get("action") in (None, "created"):
                ev["comments_own" if own else "comments_others"] += 1
            elif t == "PullRequestReviewEvent":
                ev["reviews"] += 1
            elif t == "WatchEvent" and not own:
                ev["stars_events"] += 1
            elif t == "ForkEvent":
                ev["forks_events"] += 1
            elif t == "PushEvent":
                ev["pushes"] += 1
            elif t == "ReleaseEvent" and p.get("action") in (None, "published"):
                ev["releases"] += 1
            per_repo[name.rpartition("/")[2]] += 1
    if seen_repos:
        d.update(ev)
        for k in ("comments_own", "comments_others", "reviews", "stars_events", "forks_events", "pushes", "releases"):
            d.setdefault(k, 0)
        d["top"] = per_repo.most_common(3)
    if ci:
        fails, ok = 0, False
        for name in repos:
            try:
                r = gh.get(f"/repos/{name}/actions/runs", {"created": f">={s}", "status": "failure", "per_page": 1})
            except GHError:
                continue
            if r.status == 200 and isinstance(r.data, dict):
                fails, ok = fails + int(r.data.get("total_count") or 0), True
        if ok:
            d["ci_failed"] = fails
    try:
        d["contrib"] = contributions(gh, user, since, until)
    except (GHError, PermissionError):
        pass
    try:
        d["contrib_year"] = contributions(gh, user)["total"]
    except (GHError, PermissionError):
        pass
    try:
        d["merged_total"] = gh.search_count(f"is:pr author:{user} is:merged")
    except GHError:
        pass
    return d
