"""EN: A GitHub event -> a Telegram card (HTML). Only the look, no network.
RU: Событие GitHub -> карточка Telegram (HTML). Только вид, без сети.
"""
from __future__ import annotations

import html
import re
import time
from dataclasses import dataclass

from .stats import tier
from .texts import TEXTS, day, plural, t

GH = "https://github.com"
SEVERITY = {"critical": "🔴", "high": "🟠", "medium": "🟡", "moderate": "🟡", "low": "🔵"}
REVIEW = {"approved": "✅", "changes_requested": "🔧", "commented": "💬", "dismissed": "🚫"}
ISSUE = {"opened": "🐞", "closed": "✅", "reopened": "🔁"}
PR = {"opened": "🔀", "closed": "🚫", "merged": "🟣", "reopened": "🔁", "ready_for_review": "👀"}


@dataclass
class Msg:
    text: str
    url: str | None = None
    label: str = ""
    silent: bool = False
    kind: str = "event"

    def __post_init__(self):
        self.label = self.label or t("open")


# EN: Control characters (except \t and \n) and changes of the direction of text, removed with str.translate:
#   a table of code points instead of a regex with character ranges (CodeQL py/overly-large-range).
# RU: Управляющие символы (кроме \t и \n) и смена направления текста, удаляются через str.translate:
#   таблица кодов символов вместо регулярного выражения с диапазонами (CodeQL py/overly-large-range).
INVISIBLE = dict.fromkeys([*range(0x00, 0x09), *range(0x0b, 0x20), *range(0x7f, 0xa0),
                           *range(0x202a, 0x202f), *range(0x2066, 0x206a)])


def plain(s) -> str:
    return html.escape(str(s if s is not None else "").translate(INVISIBLE), quote=False)


def esc(s) -> str:
    """EN: @name on GitHub is another person in Telegram: an invisible character after @ keeps them out of it.
    RU: @name на GitHub в Telegram - другой человек: невидимый символ после @ не даёт его упомянуть.
    """
    return re.sub(r"@(?=\w)", "@\u2060", plain(s))


def link(url: str, label: str) -> str:
    return f'<a href="{html.escape(url, quote=True)}">{esc(label)}</a>'


def code(s) -> str:
    return f"<code>{plain(s)}</code>"


