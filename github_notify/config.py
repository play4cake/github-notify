"""EN: Settings from environment variables. Secrets come only from here, there are none in the code.
RU: Настройки из переменных окружения. Секреты берутся только отсюда, в коде их нет.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from .texts import LANGS

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _weekly(v: str | None) -> tuple[int, int, int] | None:
    """EN: WEEKLY_AT "sun 12:00" -> (day of the week 0..6, hour, minute); off or empty -> None.
    RU: WEEKLY_AT "sun 12:00" -> (день недели 0..6, час, минута); off или пусто -> None.
    """
    v = (v or "").strip().lower()
    if v in ("", "off", "0", "no"):
        return None
    m = re.fullmatch(r"(mon|tue|wed|thu|fri|sat|sun)\s+(\d{1,2}):(\d{2})", v)
    if not m or int(m.group(2)) > 23 or int(m.group(3)) > 59:
        raise SystemExit(f"WEEKLY_AT: \"sun 12:00\" or off is needed, not {v!r}")
    return DAYS.index(m.group(1)), int(m.group(2)), int(m.group(3))


def _offset(v: str | None) -> int:
    """EN: WEEKLY_TZ "+02:00" -> the offset in seconds. An offset and not a zone name: it needs no time zone files.
    RU: WEEKLY_TZ "+02:00" -> сдвиг в секундах. Сдвиг, а не имя пояса: ему не нужны файлы часовых поясов.
    """
    m = re.fullmatch(r"([+-])(\d{1,2}):?(\d{2})?", (v or "+00:00").strip())
    if not m or int(m.group(2)) > 14 or int(m.group(3) or 0) > 59:
        raise SystemExit(f"WEEKLY_TZ: an offset like +02:00 is needed, not {v!r}")
    return (1 if m.group(1) == "+" else -1) * (int(m.group(2)) * 3600 + int(m.group(3) or 0) * 60)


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
    # EN: empty = all repositories of the user
    # RU: пусто = все репозитории пользователя
    repos: list[str] = field(default_factory=list)
    exclude_repos: list[str] = field(default_factory=list)

    tg_token: str = field(default="", repr=False)
    tg_chat: str = field(default="", repr=False)
    tg_thread: str = ""
    tg_api: str = "https://api.telegram.org"
    host_label: str = ""
    ui_lang: str = "en"
    # EN: optional alert gateway: POST {TV_URL}/v1/send with the key TV_TOKEN; without them the bot above is used
    # RU: необязательный шлюз алертов: POST {TV_URL}/v1/send с ключом TV_TOKEN; без них работает бот выше
    tv_url: str = ""
    tv_token: str = field(default="", repr=False)
    # EN: the gateway is down longer (s) -> the message goes to the bot directly
    # RU: шлюз недоступен дольше (с) -> сообщение идёт напрямую через бота
    tv_fallback: int = 600

    poll_interval: int = 60
    repos_every: int = 600
    followers_every: int = 600
    alerts_every: int = 1800
    # EN: quiet = no sound | all = like the others | off = no messages
    # RU: quiet = без звука | all = как остальные | off = без сообщений
    own_activity: str = "quiet"
    ignore_actors: list[str] = field(default_factory=lambda: ["github-actions[bot]"])
    watch_ci: bool = True
    watch_alerts: bool = True
    watch_followers: bool = True
    watch_notifications: str = "auto"    # one of: auto | on | off · одно из: auto | on | off
    notify_ci_success: bool = False
    max_per_pass: int = 15
    # EN: older event (s) -> "late" line in the message; 0 = off
    # RU: событие старше (с) -> строка «с опозданием» в сообщении; 0 = выключено
    late_after: int = 1800
    # EN: weekly summary: (day 0=Monday..6=Sunday, hour, minute) or None
    # RU: сводка за неделю: (день 0=понедельник..6=воскресенье, час, минута) или None
    weekly_at: tuple | None = (6, 12, 0)
    # EN: offset from UTC for WEEKLY_AT and the dates in the summary, seconds
    # RU: сдвиг от UTC для WEEKLY_AT и дат в сводке, секунды
    weekly_tz: int = 0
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
        """EN: Is the repository allowed by GITHUB_REPOS and EXCLUDE_REPOS. Both take "name" and "owner/name", in any case.
        RU: Разрешён ли репозиторий в GITHUB_REPOS и EXCLUDE_REPOS. Обе принимают "name" и "owner/name", в любом регистре.
        """
        names = {full_name.lower(), full_name.lower().rpartition("/")[2]}
        return not names & set(self.exclude_repos) and (not self.repos or bool(names & set(self.repos)))

    def mine(self, items: list[dict]) -> list[dict]:
        return [r for r in items if (r.get("owner") or {}).get("login", "").lower() == self.github_user.lower()]

    def unknown(self, items: list[dict]) -> list[str]:
        """EN: Names from the settings that match no repository: a mistake there would be silent, and the repository not excluded.
        RU: Имена из настроек, которым не соответствует ни один репозиторий: иначе ошибка осталась бы незаметной, а репозиторий не исключённым.
        """
        have = {x for r in items for x in (r["full_name"].lower(), r["name"].lower())}
        return [x for x in self.repos + self.exclude_repos if x not in have]

    @classmethod
    def from_env(cls, env=None) -> "Config":
        e = os.environ if env is None else env

        def g(name: str, default: str = "") -> str:
            # EN: an empty value in the file = the default
            # RU: пустое значение в файле = по умолчанию
            return (e.get(name) or "").strip() or default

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
            tv_url=g("TV_URL").rstrip("/"),
            tv_token=g("TV_TOKEN"),
            tv_fallback=num("TV_FALLBACK_AFTER", 600, 0),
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
            weekly_at=_weekly(g("WEEKLY_AT", "sun 12:00")),
            weekly_tz=_offset(g("WEEKLY_TZ", "+00:00")),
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

    @property
    def gateway_on(self) -> bool:
        return bool(self.tv_url and self.tv_token)

    def problems(self, need_telegram: bool = True) -> list[str]:
        out = []
        if not self.github_user:
            out.append("GITHUB_USER is not set")
        if need_telegram and bool(self.tv_url) != bool(self.tv_token):
            out.append("the gateway needs both TV_URL and TV_TOKEN")
        if need_telegram and not self.gateway_on:
            if not self.tg_token:
                out.append("TG_BOT_TOKEN is not set")
            if not self.tg_chat:
                out.append("TG_CHAT_ID is not set")
        elif need_telegram and bool(self.tg_token) != bool(self.tg_chat):
            # EN: with the gateway the bot is optional (then messages wait for the gateway), but half a bot is a mistake
            # RU: со шлюзом бот необязателен (тогда сообщения ждут шлюз), но половина настроек бота - это ошибка
            out.append("the bot needs both TG_BOT_TOKEN and TG_CHAT_ID")
        if self.tg_thread and not self.tg_thread.isdigit():
            out.append("TG_THREAD_ID must be a number")
        return out
