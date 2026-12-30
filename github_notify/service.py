"""EN: The loop: ask GitHub -> cards -> queue -> Telegram. The state is in SQLite.
RU: Цикл: опрос GitHub -> карточки -> очередь -> Telegram. Состояние в SQLite.
"""
from __future__ import annotations

import calendar
import re
import threading
import time
from collections import Counter

from . import __version__, render, stats
from .config import Config
from .ghapi import GHError, GitHub, RateLimited, TooBig
from .logsetup import journal, log
from .quiet import Quiet
from .render import Msg
from .state import State
from .telegram import Telegram, TgError
from .texts import t


class Service(Quiet):
    def __init__(self, cfg: Config, gh: GitHub, state: State, tg: Telegram | None, dry_run: bool = False):
        self.cfg, self.gh, self.st, self.tg, self.dry = cfg, gh, state, tg, dry_run
        self.stop = threading.Event()
        self.started = time.time()
        self.last_ok = 0.0
        self.last_error = ""
        self.counters: Counter = Counter()       # for /metrics · для /metrics
        self.sent_by_kind: Counter = Counter()
        self.disabled: dict[str, str] = {}  # source -> why it is off (no rights) · источник -> почему он выключен (нет прав)
        self.next_at: dict[str, float] = {}
        self.printed: list[Msg] = []             # dry-run: what it would send · dry-run: что было бы отправлено
        self.repos: list[dict] = []
        self._quiet_init()
        self.hb_base: Counter = Counter()
        self.alert_count: int | None = None
        # EN: repositories that refused to show their runs
        # RU: репозитории, которые отказались показать свои запуски
        self.no_ci: set[str] = set()

    # --- helpers · вспомогательное
    def due(self, name: str, every: int) -> bool:
        now = time.time()
        if now >= self.next_at.get(name, 0):
            self.next_at[name] = now + every
            return True
        return False

    def heartbeat(self) -> None:
        c = self.counters
        d = {k: c[k] - self.hb_base[k] for k in ("passes", "sent", "tg_errors", "gh_errors", "events_new")}
        self.hb_base = Counter(c)
        log.info("alive: passes %s, new events %s, sent %s, errors of GitHub %s and Telegram %s; "
                 "in the queue %s; requests to GitHub left %s%s", d["passes"], d["events_new"], d["sent"], d["gh_errors"],
                 d["tg_errors"], self.st.outbox_size() if not self.dry else 0, self.gh.remaining,
                 ("; off: " + ", ".join(self.disabled)) if self.disabled else "")

    def disable(self, source: str, why: str) -> None:
        if source not in self.disabled:
            log.warning("%s is off: %s", source, why)
        self.disabled[source] = why
        # EN: one more try in a day: maybe the token has the right by then
        # RU: ещё одна попытка через сутки: может быть, у токена уже появится право
        self.next_at[source] = time.time() + 86400
        self.counters["source_disabled"] += 1

    def off(self, source: str) -> bool:
        if source in self.disabled and time.time() >= self.next_at.get(source, 0):
            del self.disabled[source]
        return source in self.disabled

    def muted(self, actor: str) -> bool:
        return actor in self.cfg.ignore_actors

    def own(self, actor: str) -> bool:
        return actor.lower() == self.cfg.github_user.lower()

    def _seen(self, key: str) -> None:
        if not self.dry:
            self.st.mark(key)

    def emit(self, msg: Msg, mark: list[str] | None = None) -> None:
        if self.dry:
            self.printed.append(msg)
            return
        self.st.enqueue(msg.text, msg.label, msg.url, msg.silent, msg.kind, mark)

    # --- the list of repositories · список репозиториев
    def refresh_repos(self) -> None:
        if self.repos and not self.due("repos", self.cfg.repos_every):
            return
        try:
            if self.cfg.github_token:
                items = self.gh.pages("/user/repos", {"affiliation": "owner", "sort": "full_name"})
            else:
                items = self.gh.pages(f"/users/{self.cfg.github_user}/repos")
        except RateLimited:
            raise
        except GHError as e:
            if self.repos:
                log.warning("the list of repositories is old: %s", e)
                return
            raise
        items = self.cfg.mine(items)
        for name in self.cfg.unknown(items):
            self.warn_once(f"name:{name}", f"GITHUB_REPOS or EXCLUDE_REPOS: you have no repository {name}, check the name")
        items = [r for r in items if self.cfg.wanted(r["full_name"]) and not r.get("archived")]
        snap = self.st.get("repos")
        cur = {r["full_name"]: {"stars": r.get("stargazers_count", 0), "private": bool(r.get("private"))} for r in items}
        if snap is None:
            log.info("first start: %s repositories. Old events are remembered without messages", len(items))
        if snap is not None:
            for r in items:
                n = r["full_name"]
                if n not in snap and not self.dry:
                    log.info("new repository: %s", n)
                    self.emit(render.new_repo(r), [f"repo:{n}"])
                elif n in snap and r.get("stargazers_count", 0) < snap[n]["stars"]:
                    self.emit(render.stars_dropped(n, snap[n]["stars"], r["stargazers_count"]))
            for n in snap:
                if n not in cur:
                    log.info("the repository is not in the list any more: %s", n)
                    self.emit(render.repo_gone(n))
        if not self.dry:
            self.st.set("repos", cur)
        self.repos = items

    # --- events · события
    def get_events(self, name: str, etag: str):
        # EN: a page with a hundred long comments may be huge, then we ask for less
        # RU: страница с сотней длинных комментариев бывает огромной, тогда просим меньше
        for n in (100, 30, 10, 3):
            try:
                return self.gh.get(f"/repos/{name}/events", {"per_page": n}, etag=etag)
            except TooBig as e:
                self.warn_once(f"big:{name}", f"{e}, asking for fewer events")
        raise GHError(f"{name}/events: too long")

    def poll_events(self, repo: dict) -> None:
        name = repo["full_name"]
        base = f"base:{name}"
        etag = self.st.get(f"etag:{name}", "")
        r = self.get_events(name, etag)
        if r.status == 304:
            return
        if r.status != 200 or not isinstance(r.data, list):
            raise GHError(f"{name}/events: HTTP {r.status}")
        events = sorted(r.data, key=lambda e: int(e["id"]))        # the oldest first · сначала самые старые
        first = self.st.get(base) is None and not self.dry
        if first:
            self.st.mark(*[f"ev:{e['id']}" for e in events])
            self.st.set(base, True)
            log.info("%s: %s old events remembered, only new ones will be sent", name, len(events))
        else:
            fresh = [e for e in events if not self.st.seen(f"ev:{e['id']}")]
            if self.dry:
                fresh = fresh[-3:]
            for e in fresh:
                self.handle_event(e)
        if not self.dry:
            self.st.set(f"etag:{name}", r.etag)

    def handle_event(self, e: dict) -> None:
        actor = (e.get("actor") or {}).get("login", "")
        key = f"ev:{e['id']}"
        if self.muted(actor) or (self.own(actor) and self.cfg.own_activity == "off"):
            self.counters["events_muted"] += 1
            self._seen(key)
            return
        self.enrich(e)
        msg = render.render_event(e)
        if msg is None:
            self.counters["events_skipped"] += 1
            self._seen(key)
            return
        if self.own(actor) and self.cfg.own_activity == "quiet":
            msg.silent = True
        age = self.age(e)
        if self.cfg.late_after and age is not None and age >= self.cfg.late_after:
            render.mark_late(msg, age)
            self.counters["events_late"] += 1
            log.info("%s %s: GitHub showed the event %s late", e.get("type"), (e.get("repo") or {}).get("name", "?"), render.ago(age))
        self.counters["events_" + e.get("type", "?")] += 1
        self.counters["events_new"] += 1
        log.debug("event %s %s from %s", e.get("type"), e.get("id"), actor)
        self.emit(msg, [key])

    @staticmethod
    def age(e: dict) -> float | None:
        """EN: Seconds since the event (created_at). No date or a strange one -> None, and no mark.
        RU: Сколько секунд прошло с события (created_at). Даты нет или она странная -> None, и без пометки.
        """
        try:
            return time.time() - calendar.timegm(time.strptime(str(e.get("created_at")), "%Y-%m-%dT%H:%M:%SZ"))
        except (ValueError, OverflowError):
            return None

    def enrich(self, e: dict) -> None:
        """EN: GitHub cuts the events: a PR without its title, a push without its commits. One more request gets them.
        RU: GitHub урезает события: PR без заголовка, push без коммитов. Их получаем ещё одним запросом.
        """
        p = e.get("payload") or {}
        if e.get("type") == "PushEvent":
            return self.enrich_push((e.get("repo") or {}).get("name", ""), p)
        if p.get("action") in ("labeled", "unlabeled", "assigned", "unassigned", "updated"):
            return  # no card for these, so no request · для них нет карточки, поэтому нет и запроса
        if e.get("type") not in ("PullRequestEvent", "IssuesEvent", "IssueCommentEvent", "PullRequestReviewEvent",
                                 "PullRequestReviewCommentEvent"):
            return
        for key in ("pull_request", "issue"):
            obj = p.get(key)
            if not isinstance(obj, dict) or obj.get("title") or not str(obj.get("url") or "").startswith(self.gh.base + "/"):
                continue
            try:
                r = self.gh.get(obj["url"].replace(self.gh.base, "", 1))
            except GHError as ex:
                log.debug("no details for %s: %s", key, ex)
                continue
            if r.status == 200 and isinstance(r.data, dict):
                for f in ("title", "html_url", "body", "merged", "additions", "deletions", "changed_files", "number"):
                    if f in r.data and (f not in obj or f in ("title", "html_url")):
                        obj[f] = r.data[f]
                self.counters["enriched"] += 1

    def enrich_push(self, repo: str, p: dict) -> None:
        before, head = str(p.get("before") or ""), str(p.get("head") or "")
        if "commits" in p or not repo or not head or not before.strip("0"):
            return
        try:
            r = self.gh.get(f"/repos/{repo}/compare/{before}...{head}")
        except GHError as ex:
            log.debug("no commits for the push: %s", ex)
            return
        # EN: a private repository needs Contents: read
        # RU: приватному репозиторию нужно Contents: read
        if r.status != 200 or not isinstance(r.data, dict):
            log.debug("no commits for the push to %s: HTTP %s", repo, r.status)
            return
        p["commits"] = [{"sha": c.get("sha"), "message": (c.get("commit") or {}).get("message")} for c in r.data.get("commits") or []]
        p["size"] = r.data.get("total_commits", len(p["commits"]))
        p["forced"] = r.data.get("status") in ("diverged", "behind")
        self.counters["enriched"] += 1

    # --- followers · подписчики
    def poll_followers(self) -> None:
        if not self.cfg.watch_followers or not self.due("followers", self.cfg.followers_every):
            return
        cur = sorted(u["login"] for u in self.gh.pages(f"/users/{self.cfg.github_user}/followers", max_pages=10))
        old = self.st.get("followers")
        if old is not None:
            new = [l for l in cur if l not in old]
            gone = [l for l in old if l not in cur]
            for m in render.followers(new, gone):
                self.emit(m)
        if not self.dry:
            self.st.set("followers", cur)

    # --- CI · CI (автопроверки)
    def poll_ci(self, repo: dict) -> None:
        if not self.cfg.watch_ci or self.off("ci"):
            return
        name = repo["full_name"]
        if time.time() < self.next_at.get(f"ci:{name}", 0):
            return
        etag = self.st.get(f"runs_etag:{name}", "")
        r = self.gh.get(f"/repos/{name}/actions/runs", {"per_page": 15}, etag=etag)
        if r.status in (403, 404):
            # EN: One repository may be deleted a minute ago or have no Actions, the others go on.
            # RU: Один репозиторий могли только что удалить, или в нём нет Actions, остальные продолжают работать.
            self.next_at[f"ci:{name}"] = time.time() + 3600
            self.no_ci.add(name)
            if self.no_ci >= {x["full_name"] for x in self.repos}:
                self.disable("ci", f"no access to Actions ({r.status}), the token needs Actions: read")
            return
        self.no_ci.discard(name)
        if r.status == 304:
            return
        if r.status != 200 or not isinstance(r.data, dict):
            raise GHError(f"{name}/actions/runs: HTTP {r.status}")
        runs = sorted(r.data.get("workflow_runs", []), key=lambda x: x["id"])
        first = self.st.get(f"runs_base:{name}") is None and not self.dry
        for run in runs:
            outcome = run.get("conclusion") if run.get("status") == "completed" else run.get("status")
            if outcome not in ("failure", "timed_out", "startup_failure", "action_required", "success"):
                continue
            if outcome == "startup_failure":
                outcome = "failure"
            key = f"run:{run['id']}:{run.get('run_attempt', 1)}:{outcome}"
            if self.st.seen(key) and not self.dry:
                continue
            if first or (outcome == "success" and not self.cfg.notify_ci_success):
                self.st.mark(key)
                continue
            self.counters["ci_" + outcome] += 1
            self.emit(render.ci_run(name, run, outcome), [key])
        if not self.dry:
            self.st.set(f"runs_base:{name}", True)
            self.st.set(f"runs_etag:{name}", r.etag)

    # --- security alerts · алерты безопасности
    def poll_alerts(self, repos: list[dict]) -> None:
        if not self.cfg.watch_alerts or not self.cfg.github_token or not self.due("alerts", self.cfg.alerts_every):
            return
        total = 0
        for src, path, fn in (("dependabot", "dependabot/alerts", render.dependabot),
                              ("secrets", "secret-scanning/alerts", render.secret_alert)):
            if self.off(src):
                continue
            refused = 0
            for repo in repos:
                if self.stop.is_set():
                    return
                name = repo["full_name"]
                # EN: GitHub puts the found secret itself into the answer, we don't want it
                # RU: GitHub кладёт в ответ сам найденный секрет, нам он не нужен
                r = self.gh.get(f"/repos/{name}/{path}", {"state": "open", "per_page": 50, **({"hide_secret": "true"} if src == "secrets" else {})})
                if r.status in (403, 404):
                    # EN: "disabled" = this repository has the feature turned off
                    # RU: "disabled" = в этом репозитории функция выключена
                    refused += "disabled" not in str(r.data).lower()
                    continue
                if r.status != 200 or not isinstance(r.data, list):
                    continue
                base = f"alerts_base:{src}:{name}"
                first = self.st.get(base) is None and not self.dry
                for al in r.data:
                    total += 1
                    key = f"alert:{src}:{name}:{al.get('number')}"
                    if self.st.seen(key) and not self.dry:
                        continue
                    if first:
                        self.st.mark(key)
                        continue
                    self.counters["alerts_" + src] += 1
                    self.emit(fn(name, al), [key])
                if not self.dry:
                    self.st.set(base, True)
            if repos and refused == len(repos):
                self.disable(src, "no access, the token needs the right to read these alerts")
        self.alert_count = total

    # --- personal notifications (classic token only) · личные уведомления (только классический токен)
    def poll_notifications(self) -> None:
        if self.cfg.watch_notifications == "off" or not self.cfg.github_token or self.off("notifications"):
            return
        r = self.gh.get("/notifications", {"all": "false"}, modified=self.st.get("notif_mod", ""))
        if r.status == 304:
            return
        if r.status in (401, 403, 404):
            return self.disable("notifications", "needs a classic token with the right notifications")
        if r.status != 200 or not isinstance(r.data, list):
            return
        first = self.st.get("notif_base") is None and not self.dry
        for n in sorted(r.data, key=lambda x: x.get("updated_at", "")):
            key = f"notif:{n['id']}:{n.get('updated_at')}"
            if (self.st.seen(key) and not self.dry) or not self.cfg.wanted((n.get("repository") or {}).get("full_name") or ""):
                continue
            if first:
                self.st.mark(key)
                continue
            self.counters["notifications"] += 1
            self.emit(render.notification(n), [key])
        if not self.dry:
            self.st.set("notif_base", True)
            self.st.set("notif_mod", r.last_modified)

    # --- the weekly summary · сводка за неделю
    def weekly_slot(self, now: float | None = None) -> float:
        """EN: The last moment of WEEKLY_AT (unix time), not later than now.
        RU: Последний момент WEEKLY_AT (время unix), не позже чем сейчас.
        """
        day, h, m = self.cfg.weekly_at
        off, now = self.cfg.weekly_tz, time.time() if now is None else now
        local = now + off
        midnight = local - local % 86400
        slot = midnight - ((time.gmtime(local).tm_wday - day) % 7) * 86400 + h * 3600 + m * 60
        if slot > local:
            slot -= 7 * 86400
        return slot - off

    def weekly_snapshot(self) -> dict:
        fl = self.st.get("followers")
        return {"t": time.time(), "stars": sum(int(r.get("stargazers_count") or 0) for r in self.repos),
                "forks": sum(int(r.get("forks_count") or 0) for r in self.repos),
                "followers": len(fl) if isinstance(fl, list) else None,
                "merged": self._merged_total()}

    def _merged_total(self) -> int | None:
        """EN: None when the GitHub search (its own limit: 30 a minute) does not answer: then only this line is left out
           of the summary, and the summary itself is not lost.
        RU: None, когда поиск GitHub (свой лимит: 30 в минуту) не отвечает: тогда из сводки выпадает
           только эта строка, а сама сводка не теряется.
        """
        try:
            return self.gh.search_count(f"is:pr author:{self.cfg.github_user} is:merged")
        except GHError as e:
            log.warning("weekly summary: the search for merged PRs did not answer (%s), the line is left out", e)
            return None

    def weekly_data(self, since: float, prev: dict, now: dict) -> dict:
        d = stats.week(self.gh, self.cfg.github_user, [r["full_name"] for r in self.repos], since, time.time(),
                       ci=self.cfg.watch_ci and "ci" not in self.disabled, ignore=tuple(self.cfg.ignore_actors))
        d["prev"], d["now"] = prev, now
        return d

    def weekly(self) -> None:
        """EN: At WEEKLY_AT one message with the numbers of the week. The first start only remembers where to count from.
           A summary missed while the service was stopped is sent at the start, for the whole period.
        RU: Во время WEEKLY_AT одно сообщение с числами за неделю. Первый запуск только запоминает, откуда считать.
           Сводка, пропущенная, пока служба была остановлена, отправляется при запуске, за весь период.
        """
        if not self.cfg.weekly_at or self.dry or not self.repos:
            return
        slot = self.weekly_slot()
        last, key = self.st.get("weekly:last"), f"weekly:{int(slot)}"
        if (last is not None and slot <= last) or self.st.seen(key):
            return
        now = self.weekly_snapshot()
        if last is None:
            self.st.set("weekly:snap", now)
            self.st.set("weekly:last", slot)
            log.info("weekly summary: the starting point is remembered, the first summary comes on %s", time.strftime(
                "%a %H:%M", time.gmtime(self.weekly_slot(slot + 8 * 86400) + self.cfg.weekly_tz)))
            return
        prev = self.st.get("weekly:snap") or {}
        # EN: the period starts at the last slot, not at the snapshot: the first one may be from the middle of the week
        # RU: период начинается с прошлого срока, а не со снимка: первый снимок может быть из середины недели
        since = last
        if (prev.get("t") or 0) > last + 86400:
            # EN: a snapshot made long after the start of the period would give wrong deltas: stars from events then
            # RU: снимок, сделанный намного позже начала периода, дал бы неверную разницу: тогда звёзды берём из событий
            prev = {}
        msg = render.weekly(self.cfg.github_user, self.weekly_data(since, prev, now), self.cfg.weekly_tz)
        self.emit(msg, [key])
        self.st.set("weekly:snap", now)
        self.st.set("weekly:last", slot)
        self.counters["weekly"] += 1
        log.info("weekly summary is in the queue (since %s)", time.strftime("%Y-%m-%d %H:%M", time.gmtime(since + self.cfg.weekly_tz)))

    def weekly_preview(self, days: int = 7) -> Msg:
        """EN: For the command weekly-preview: the summary of the last days, without the state (stars from events).
        RU: Для команды weekly-preview: сводка за последние дни, без сохранённого состояния (звёзды из событий).
        """
        self.refresh_repos()
        now = self.weekly_snapshot()
        return render.weekly(self.cfg.github_user, self.weekly_data(time.time() - days * 86400, {}, now), self.cfg.weekly_tz)

    # --- sending · отправка
    def flush(self) -> None:
        """EN: The queue -> Telegram. Everything above MAX_PER_PASS becomes one message, but never a security alert:
           nobody should be able to hide it behind a flood of comments.
        RU: Очередь -> Telegram. Всё сверх MAX_PER_PASS становится одним сообщением, но не алерт безопасности:
           никто не должен иметь возможность спрятать его за потоком комментариев.
        """
        if self.dry or not self.tg:
            return
        rows = self.st.pending(200)
        if len(rows) > self.cfg.max_per_pass:
            # EN: the weekly summary is not hidden either
            # RU: сводка за неделю тоже не прячется
            extra = [r for r in rows if r[5] not in ("alert", "weekly")][self.cfg.max_per_pass - 1:]
            if extra:
                d = render.digest(len(extra), dict(Counter(r[5] or "event" for r in extra)))
                for r in extra:
                    self.st.done(r[0])
                self.st.enqueue(d.text, None, None, True, "digest")
                rows = self.st.pending(200)
        for i, text, label, url, silent, kind, attempts, created in rows:
            try:
                # EN: the footer is only for the bot: the gateway signs messages itself
                # RU: подпись только для бота: шлюз подписывает сообщения сам
                self.tg.send(text, (label, url) if url and label else None, bool(silent),
                             level=self.level(kind), created=created, footer=render.footer(self.cfg.host_label))
            except TgError as e:
                self.counters["tg_errors"] += 1
                self.st.failed(i, str(e))
                if e.drop:
                    log.error("message %s [%s] dropped: %s", i, kind, e)
                    self.st.done(i)
                    continue
                if e.retry_after:
                    self.warn_once("tg", f"Telegram asks to wait {e.retry_after} s, the message stays in the queue")
                    self.stop.wait(min(e.retry_after, 60))
                    break
                if e.permanent and attempts >= 3:
                    log.error("message %s [%s] dropped, Telegram refused it %s times: %s", i, kind, attempts + 1, e)
                    self.st.done(i)
                    continue
                self.warn_once("tg", f"Telegram: {e}; the message stays in the queue until the next pass")
                break
            else:
                self.st.done(i)
                self.counters["sent"] += 1
                self.sent_by_kind[kind or "event"] += 1
                journal(kind or "event", text, url, bool(silent))
                self.recovered("tg", "Telegram")
                route = getattr(self.tg, "last_route", "") or "direct"
                self.counters["sent_" + route] += 1
                if route == "fallback":
                    self.warn_once("gateway", "the alert gateway did not take the message, it went to the bot directly")
                elif route == "gateway":
                    self.recovered("gateway", "the alert gateway")
                log.info("sent [%s]%s%s %s", kind or "event", " (no sound)" if silent else "",
                         {"gateway": " through the gateway", "fallback": " bypassing the gateway"}.get(route, ""), self.title(text))

    @staticmethod
    def level(kind: str | None) -> str:
        """EN: The level for the gateway: security alerts are critical, summaries and the start are info, the rest is a warning.
           The sound is set by the message (silent), not by the level.
        RU: Уровень для шлюза: алерты безопасности - crit, сводки и запуск - info, остальное - warn.
           Звук задаёт сообщение (silent), а не уровень.
        """
        if kind == "alert":
            return "crit"
        if kind in ("digest", "startup", "weekly", "test"):
            return "info"
        return "warn"

    @staticmethod
    def title(text: str) -> str:
        """EN: One line for the log: the title and the repository without HTML.
        RU: Одна строка для журнала: заголовок и репозиторий без HTML.
        """
        lines = [re.sub(r"<[^>]+>", "", l).strip() for l in text.splitlines() if l.strip()]
        return " · ".join(lines[:2])[:160]

    # --- one pass · один проход
    def pass_once(self) -> None:
        self.refresh_repos()
        errors = 0
        for repo in self.repos:
            # EN: the container is stopping: the rest waits for the next start
            # RU: контейнер останавливается: остальное ждёт следующего запуска
            if self.stop.is_set():
                return
            for fn in (self.poll_events, self.poll_ci):
                key = f"gh:{repo['full_name']}:{fn.__name__}"
                try:
                    fn(repo)
                    self.recovered(key, f"{repo['full_name']} ({fn.__name__})")
                except RateLimited:
                    raise
                except GHError as e:
                    errors += 1
                    self.counters["gh_errors"] += 1
                    self.warn_once(key, f"{repo['full_name']}: {e}")
        for fn in (self.poll_followers, self.poll_notifications):
            try:
                fn()
            except RateLimited:
                raise
            except GHError as e:
                errors += 1
                self.warn_once(fn.__name__, f"{fn.__name__}: {e}")
        try:
            self.poll_alerts(self.repos)
        except RateLimited:
            raise
        except GHError as e:
            self.warn_once("poll_alerts", f"poll_alerts: {e}")
        try:
            self.weekly()
            self.recovered("weekly", "the weekly summary")
        except RateLimited:
            raise
        except GHError as e:
            self.warn_once("weekly", f"the weekly summary: {e}; trying again in the next pass")
        self.flush()
        self.counters["passes"] += 1
        if self.gh.remaining is not None and self.gh.remaining < 200:
            self.warn_once("rate", f"few requests to GitHub left in this hour: {self.gh.remaining}")
        elif self.gh.remaining is not None:
            self.recovered("rate", "the GitHub rate limit")
        if self.due("heartbeat", self.cfg.heartbeat_every) and self.counters["passes"] > 1:
            self.heartbeat()
        if self.due("prune", 86400) and not self.dry:
            n = self.st.prune(self.cfg.keep_days)
            if n:
                log.info("old marks removed: %s", n)
        # EN: something answered, so the service works
        # RU: кто-то ответил, значит служба работает
        if errors < max(1, len(self.repos)):
            self.last_ok = time.time()
            self.last_error = ""
        else:
            self.last_error = "GitHub does not answer"

    def sources(self) -> tuple[list[str], list[str]]:
        on = [t("s_events")]
        if self.cfg.watch_followers:
            on.append(t("s_followers"))
        if self.cfg.watch_ci and "ci" not in self.disabled:
            on.append(t("s_ci"))
        if self.cfg.watch_alerts and self.cfg.github_token and not {"dependabot", "secrets"} <= set(self.disabled):
            on.append(t("s_alerts"))
        if self.cfg.watch_notifications != "off" and self.cfg.github_token and "notifications" not in self.disabled:
            on.append(t("s_notifications"))
        # EN: "auto" without a classic token is normal, nobody needs to read about it
        # RU: "auto" без классического токена - это нормально, читать об этом никому не нужно
        bad = [k for k in self.disabled if k != "notifications" or self.cfg.watch_notifications == "on"]
        return on, bad

    def run(self) -> None:
        c = self.cfg
        log.info("github-notify %s started: user %s, every %s s, GitHub token: %s, own activity: %s, "
                 "ignored: %s, CI %s, alerts %s, followers %s",
                 __version__, c.github_user, c.poll_interval, "yes" if c.github_token else "NO (60 requests an hour)",
                 c.own_activity, ", ".join(c.ignore_actors) or "nobody", "on" if c.watch_ci else "off",
                 "on" if c.watch_alerts else "off", "on" if c.watch_followers else "off")
        first_pass = True
        while not self.stop.is_set():
            wait = self.cfg.poll_interval
            try:
                self.pass_once()
                self.recovered("pass", "the loop")
                if first_pass and c.startup_message and not self.stop.is_set():
                    on, bad = self.sources()
                    self.emit(render.startup(c.github_user, len(self.repos), on, bad, self.alert_count))
                    self.flush()
                first_pass = False
            except RateLimited as e:
                wait = max(30, min(e.reset - time.time() + 5, 3600))
                self.last_error = str(e)
                self.warn_once("ratelimit", f"{e}; waiting {wait:.0f} s")
            except Exception as e:           # the loop must not die · цикл не должен упасть
                self.counters["pass_errors"] += 1
                self.last_error = f"{type(e).__name__}: {e}"
                if self._warned.get("pass", 0) == 0:
                    log.exception("the pass failed (repeats are only in DEBUG)")
                else:
                    log.debug("the pass failed: %s", self.last_error)
                self._warned["pass"] = self._warned.get("pass", 0) + 1
            if self.gh.poll_interval:
                wait = max(wait, self.gh.poll_interval)
            self.stop.wait(wait)
        log.info("stopped")

    def health(self) -> tuple[bool, dict]:
        age = time.time() - (self.last_ok or self.started)
        # EN: before the first good pass we count from the start
        # RU: до первого удачного прохода считаем от запуска
        ok = age <= self.cfg.health_max_age
        info = {"ok": ok, "uptime_s": int(time.time() - self.started), "last_ok_age_s": int(age) if self.last_ok else None,
                "last_error": self.last_error, "repos": len(self.repos), "outbox": self.st.outbox_size() if not self.dry else 0,
                "disabled_sources": self.disabled, "github_rate_remaining": self.gh.remaining,
                "sent": dict(self.sent_by_kind)}
        return ok, info
