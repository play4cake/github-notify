"""EN: Everything people read in Telegram, in English and Russian. Logs are always in English.
RU: Всё, что люди читают в Telegram, на английском и русском. Журналы всегда на английском.
"""
from __future__ import annotations

LANGS = ("en", "ru")

TEXTS = {
    # buttons · кнопки
    "open": ("Open on GitHub", "Открыть на GitHub"),
    "b_stars": ("Who starred", "Кто поставил"),
    "b_fork": ("Open the fork", "Открыть форк"),
    "b_reply": ("Reply", "Ответить"),
    "b_commits": ("Commits", "Коммиты"),
    "b_repo": ("Open the repo", "Открыть репо"),
    "b_tag": ("Tag", "Тег"),
    "b_branch": ("Branch", "Ветка"),
    "b_release": ("Release", "Релиз"),
    "b_access": ("Access", "Доступы"),
    "b_wiki": ("Wiki", "Вики"),
    "b_profile": ("Profile", "Профиль"),
    "b_run": ("Open the run", "Открыть запуск"),
    "b_alert": ("Open the alert", "Открыть алерт"),
    # titles · заголовки
    "star": ("New star", "Новая звезда"),
    "star_text": ("starred the repository", "отметил(а) репозиторий"),
    "fork": ("Fork", "Форк"),
    "fork_text": ("forked the repository", "сделал(а) форк"),
    "issue_opened": ("New issue", "Новый issue"),
    "issue_closed": ("Issue closed", "Issue закрыт"),
    "issue_reopened": ("Issue reopened", "Issue открыт снова"),
    "comment_issue": ("Comment on an issue", "Комментарий к issue"),
    "comment_pr": ("Comment on a PR", "Комментарий к PR"),
    "comment_code": ("Comment on the code of a PR", "Комментарий в коде PR"),
    "comment_commit": ("Comment on a commit", "Комментарий к коммиту"),
    "pr_opened": ("New pull request", "Новый pull request"),
    "pr_closed": ("PR closed without a merge", "PR закрыт без слияния"),
    "pr_merged": ("PR merged", "PR влит"),
    "pr_reopened": ("PR reopened", "PR открыт снова"),
    "pr_ready_for_review": ("PR is ready for review", "PR готов к ревью"),
    "files": ("files", "файлов"),
    "review": ("PR review", "Ревью PR"),
    "review_approved": ("approved", "одобрил(а)"),
    "review_changes_requested": ("asks for changes", "просит изменений"),
    "review_commented": ("left a review", "оставил(а) отзыв"),
    "review_dismissed": ("review dismissed", "отзыв отозван"),
    "push": ("Push", "Push"),
    "push_forced": ("Force push", "Force push"),
    "more": ("…and {n} more", "…и ещё {n}"),
    "repo_created": ("Repository created", "Создан репозиторий"),
    "tag_new": ("New tag", "Новый тег"),
    "tag_deleted": ("Tag deleted", "Удалён тег"),
    "branch_new": ("New branch", "Новая ветка"),
    "branch_deleted": ("Branch deleted", "Удалена ветка"),
    "release": ("New release", "Новый релиз"),
    "prerelease": ("New pre-release", "Новый пре-релиз"),
    "public": ("The repository is public now", "Репозиторий стал публичным"),
    "member": ("Access to the repository changed", "Изменён доступ к репозиторию"),
    "discussion": ("Discussion", "Обсуждение"),
    "wiki": ("Wiki edited", "Правка вики"),
    "event": ("Event {name}", "Событие {name}"),
    "no_title": ("no title", "без названия"),
    "somebody": ("somebody", "кто-то"),
    # list of repositories, followers · список репозиториев, подписчики
    "repo_new": ("New repository", "Новый репозиторий"),
    "private": ("🔒 private", "🔒 приватный"),
    "is_public": ("🌍 public", "🌍 публичный"),
    "repo_gone": ("The repository is not in the list any more", "Репозиторий пропал из списка"),
    "repo_gone_text": ("deleted, renamed, archived or the token can't see it", "удалён, переименован, в архиве или токен его не видит"),
    "star_removed": ("A star was removed", "Звезду убрали"),
    "follower_new": ("New follower", "Новый подписчик"),
    "follower_gone": ("Unfollowed you", "Отписался"),
    # CI and security · CI и безопасность
    "ci_failure": ("CI failed", "CI упал"),
    "ci_timed_out": ("CI timed out", "CI завис (таймаут)"),
    "ci_success": ("CI passed", "CI прошёл"),
    "ci_action_required": ("CI waits for your approval", "CI ждёт вашего подтверждения"),
    "ci_approve_text": ("A change from somebody else's fork: allow the run by hand.",
                        "Правка из чужого форка: запуск нужно разрешить вручную."),
    "dependabot": ("Dependabot: vulnerability", "Dependabot: уязвимость"),
    "secret": ("A secret in the repository", "Найден секрет в репозитории"),
    "secret_text": ("Replace the key now, then close the alert.", "Срочно перевыпустите ключ, затем закройте алерт."),
    # personal notifications · личные уведомления
    "notification": ("GitHub notification", "Уведомление GitHub"),
    "r_mention": ("you were mentioned", "вас упомянули"),
    "r_team_mention": ("your team was mentioned", "упомянули команду"),
    "r_review_requested": ("your review is requested", "просят ревью"),
    "r_assign": ("assigned to you", "вам назначили"),
    "r_author": ("news in your thread", "обновление вашего"),
    "r_comment": ("new comment", "новый комментарий"),
    "r_security_alert": ("security alert", "уведомление безопасности"),
    "r_ci_activity": ("CI", "CI"),
    "r_state_change": ("state changed", "смена статуса"),
    "r_subscribed": ("news", "обновление"),
    "r_manual": ("news", "обновление"),
    "r_invitation": ("invitation", "приглашение"),
    # service messages · служебные сообщения
    "started": ("github-notify started", "github-notify запущен"),
    "watching": ("Watching repositories of {user}: <b>{n}</b>", "Слежу за репозиториями {user}: <b>{n}</b>"),
    "sources": ("Sources: ", "Источники: "),
    "degraded": ("Not available: ", "Недоступно: "),
    "open_alerts": ("Open security alerts: {n}", "Открытых алертов безопасности: {n}"),
    "s_events": ("repository events", "события репозиториев"),
    "s_followers": ("followers", "подписчики"),
    "s_ci": ("CI", "CI"),
    "s_alerts": ("security alerts", "алерты безопасности"),
    "s_notifications": ("personal notifications", "личные уведомления"),
    "test": ("github-notify: test message", "github-notify: тестовое сообщение"),
    "test_text": ("The bot and the chat work.", "Бот и чат работают."),
    "digest": ("{events} more", "Ещё {events}"),
    "digest_text": ("One message and not a flood.", "Сжато в одно сообщение, чтобы не засыпать чат."),
    "late": ("Late: this happened {ago} ago, GitHub showed it only now",
             "Запоздало: событие было {ago} назад, GitHub показал его только сейчас"),
    # the optional alert gateway · необязательный шлюз алертов
    "bypassed": ("bypassed the gateway: it did not answer, the message waited {minutes}",
                 "мимо шлюза: шлюз не отвечал, сообщение ждало {minutes}"),
    "test_sent": ("sent to Telegram by the bot", "отправлено в Telegram ботом"),
    "test_sent_gateway": ("sent through the alert gateway", "отправлено через шлюз алертов"),
    "test_sent_fallback": ("sent by the bot: the gateway refused the key TV_TOKEN", "отправлено ботом: шлюз не принял ключ TV_TOKEN"),
    "test_not_sent": ("not sent: {error}", "не отправлено: {error}"),
    # the weekly summary · сводка за неделю
    "w_title": ("GitHub this week", "GitHub за неделю"),
    "w_merged": ("Your PRs merged: <b>{n}</b>", "Влито ваших PR: <b>{n}</b>"),
    "w_opened": (" · opened {n}", " · открыто {n}"),
    "w_prs_others": ("PRs from other people to your repositories: {n}", "PR от других в ваши репозитории: {n}"),
    "w_issues": ("Issues: opened {opened} · closed {closed}", "Issues: открыто {opened} · закрыто {closed}"),
    "w_stars": ("stars {n}", "звёзды {n}"),
    "w_forks": ("forks {n}", "форки {n}"),
    "w_followers": ("followers {n}", "подписчики {n}"),
    "w_comments": ("Comments: {n}", "Комментарии: {n}"),
    "w_comments_others": (" (from other people {n})", " (от других {n})"),
    "w_reviews": (" · 👀 reviews {n}", " · 👀 ревью {n}"),
    "w_pushes": ("Pushes: {n}", "Push: {n}"),
    "w_releases": (" · 🏷 releases {n}", " · 🏷 релизы {n}"),
    "w_ci_failed": ("Failed CI runs: {n}", "Упавших запусков CI: {n}"),
    "w_ci_ok": ("CI: no failures", "CI: без падений"),
    "w_contrib": ("Contributions this week: <b>{total}</b> (commits {commits} · PRs {prs} · issues {issues} · reviews {reviews})",
                  "Вклад за неделю: <b>{total}</b> (коммиты {commits} · PR {prs} · issues {issues} · ревью {reviews})"),
    "w_top": ("Most active: ", "Активнее всего: "),
    "w_quiet": ("A quiet week: no data.", "Тихая неделя: данных нет."),
    "w_total": ("Total:", "Всего:"),
    "w_merged_total": ("PRs merged {n}", "влито PR {n}"),
    "w_contrib_year": ("contributions in a year {n}", "вклад за год {n}"),
    "w_shark": ("Pull Shark{tier}: {n}/{goal}, {left} to go", "Pull Shark{tier}: {n}/{goal} - ещё {left}"),
    "b_profile_gh": ("Profile on GitHub", "Профиль на GitHub"),
}

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