def quote(text: str | None, n: int = 500) -> str:
    """EN: A quote from a comment or a description: no markdown, cut, in a blockquote.
    RU: Цитата из комментария или описания: без markdown, обрезана, в blockquote.
    """
    # EN: other people write this text: the work for the regexes has a limit
    # RU: этот текст пишут чужие люди: работа для регулярных выражений ограничена
    s = (text or "")[:20000].replace("\r", "")
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", s)           # [text](link) -> text · [текст](ссылка) -> текст
    s = re.sub(r"^#{1,6}\s*", "", s, flags=re.M)
    s = re.sub(r"(\*\*|__|`)", "", s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    if not s:
        return ""
    return f"<blockquote>{esc(s[:n].rstrip() + ('…' if len(s) > n else ''))}</blockquote>"


def who(login: str | None) -> str:
    return link(f"{GH}/{login}", login) if login else t("somebody")


def card(icon: str, title: str, repo: str, extra: str = "", *lines: str) -> str:
    """EN: Icon and title, the repository, an empty line, then the lines that are not empty.
    RU: Значок и заголовок, репозиторий, пустая строка, затем непустые строки.
    """
    body = "\n".join(x for x in lines if x)
    return f"{icon} <b>{esc(title)}</b>\n{link(f'{GH}/{repo}', repo)}{extra}" + (f"\n\n{body}" if body else "")


def first_line(s: str | None, n: int = 90) -> str:
    s = (s or "").strip()
    s = s.splitlines()[0] if s else ""
    return s if len(s) <= n else s[: n - 1] + "…"


def branch(ref: str | None) -> str:
    return re.sub(r"^refs/(heads|tags)/", "", ref or "")


def bold(title) -> str:
    return f"<b>{esc(title or t('no_title'))}</b>"


def render_event(ev: dict) -> Msg | None:
    """EN: None = nobody wants to read about it (labels, assignments, deleted comments).
    RU: None = об этом никто не хочет читать (метки, назначения, удалённые комментарии).
    """
    kind = ev.get("type", "")
    p = ev.get("payload") or {}
    repo = (ev.get("repo") or {}).get("name", "?")
    home = f"{GH}/{repo}"
    author = "👤 " + who((ev.get("actor") or {}).get("login", ""))
    act = p.get("action", "")

    def msg(text: str, url: str | None = None, label: str = "") -> Msg:
        return Msg(text, url, label and t(label), kind=kind)

    if kind == "WatchEvent":
        return msg(card("⭐", t("star"), repo, "", f"{author} {t('star_text')}"), f"{home}/stargazers", "b_stars")

    if kind == "ForkEvent":
        fork = (p.get("forkee") or {}).get("full_name", "")
        if not fork:
            return msg(card("🍴", t("fork"), repo, "", author), home, "b_repo")
        return msg(card("🍴", t("fork"), repo, "", f"{author} {t('fork_text')}", f"➜ {link(f'{GH}/{fork}', fork)}"), f"{GH}/{fork}", "b_fork")

    if kind == "IssuesEvent":
        if act not in ISSUE:
            return None
        i = p.get("issue") or {}
        return msg(card(ISSUE[act], t(f"issue_{act}"), repo, f" · #{i.get('number')}", bold(i.get("title")), author,
                        quote(i.get("body")) if act == "opened" else ""), i.get("html_url") or f"{home}/issues/{i.get('number')}")

    if kind == "IssueCommentEvent":
        if act != "created":
            return None
        i, c = p.get("issue") or {}, p.get("comment") or {}
        return msg(card("💬", t("comment_pr" if "pull_request" in i else "comment_issue"), repo, f" · #{i.get('number')}",
                        bold(i.get("title")), author, quote(c.get("body"))), c.get("html_url") or i.get("html_url"), "b_reply")

    if kind == "PullRequestEvent":
        pr = p.get("pull_request") or {}
        if act == "closed" and pr.get("merged"):
            act = "merged"
        if act not in PR:
            return None
        size = f"📊 +{pr.get('additions', 0)} −{pr.get('deletions', 0)} · {t('files')}: {pr.get('changed_files', 0)}" if "additions" in pr else ""
        return msg(card(PR[act], t(f"pr_{act}"), repo, f" · #{pr.get('number')}", bold(pr.get("title")), author, size,
                        quote(pr.get("body")) if act == "opened" else ""), pr.get("html_url") or f"{home}/pull/{pr.get('number')}")

    if kind == "PullRequestReviewEvent":
        r, pr = p.get("review") or {}, p.get("pull_request") or {}
        st = (r.get("state") or "").lower()
        # EN: GitHub calls the action "created" in events and "submitted" in webhooks
        # RU: GitHub называет это действие "created" в событиях и "submitted" в webhook
        if act not in ("created", "submitted", "dismissed", "") or st not in REVIEW:
            return None
        return msg(card(REVIEW[st], t("review"), repo, f" · #{pr.get('number')}", bold(pr.get("title")), f"{author} {t(f'review_{st}')}",
                        quote(r.get("body"), 400)), r.get("html_url") or pr.get("html_url") or f"{home}/pull/{pr.get('number')}")

    if kind == "PullRequestReviewCommentEvent":
        if act != "created":
            return None
        c, pr = p.get("comment") or {}, p.get("pull_request") or {}
        return msg(card("💬", t("comment_code"), repo, f" · #{pr.get('number')}", bold(pr.get("title")), f"{author} · {code(c.get('path'))}",
                        quote(c.get("body"))), c.get("html_url") or f"{home}/pull/{pr.get('number')}", "b_reply")

    if kind == "CommitCommentEvent":
        c = p.get("comment") or {}
        return msg(card("💬", t("comment_commit"), repo, "", author, quote(c.get("body"))), c.get("html_url"))

    if kind == "PushEvent":
        return push(p, repo, author)

    if kind == "CreateEvent":
        ref = p.get("ref")
        if p.get("ref_type") == "repository":
            return msg(card("🆕", t("repo_created"), repo, "", author, esc(p.get("description"))), home, "b_repo")
        if p.get("ref_type") == "tag":
            return msg(card("🏷", t("tag_new"), repo, f" · {code(ref)}", author), f"{home}/releases/tag/{ref}", "b_tag")
        return msg(card("🌱", t("branch_new"), repo, f" · {code(ref)}", author), f"{home}/tree/{ref}", "b_branch")

    if kind == "DeleteEvent":
        what = "branch_deleted" if p.get("ref_type") == "branch" else "tag_deleted"
        return msg(card("🗑", t(what), repo, f" · {code(p.get('ref'))}", author), home, "b_repo")

    if kind == "ReleaseEvent":
        if act != "published":
            return None
        r = p.get("release") or {}
        return msg(card("🚀", t("prerelease" if r.get("prerelease") else "release"), repo, f" · {esc(r.get('tag_name'))}",
                        bold(r.get("name") or r.get("tag_name")), author, quote(r.get("body"), 400)), r.get("html_url"), "b_release")

    if kind == "PublicEvent":
        return msg(card("🌍", t("public"), repo, "", author), home, "b_repo")

    if kind == "MemberEvent":
        member = (p.get("member") or {}).get("login", "")
        return msg(card("👥", t("member"), repo, "", f"{author} → {who(member)} ({esc(act)})"), f"{home}/settings/access", "b_access")

    if kind in ("DiscussionEvent", "DiscussionCommentEvent"):
        d, c = p.get("discussion") or {}, p.get("comment") or {}
        return msg(card("🗣", t("discussion"), repo, "", bold(d.get("title")), author, quote(c.get("body") or d.get("body"))),
                   c.get("html_url") or d.get("html_url"))

    if kind == "GollumEvent":
        return msg(card("📚", t("wiki"), repo, "", author), f"{home}/wiki", "b_wiki")

    return msg(card("ℹ️", t("event", name=kind), repo, "", author), home)


def ago(sec: float) -> str:
    """EN: How long ago, for people: 40 minutes, 25 hours, 3 days.
    RU: Как давно, для людей: 40 минут, 25 часов, 3 дня.
    """
    m = max(0, int(sec // 60))
    if m < 90:
        return plural(m, "minute")
    return plural(m // 60, "hour") if m < 48 * 60 else plural(m // 1440, "day")


def mark_late(msg: Msg, age: float) -> Msg:
    """EN: GitHub sometimes puts an event into the API hours late (once a whole day). Without a mark such a message
       looks like news. The line goes right under the title and the repository.
    RU: GitHub иногда отдаёт событие в API на часы позже (однажды на целые сутки). Без пометки такое сообщение
       выглядит как новость. Строка идёт сразу под заголовком и репозиторием.
    """
    top, sep, rest = msg.text.partition("\n\n")
    msg.text = f"{top}\n🕓 <i>{esc(t('late', ago=ago(age)))}</i>{sep}{rest}"
    return msg


def push(p: dict, repo: str, author: str) -> Msg | None:
    """EN: GitHub sends only the two ends of a push. The service asks for the commits; without them the card is shorter.
    RU: GitHub присылает только два конца push. Коммиты запрашивает служба; без них карточка короче.
    """
    home, head, before, name = f"{GH}/{repo}", p.get("head") or "", p.get("before") or "", branch(p.get("ref"))
    title, lines, url = t("push_forced" if p.get("forced") else "push"), [], f"{home}/commits/{name}"
    if "commits" in p:
        commits = p["commits"] or []
        n = p.get("distinct_size", p.get("size", len(commits)))
        if not n and not p.get("forced"):
            return None
        title += f" · {plural(n, 'commit')}" if n else ""
        lines = [f"• {code((c.get('sha') or '')[:7])} {esc(first_line(c.get('message')))}" for c in commits[-5:]]
        if n > len(lines):
            lines.append(t("more", n=n - len(lines)))
        if n == 1 and head:
            url = f"{home}/commit/{head}"
    elif head and before.strip("0"):
        url = f"{home}/compare/{before}...{head}"
    return Msg(card("📦", title, repo, f" · {code(name)}", author, *lines), url, t("b_commits"), kind="PushEvent")


def new_repo(r: dict) -> Msg:
    name = r.get("full_name", "?")
    return Msg(card("🆕", t("repo_new"), name, "", t("private" if r.get("private") else "is_public"), esc(r.get("description"))),
               r.get("html_url") or f"{GH}/{name}", t("b_repo"), kind="repo")


def repo_gone(name: str) -> Msg:
    return Msg(card("🗑", t("repo_gone"), name, "", t("repo_gone_text")), None, kind="repo")


def stars_dropped(name: str, old: int, new: int) -> Msg:
    return Msg(card("💔", t("star_removed"), name, "", f"⭐ {old} → {new}"), f"{GH}/{name}/stargazers", t("b_stars"), kind="stars")


def followers(new: list[str], gone: list[str]) -> list[Msg]:
    return [Msg(f"{icon} <b>{t(key)}</b>\n\n{who(x)}", f"{GH}/{x}", t("b_profile"), kind="follower")
            for icon, key, logins in (("👤", "follower_new", new), ("👋", "follower_gone", gone)) for x in logins]


def ci_run(repo: str, run: dict, outcome: str) -> Msg:
    icon = {"action_required": "⏳", "success": "🟢"}.get(outcome, "❌")
    login = (run.get("actor") or {}).get("login") or (run.get("triggering_actor") or {}).get("login") or ""
    return Msg(card(icon, t(f"ci_{outcome}"), repo, f" · {esc(first_line(run.get('name'), 60) or 'workflow')}",
                    f"🌿 {code(run.get('head_branch'))} · {esc(run.get('event'))}", "👤 " + who(login),
                    esc(first_line((run.get("head_commit") or {}).get("message"))), t("ci_approve_text") if outcome == "action_required" else ""),
               run.get("html_url"), t("b_run"), silent=outcome == "success", kind="ci")


def dependabot(repo: str, al: dict) -> Msg:
    adv, pkg = al.get("security_advisory") or {}, (al.get("dependency") or {}).get("package") or {}
    sev = (adv.get("severity") or (al.get("security_vulnerability") or {}).get("severity") or "").lower()
    return Msg(card(SEVERITY.get(sev, "🛡"), t("dependabot"), repo, f" · {esc(sev or '?')}", f"📦 {code(pkg.get('name'))} ({esc(pkg.get('ecosystem'))})",
                    esc(first_line(adv.get("summary"), 160)), esc(adv.get("cve_id") or adv.get("ghsa_id"))), al.get("html_url"), t("b_alert"), kind="alert")


def secret_alert(repo: str, al: dict) -> Msg:
    """EN: Only the type of the secret. The value is in the API answer too, it must never get into a message.
    RU: Только тип секрета. Само значение тоже есть в ответе API, оно никогда не должно попасть в сообщение.
    """
    return Msg(card("🔑", t("secret"), repo, "", bold(al.get("secret_type_display_name") or al.get("secret_type")), t("secret_text")),
               al.get("html_url"), t("b_alert"), kind="alert")


def notification(n: dict) -> Msg:
    subj, repo = n.get("subject") or {}, (n.get("repository") or {}).get("full_name", "")
    reason = n.get("reason") or ""
    url = (subj.get("url") or "").replace("api.github.com/repos", "github.com").replace("/pulls/", "/pull/")
    return Msg(card("🔔", t("notification"), repo, "", bold(subj.get("title")),
                    f"{esc(subj.get('type'))} · {t('r_' + reason) if 'r_' + reason in TEXTS else esc(reason)}"), url or None, kind="notification")


def startup(user: str, repos: int, sources: list[str], degraded: list[str], open_alerts: int | None) -> Msg:
    lines = [f"🟢 <b>{t('started')}</b>\n", t("watching", user=link(f"{GH}/{user}", user), n=repos), t("sources") + esc(", ".join(sources))]
    if degraded:
        lines.append("⚠️ " + t("degraded") + esc(", ".join(degraded)))
    if open_alerts:
        lines.append("🛡 " + t("open_alerts", n=open_alerts))
    return Msg("\n".join(lines), None, silent=True, kind="startup")


def test_message() -> Msg:
    return Msg(f"🟢 <b>{t('test')}</b>\n\n{t('test_text')}", None, silent=True, kind="test")


def footer(host: str) -> str:
    return f"\n\n<i>{f'🖥 {esc(host)} · ' if host else ''}github-notify</i>"


def digest(n: int, by_kind: dict[str, int]) -> Msg:
    parts = " · ".join(f"{k} {v}" for k, v in sorted(by_kind.items(), key=lambda x: -x[1]))
    return Msg(f"📚 <b>{t('digest', events=plural(n, 'event'))}</b>\n\n{t('digest_text')}\n{esc(parts)}", None, silent=True, kind="digest")


def _sign(n: int) -> str:
    return f"+{n}" if n > 0 else str(n)


def weekly(user: str, d: dict, tz: int) -> Msg:
    """EN: A short summary of the week. Only lines about what GitHub told us: a part that did not answer has no line, not a zero.
    RU: Короткая сводка за неделю. Строки только о том, что сообщил GitHub: если раздел не ответил, строки нет, а не ноль.
    """
    date = lambda x: day(time.gmtime(x + tz))
    prev, now = d.get("prev") or {}, d.get("now") or {}

    def delta(k):
        return now[k] - prev[k] if isinstance(prev.get(k), int) and isinstance(now.get(k), int) else None

    L = [f"📊 <b>{t('w_title')}</b> · {date(d['since'])}–{date(d['until'])}", ""]
    if "merged" in d:
        L.append("🟣 " + t("w_merged", n=d["merged"]) + (t("w_opened", n=d["opened"]) if "opened" in d else ""))
    if d.get("prs_others"):
        L.append("📥 " + t("w_prs_others", n=d["prs_others"]))
    if d.get("issues_opened") or d.get("issues_closed"):
        L.append("🐞 " + t("w_issues", opened=d.get("issues_opened", 0), closed=d.get("issues_closed", 0)))
    st = delta("stars")
    st = d.get("stars_events") if st is None else st
    fk = delta("forks")
    fk = d.get("forks_events") if fk is None else fk
    fl = delta("followers")
    social = [f"{icon} {t(key, n=_sign(n))}" for icon, key, n in (("⭐", "w_stars", st), ("🍴", "w_forks", fk), ("👥", "w_followers", fl)) if n is not None]
    if social:
        L.append(" · ".join(social))
    if "comments_others" in d:
        L.append("💬 " + t("w_comments", n=d["comments_own"] + d["comments_others"])
                 + (t("w_comments_others", n=d["comments_others"]) if d["comments_others"] else "")
                 + (t("w_reviews", n=d["reviews"]) if d.get("reviews") else ""))
        L.append("⬆️ " + t("w_pushes", n=d["pushes"]) + (t("w_releases", n=d["releases"]) if d.get("releases") else ""))
    if "ci_failed" in d:
        L.append("❌ " + t("w_ci_failed", n=d["ci_failed"]) if d["ci_failed"] else "✅ " + t("w_ci_ok"))
    if "contrib" in d:
        c = d["contrib"]
        L.append("🟩 " + t("w_contrib", total=c["total"], commits=c["commits"], prs=c["pull_requests"], issues=c["issues"], reviews=c["reviews"]))
    if d.get("top"):
        L.append("🔥 " + t("w_top") + ", ".join(f"{esc(n)} ({k})" for n, k in d["top"]))
    if len(L) == 2:
        L.append(t("w_quiet"))
    merged = d.get("merged_total", now.get("merged"))
    total = [x for x in ("🟣 " + t("w_merged_total", n=merged) if isinstance(merged, int) else "",
                         f"⭐ {now['stars']}" if isinstance(now.get("stars"), int) else "",
                         f"👥 {now['followers']}" if isinstance(now.get("followers"), int) else "",
                         "🟩 " + t("w_contrib_year", n=d["contrib_year"]) if isinstance(d.get("contrib_year"), int) else "") if x]
    if total:
        L += ["", f"<b>{t('w_total')}</b> " + " · ".join(total)]
    if isinstance(merged, int):
        got, goal = tier(merged)
        if goal:
            L.append("🦈 " + t("w_shark", tier=f" x{got + 1}" if got else "", n=merged, goal=goal, left=goal - merged))
    return Msg("\n".join(L), f"{GH}/{user}", t("b_profile_gh"), False, "weekly")
