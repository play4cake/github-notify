"""Settings from environment variables. Secrets come only from here, there are none in the code."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from .texts import LANGS


def _bool(v: str | None, default: bool) -> bool:
    if v is None or v.strip() == "":
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


def _int(name: str, v: str | None, default: int, lo: int = 0) -> int:
    try:
        return max(lo, int(v)) if v not in (None, "") else default
    except ValueError:
        raise SystemExit(f"{name}: a whole number is needed") from None


def _list(v: str | None) -> list[str]:
    return [x.strip() for x in (v or "").replace("\n", ",").split(",") if x.strip()]


@dataclass
class Config:
    github_token: str = field(default="", repr=False)
    github_user: str = ""
    github_api: str = "https://api.github.com"
    repos: list[str] = field(default_factory=list)          # empty = all repositories of the user
    exclude_repos: list[str] = field(default_factory=list)

    tg_token: str = field(default="", repr=False)
    tg_chat: str = field(default="", repr=False)
    tg_thread: str = ""
    tg_api: str = "https://api.telegram.org"
    host_label: str = ""
    ui_lang: str = "en"

    poll_interval: int = 60
    repos_every: int = 600
    followers_every: int = 600
    alerts_every: int = 1800
    own_activity: str = "quiet"          # quiet = no sound | all = like the others | off = no messages
    ignore_actors: list[str] = field(default_factory=lambda: ["github-actions[bot]"])
    watch_ci: bool = True
    watch_alerts: bool = True
    watch_followers: bool = True
    watch_notifications: str = "auto"    # auto | on | off
    notify_ci_success: bool = False
    max_per_pass: int = 15
    late_after: int = 1800               # older event (s) -> "late" line in the message; 0 = off
    startup_message: bool = True

    data_dir: str = "/data"
    log_max_mb: int = 5
    log_backups: int = 5
    journal_max_mb: int = 10
    journal_backups: int = 10
    keep_days: int = 90
    status_port: int = 8080
    status_bind: str = "0.0.0.0"
    health_max_age: int = 600
    log_level: str = "INFO"
    heartbeat_every: int = 3600

    def __post_init__(self):
        self.repos = [x.lower() for x in self.repos]
        self.exclude_repos = [x.lower() for x in self.exclude_repos]

    def wanted(self, full_name: str) -> bool:
        """Is the repository allowed by GITHUB_REPOS and EXCLUDE_REPOS. Both take "name" and "owner/name", in any case."""
        names = {full_name.lower(), full_name.lower().rpartition("/")[2]}
        return not names & set(self.exclude_repos) and (not self.repos or bool(names & set(self.repos)))

    def mine(self, items: list[dict]) -> list[dict]:
        return [r for r in items if (r.get("owner") or {}).get("login", "").lower() == self.github_user.lower()]

    def unknown(self, items: list[dict]) -> list[str]:
        """Names from the settings that match no repository: a mistake there would be silent, and the repository not excluded."""
        have = {x for r in items for x in (r["full_name"].lower(), r["name"].lower())}
        return [x for x in self.repos + self.exclude_repos if x not in have]

    @classmethod
    def from_env(cls, env=None) -> "Config":
        e = os.environ if env is None else env

        def g(name: str, default: str = "") -> str:
            return (e.get(name) or "").strip() or default      # an empty value in the file = the default

        def num(name: str, default: int, lo: int = 0) -> int:
            return _int(name, g(name), default, lo)

        c = cls(
            github_token=g("GITHUB_TOKEN"),
            github_user=g("GITHUB_USER"),
            github_api=g("GITHUB_API_URL", cls.github_api).rstrip("/"),
            repos=_list(g("GITHUB_REPOS")),
            exclude_repos=_list(g("EXCLUDE_REPOS")),
            tg_token=g("TG_BOT_TOKEN"),
            tg_chat=g("TG_CHAT_ID"),
            tg_thread=g("TG_THREAD_ID"),
            tg_api=g("TG_API_URL", cls.tg_api).rstrip("/"),
            host_label=g("HOST_LABEL"),
            ui_lang=g("UI_LANG", "en").lower(),
            poll_interval=num("POLL_INTERVAL", 60, 10),
            repos_every=num("REPOS_EVERY", 600, 30),
            followers_every=num("FOLLOWERS_EVERY", 600, 30),
            alerts_every=num("ALERTS_EVERY", 1800, 60),
            own_activity=g("OWN_ACTIVITY", "quiet").lower(),
            watch_ci=_bool(g("WATCH_CI"), True),
            watch_alerts=_bool(g("WATCH_ALERTS"), True),
            watch_followers=_bool(g("WATCH_FOLLOWERS"), True),
            watch_notifications=g("WATCH_NOTIFICATIONS", "auto").lower(),
            notify_ci_success=_bool(g("NOTIFY_CI_SUCCESS"), False),
            max_per_pass=num("MAX_PER_PASS", 15, 2),
            late_after=num("LATE_AFTER", 1800, 0),
            startup_message=_bool(g("STARTUP_MESSAGE"), True),
            data_dir=g("DATA_DIR", "/data"),
            log_max_mb=num("LOG_MAX_MB", 5, 1),
            log_backups=num("LOG_BACKUPS", 5, 1),
            journal_max_mb=num("JOURNAL_MAX_MB", 10, 1),
            journal_backups=num("JOURNAL_BACKUPS", 10, 1),
            keep_days=num("KEEP_DAYS", 90, 31),
            status_port=num("STATUS_PORT", 8080, 1),
            status_bind=g("STATUS_BIND", "0.0.0.0"),
            health_max_age=num("HEALTH_MAX_AGE", 600, 60),
            log_level=g("LOG_LEVEL", "INFO").upper(),
            heartbeat_every=num("HEARTBEAT_EVERY", 3600, 60),
        )
        if e.get("IGNORE_ACTORS") is not None:
            c.ignore_actors = _list(e.get("IGNORE_ACTORS"))
        for name, value, allowed in (("OWN_ACTIVITY", c.own_activity, ("quiet", "all", "off")),
                                     ("LOG_LEVEL", c.log_level, ("DEBUG", "INFO", "WARNING", "ERROR")),
                                     ("WATCH_NOTIFICATIONS", c.watch_notifications, ("auto", "on", "off")),
                                     ("UI_LANG", c.ui_lang, LANGS)):
            if value not in allowed:
                raise SystemExit(f"{name}: one of {', '.join(allowed)}")
        return c

    def problems(self, need_telegram: bool = True) -> list[str]:
        out = []
        if not self.github_user:
            out.append("GITHUB_USER is not set")
        if need_telegram and not self.tg_token:
            out.append("TG_BOT_TOKEN is not set")
        if need_telegram and not self.tg_chat:
            out.append("TG_CHAT_ID is not set")
        if self.tg_thread and not self.tg_thread.isdigit():
            out.append("TG_THREAD_ID must be a number")
        return out