PLURALS = {
    "commit": (("commit", "commits"), ("коммит", "коммита", "коммитов")),
    "event": (("event", "events"), ("событие", "события", "событий")),
    "minute": (("minute", "minutes"), ("минуту", "минуты", "минут")),
    "hour": (("hour", "hours"), ("час", "часа", "часов")),
    "day": (("day", "days"), ("день", "дня", "дней")),
}

_lang = 0


def set_lang(lang: str) -> None:
    global _lang
    _lang = LANGS.index(lang)


def t(key: str, **kw) -> str:
    s = TEXTS[key][_lang]
    return s.format(**kw) if kw else s


def plural(n: int, word: str) -> str:
    forms = PLURALS[word][_lang]
    if _lang == 0:
        return f"{n} {forms[0] if n == 1 else forms[1]}"
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} {forms[0]}"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return f"{n} {forms[1]}"
    return f"{n} {forms[2]}"


def day(tm) -> str:
    """EN: A short date from time.struct_time: "Dec 27" or "27.12".
    RU: Короткая дата из time.struct_time: "Dec 27" или "27.12".
    """
    return f"{MONTHS[tm.tm_mon - 1]} {tm.tm_mday}" if _lang == 0 else f"{tm.tm_mday:02}.{tm.tm_mon:02}"
