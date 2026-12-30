#!/usr/bin/env python3
"""EN: Builds dashboards/github-{en,ru}.json. Edit this file, not the JSON.

  python3 tools/make-dashboards.py           write the files
  python3 tools/make-dashboards.py --check   only compare, for CI
RU: Собирает dashboards/github-{en,ru}.json. Правьте этот файл, а не JSON.

  python3 tools/make-dashboards.py           записать файлы
  python3 tools/make-dashboards.py --check   только сравнить, для CI
"""
import itertools
import json
import pathlib
import sys

OUT = pathlib.Path(__file__).resolve().parent.parent / "dashboards"
DS = {"type": "prometheus", "uid": "${datasource}"}
GREEN, RED, ORANGE, BLUE, PURPLE, YELLOW, GREY, TEXT = "#56A64B", "#E02F44", "#FF9830", "#3274D9", "#A352CC", "#F2CC0C", "#8e8e8e", "text"
R = '{repo=~"$repo"}'
N, E = 'job="github-notify"', 'job="github-exporter"'
LAST = {"calcs": ["lastNotNull"], "fields": "", "values": False}


def steps(*pairs):
    """EN: steps(GREEN, (1, ORANGE)): green, orange from 1.
    RU: steps(GREEN, (1, ORANGE)): зелёный, с 1 оранжевый.
    """
    return [{"color": pairs[0], "value": None}] + [{"color": c, "value": v} for v, c in pairs[1:]]


def short(expr):
    """EN: Adds the label name: the repository without its owner, for a short legend.
    RU: Добавляет метку name: репозиторий без владельца, для короткой легенды.
    """
    return f'label_replace({expr}, "name", "$1", "repo", "[^/]+/(.*)")'


def by(labels, metric, where=R):
    """EN: Without "max by" the name of the metric stays in the row, and Grafana can't join the rows of two queries.
    RU: Без "max by" имя метрики остаётся в строке, и Grafana не может соединить строки двух запросов.
    """
    return f"max by ({labels}) ({metric}{where})"


def build(lang):
    ids = itertools.count(1)
    panels = []

    def t(en, ru):
        return ru if lang == "ru" else en

    def tgt(expr, legend="", ref="A", instant=False, fmt=None, interval=None):
        q = {"datasource": DS, "expr": expr, "legendFormat": legend, "refId": ref, "range": not instant, "instant": instant}
        if fmt:
            q["format"] = fmt
        if interval:
            q["interval"] = interval
        return q

    def panel(typ, title, targets, x, y, w, h, defaults, options, overrides=None, desc="", transformations=None):
        p = {"id": next(ids), "type": typ, "title": title, "description": desc, "datasource": DS,
             "gridPos": {"h": h, "w": w, "x": x, "y": y}, "targets": targets,
             "fieldConfig": {"defaults": defaults, "overrides": overrides or []}, "options": options}
        if transformations:
            p["transformations"] = transformations
        panels.append(p)

    def row(title, y):
        panels.append({"id": next(ids), "type": "row", "title": title, "collapsed": False, "panels": [], "gridPos": {"h": 1, "w": 24, "x": 0, "y": y}})

    def stat(title, expr, x, y, color=steps(BLUE), w=3, h=4, unit="none", legend="", background=False, mappings=None, decimals=0, desc="",
             no_value="—", area=False):
        d = {"unit": unit, "color": {"mode": "thresholds"}, "noValue": no_value, "decimals": decimals, "thresholds": {"mode": "absolute", "steps": color}}
        if mappings:
            d["mappings"] = mappings
        # the area under the number needs a range query · область под числом требует запроса range
        panel("stat", title, [tgt(expr, legend, instant=not area)], x, y, w, h, d,
              {"colorMode": "background" if background else "value", "graphMode": "area" if area else "none", "justifyMode": "center",
               "textMode": "name" if legend else "value", "wideLayout": True, "showPercentChange": False, "orientation": "auto", "reduceOptions": LAST}, desc=desc)

    def graph(title, targets, x, y, w, h, overrides=None, bars=False, stack=False, desc=""):
        panel("timeseries", title, targets, x, y, w, h,
              {"unit": "none", "decimals": 0, "color": {"mode": "palette-classic"},
               "custom": {"drawStyle": "bars" if bars else "line", "lineWidth": 1 if bars else 2, "fillOpacity": 80 if bars else 18,
                          "gradientMode": "none" if bars else "opacity", "showPoints": "never", "lineInterpolation": "linear" if bars else "smooth",
                          "spanNulls": True, "axisSoftMin": 0, "stacking": {"mode": "normal" if stack else "none", "group": "A"}, "barAlignment": 0}},
              {"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True, "calcs": []}, "tooltip": {"mode": "multi", "sort": "desc"}},
              overrides, desc)

    def bars(title, expr, x, y, w, h, color, desc=""):
        panel("bargauge", title, [tgt(expr, "{{repo}}", instant=True)], x, y, w, h,
              {"unit": "none", "min": 0, "decimals": 0, "color": {"mode": "thresholds"}, "thresholds": {"mode": "absolute", "steps": color}, "noValue": t("no data", "нет данных")},
              {"orientation": "horizontal", "displayMode": "gradient", "valueMode": "color", "showUnfilled": True, "namePlacement": "left",
               "minVizHeight": 16, "minVizWidth": 8, "sizing": "auto", "reduceOptions": LAST}, desc=desc)

    def table(title, queries, x, y, w, h, columns, sort, overrides, desc="", hide=()):
        """EN: columns: label or "Value #A" -> the name of the column, in this order.
        RU: columns: метка или "Value #A" -> имя столбца, в этом порядке.
        """
        hidden = {k: True for k in ("Time", "job", "instance", "__name__", *hide)}
        panel("table", title, [tgt(q, ref=ref, instant=True, fmt="table") for ref, q in zip("ABCDEFGHI", queries)], x, y, w, h,
              {"custom": {"align": "auto", "cellOptions": {"type": "auto"}, "filterable": True}, "noValue": "—"},
              {"showHeader": True, "cellHeight": "sm", "footer": {"show": False}, "sortBy": [{"displayName": sort, "desc": True}]}, overrides, desc,
              [{"id": "merge", "options": {}},
               {"id": "organize", "options": {"excludeByName": hidden, "renameByName": columns, "indexByName": {k: i for i, k in enumerate(columns)}}}])

    def props(name, **kw):
        keys = {"width": "custom.width", "cell": "custom.cellOptions"}
        return {"matcher": {"id": "byName", "options": name}, "properties": [{"id": keys.get(k, k), "value": v} for k, v in kw.items()]}

    def paint(name, color):
        return props(name, color={"mode": "fixed", "fixedColor": color})

    def words(zero, one, zero_color=RED):
        return [{"type": "value", "options": {"0": {"text": zero, "color": zero_color, "index": 0}, "1": {"text": one, "color": GREEN, "index": 1}}}]

    def level(*pairs):
        return {"mode": "absolute", "steps": steps(*pairs)}

    updown = words(t("DOWN", "НЕ РАБОТАЕТ"), t("UP", "РАБОТАЕТ"))
    colored, gauge = {"type": "color-text"}, {"type": "gauge", "mode": "gradient"}
    FIXED = {"mode": "fixed", "fixedColor": BLUE}
    repo = t("repository", "репозиторий")

    # ---- overview · обзор
    y = 0
    row(t("Overview", "Обзор"), y)
    y += 1
    stat(t("Repositories", "Репозитории"), f"count(github_repo_info{R})", 0, y, steps(PURPLE))
    stat(t("Stars ⭐", "Звёзды ⭐"), f"sum(github_repo_stars{R})", 3, y, steps(YELLOW), area=True)
    stat(t("Forks 🍴", "Форки 🍴"), f"sum(github_repo_forks{R})", 6, y, area=True)
    stat(t("Followers 👤", "Подписчики 👤"), "max(github_user_followers)", 9, y, steps(GREEN), area=True)
    stat(t("Open issues", "Issues"), f"sum(github_repo_open_issues{R})", 12, y, steps(GREEN, (1, ORANGE), (10, RED)), background=True,
         desc=t("Without pull requests", "Открытые, без pull request'ов"))
    stat(t("Open PRs", "Открытые PR"), f"sum(github_repo_open_pull_requests{R})", 15, y, steps(GREEN, (1, ORANGE), (5, RED)), background=True)
    stat(t("CI is green", "CI зелёный"), f"avg(github_ci_last_run_success{R})", 18, y, steps(RED, (0.7, ORANGE), (0.99, GREEN)), unit="percentunit", background=True,
         desc=t("Workflows whose last run on the main branch passed", "Доля workflow, у которых последний запуск на основной ветке успешен"))
    stat(t("Alerts", "Алерты"), f"sum(github_security_alerts_open{R})", 21, y, steps(GREEN, (1, RED)), background=True,
         desc=t("Open Dependabot alerts and secrets that GitHub found", "Открытые алерты Dependabot и найденные секреты"))
    y += 4
    stat(t("New stars", "Звёзды, 7 д"), f"sum(github_repo_stars{R}) - sum(github_repo_stars{R} offset 7d)", 0, y, steps(GREY, (1, GREEN)),
         desc=t("In 7 days, needs a week of history", "За 7 дней, нужна неделя истории"))
    stat(t("Views", "Просмотры"), f"sum(github_repo_traffic_views_14d{R})", 3, y, area=True,
         desc=t("In 14 days, GitHub does not keep the traffic longer", "За 14 дней, дольше GitHub трафик не хранит"))
    stat(t("Visitors", "Посетители"), f"sum(github_repo_traffic_views_unique_14d{R})", 6, y,
         desc=t("Unique, in 14 days. A person who saw two repositories counts twice", "Уникальные, за 14 дней. Один человек в двух репозиториях считается дважды"))
    stat(t("Clones", "Клоны"), f"sum(github_repo_traffic_clones_14d{R})", 9, y, steps(PURPLE), area=True,
         desc=t("In 14 days, with bots and CI", "За 14 дней, включая ботов и CI"))
    stat(t("Downloads", "Скачивания"), f"sum(github_repo_downloads_total{R})", 12, y, steps(GREEN), area=True,
         desc=t("Files of the latest 5 releases of every repository", "Файлы последних пяти релизов каждого репозитория"))
    stat(t("Fork PRs", "PR форков"), f"sum(github_repo_open_pull_requests_from_forks{R})", 15, y, steps(GREEN, (1, ORANGE)), background=True,
         desc=t("Other people offer changes and wait for you", "Чужие правки ждут вашего решения"))
    stat(t("CI waits", "CI ждёт"), f"sum(github_ci_runs_action_required{R})", 18, y, steps(GREEN, (1, ORANGE)), background=True,
         desc=t("Runs for new contributors don't start until you approve them", "Запуски от новых авторов не начнутся, пока вы их не разрешите"))
    stat(t("Last push", "Последний push"), f"time() - max(github_repo_pushed_timestamp_seconds{R})", 21, y, steps(TEXT), unit="s")
    y += 4

    # ---- history · история
    row(t("History", "Динамика"), y)
    y += 1
    forks, people, issues, prs, from_forks = t("forks", "форки"), t("followers", "подписчики"), "issues", "PR", t("PRs from forks", "PR из форков")
    graph(t("Stars by repository", "Звёзды по репозиториям"), [tgt(short(f"github_repo_stars{R}"), "{{name}}")], 0, y, 12, 8, stack=True)
    graph(t("Forks and followers", "Форки и подписчики"), [tgt(f"sum(github_repo_forks{R})", forks), tgt("max(github_user_followers)", people, "B")], 12, y, 12, 8,
          [paint(forks, BLUE), paint(people, GREEN)])
    y += 8
    graph(t("Open issues and PRs", "Открытые issues и PR"),
          [tgt(f"sum(github_repo_open_issues{R})", issues), tgt(f"sum(github_repo_open_pull_requests{R})", prs, "B"),
           tgt(f"sum(github_repo_open_pull_requests_from_forks{R})", from_forks, "C")], 0, y, 8, 7, [paint(issues, ORANGE), paint(prs, BLUE), paint(from_forks, PURPLE)])
    graph(t("Views, the last 14 days at every point", "Просмотры, в каждой точке за 14 дней"), [tgt(short(f"github_repo_traffic_views_14d{R}"), "{{name}}")], 8, y, 8, 7)
    graph(t("Release downloads", "Скачивания релизов"), [tgt(short(f"github_repo_downloads_total{R}"), "{{name}}")], 16, y, 8, 7, stack=True)
    y += 7

    # ---- activity and achievements · активность и достижения
    # EN: The part "activity" of the exporter, every 30 minutes. The GitHub search counts PRs and issues of the user
    #   in all repositories, not only in your own; GraphQL gives the contributions.
    # RU: Раздел «activity» экспортёра, каждые 30 минут. Поиск GitHub считает PR и issues пользователя
    #   во всех репозиториях, а не только в ваших; вклад даёт GraphQL.
    row(t("Activity and achievements", "Активность и достижения"), y)
    y += 1
    merged, all_prs = 'max(github_user_pull_requests{state="merged"})', 'max(github_user_pull_requests{state="all"})'
    goal = 'max(github_user_achievement_next{achievement="pull_shark"})'
    tiers = [{"type": "value", "options": {str(i): {"text": name, "index": i} for i, name in
                                           enumerate((t("not yet", "ещё нет"), "x1", "x2", "x3", t("x4 (all)", "x4 (максимум)")))}}]
    stat(t("PRs merged 🟣", "Влито PR 🟣"), merged, 0, y, steps(PURPLE), w=4, area=True,
         desc=t("Your merged pull requests in all repositories on GitHub, for all the time (search is:pr author:… is:merged)",
                "Ваши влитые pull request'ы во всех репозиториях GitHub за всё время (поиск is:pr author:… is:merged)"))
    stat(t("All PRs", "PR всего"), all_prs, 4, y, desc=t("Open, merged and closed", "Открытые, влитые и закрытые"))
    stat(t("Issues opened", "Issues создано"), "max(github_user_issues_opened)", 7, y, steps(ORANGE))
    stat(t("Contributions, year 🟩", "Вклад за год 🟩"), "max(github_user_contributions_year)", 10, y, steps(GREEN), w=4, area=True,
         desc=t('Like "N contributions in the last year" on your profile. Needs a token, GitHub gives GraphQL only with one',
                "Как «N contributions in the last year» в профиле. Нужен токен: без него GitHub не отдаёт GraphQL"))
    stat("Pull Shark 🦈", 'max(github_user_achievement_tier{achievement="pull_shark"})', 14, y, steps(GREY, (1, BLUE), (3, PURPLE), (4, YELLOW)),
         background=True, mappings=tiers, desc=t("The achievement for merged PRs: x1 = 2, x2 = 16, x3 = 128, x4 = 1024",
                                                 "Достижение за влитые PR: x1 = 2, x2 = 16, x3 = 128, x4 = 1024"))
    stat(t("To the next tier", "До следующего уровня"), f"{goal} - {merged}", 17, y, steps(TEXT), no_value=t("all taken", "всё взято"),
         desc=t("How many merged PRs are left until the next tier of Pull Shark", "Сколько ещё влитых PR нужно до следующего уровня Pull Shark"))
    stat(t("Tier progress", "Прогресс уровня"), f"{merged} / {goal}", 20, y, steps(BLUE, (0.5, PURPLE), (0.9, GREEN)), w=4, unit="percentunit",
         background=True)
    y += 4
    m_name, a_name, g_name = t("merged", "влитые"), t("all", "все"), t("Pull Shark goal", "цель Pull Shark")
    graph(t("Pull requests: merged and all", "PR: влитые и все"), [tgt(merged, m_name), tgt(all_prs, a_name, "B"), tgt(goal, g_name, "C")], 0, y, 12, 8,
          [paint(m_name, PURPLE), paint(a_name, BLUE),
           {"matcher": {"id": "byName", "options": g_name}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": GREY}},
                                                                            {"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [10, 10]}},
                                                                            {"id": "custom.fillOpacity", "value": 0}]}],
          desc=t("For all the time. The dashed line is the next tier of the achievement", "Накопительно за всё время; пунктир - следующий уровень достижения"))
    kinds = {"commits": t("commits", "коммиты"), "pull_requests": t("pull requests", "PR"), "issues": "issues", "reviews": t("reviews", "ревью"),
             "repositories": t("new repositories", "новые репозитории"), "private": t("private", "приватный вклад")}
    graph(t("Contributions in 12 months by kind", "Вклад за 12 месяцев по видам"), [tgt("max by (kind) (github_user_contributions_year_kind)", "{{kind}}")],
          12, y, 12, 8, [props(k, displayName=v) for k, v in kinds.items()], stack=True,
          desc=t("A moving window of 12 months: it grows with new work and falls when old work gets older than a year",
                 "Скользящее окно 12 месяцев: растёт с новой работой и падает, когда старая уходит за год"))
    y += 8

    # ---- repositories · репозитории
    row(t("Repositories", "Репозитории"), y)
    y += 1
    down, views, clones, alerts, pushed = t("downloads", "скачивания"), t("views 14d", "просмотры 14д"), t("clones 14d", "клоны 14д"), t("alerts", "алерты"), t("last push", "последний push")
    table(t("All repositories", "Все репозитории"),
          [by("repo", m) for m in ("github_repo_stars", "github_repo_forks", "github_repo_open_issues", "github_repo_open_pull_requests", "github_repo_downloads_total",
                               "github_repo_traffic_views_14d", "github_repo_traffic_clones_14d")]
          + [f"sum by (repo) (github_security_alerts_open{R})", f"time() - {by('repo', 'github_repo_pushed_timestamp_seconds')}"], 0, y, 24, 9,
          {"repo": repo, "Value #A": "⭐", "Value #B": "🍴", "Value #C": issues, "Value #D": prs, "Value #E": down, "Value #F": views, "Value #G": clones,
           "Value #H": alerts, "Value #I": pushed}, "⭐",
          [props(repo, width=330), props("⭐", width=70), props("🍴", width=70)]
          + [props(c, width=80, thresholds=level(GREEN, (1, ORANGE), (3, RED)), cell=colored) for c in (issues, prs)]
          + [props(c, width=140, cell=gauge, color=FIXED, min=0, fieldMinMax=True) for c in (down, views, clones)]
          + [props(alerts, width=80, thresholds=level(GREEN, (1, RED)), cell=colored), props(pushed, unit="s", decimals=0)])
    y += 9

    # ---- CI and security · CI и безопасность
    row(t("CI and security", "CI и безопасность"), y)
    y += 1
    result, when, took = t("result", "результат"), t("ago", "назад"), t("took", "длилось")
    table(t("The last run of every workflow on the main branch", "Последний запуск каждого workflow на основной ветке"),
          [by("repo, workflow", "github_ci_last_run_success"), f"time() - {by('repo, workflow', 'github_ci_last_run_timestamp_seconds')}",
           by("repo, workflow", "github_ci_last_run_duration_seconds")], 0, y, 14, 9,
          {"repo": repo, "workflow": "workflow", "Value #A": result, "Value #B": when, "Value #C": took}, result,
          [props(result, width=130, mappings=words(t("❌ failed", "❌ упал"), t("✅ passed", "✅ успешно")), cell=colored),
           props(when, width=110, unit="s", decimals=0), props(took, width=100, unit="s")])
    panels[-1]["options"]["sortBy"][0]["desc"] = False          # failed first · сначала упавшие
    graph(t("CI runs by result, the latest 50 of every repository", "Запуски CI по результату, последние 50 в каждом репозитории"),
          [tgt(f"sum by (conclusion) (github_ci_runs_recent{R})", "{{conclusion}}")], 14, y, 10, 9,
          [paint("success", GREEN), paint("failure", RED), paint("cancelled", GREY), paint("action_required", ORANGE), paint("skipped", "#5a5a5a"), paint("timed_out", PURPLE)],
          stack=True)
    y += 9
    bars(t("Security alerts by repository", "Алерты безопасности по репозиториям"), f"sum by (repo) (github_security_alerts_open{R})", 0, y, 8, 8, steps(GREEN, (1, RED)))
    bars(t("Views in 14 days, top 10", "Просмотры за 14 дней, топ-10"), f"topk(10, github_repo_traffic_views_14d{R})", 8, y, 8, 8, steps(BLUE))
    bars(t("Clones in 14 days, top 10", "Клоны за 14 дней, топ-10"), f"topk(10, github_repo_traffic_clones_14d{R})", 16, y, 8, 8, steps(PURPLE))
    y += 8

    # ---- visitors · посетители
    row(t("Where people come from and what they read, 14 days", "Откуда приходят и что читают, 14 дней"), y)
    y += 1
    seen, site, page = t("views", "просмотры"), t("from", "откуда"), t("page", "страница")
    table(t("Sites", "Источники переходов"), [f"topk(30, github_repo_referrer_views_14d{R})"], 0, y, 12, 8, {"referrer": site, "repo": repo, "Value": seen}, seen,
          [props(seen, width=160, cell=gauge, color=FIXED, min=0, fieldMinMax=True)])
    table(t("Popular pages", "Популярные страницы"), [f"topk(30, github_repo_path_views_14d{R})"], 12, y, 12, 8, {"path": page, "repo": repo, "Value": seen}, seen,
          [props(seen, width=160, cell=gauge, color=FIXED, min=0, fieldMinMax=True)])
    y += 8

    # ---- releases · релизы
    row(t("Releases", "Релизы"), y)
    y += 1
    version, age, pre, file = t("version", "версия"), t("age", "возраст"), t("pre-release", "пре-релиз"), t("file", "файл")
    table(t("The latest release of every repository", "Последний релиз каждого репозитория"),
          [f"time() - {by('repo', 'github_repo_release_published_timestamp_seconds')}", by("repo", "github_repo_downloads_total"),
           by("repo, tag, prerelease", "github_repo_release_info")], 0, y, 12, 8,
          {"repo": repo, "tag": version, "Value #A": age, "Value #B": down, "prerelease": pre}, down,
          [props(version, width=90), props(age, width=110, unit="s", decimals=0), props(down, width=140, cell=gauge, color=FIXED, min=0, fieldMinMax=True), props(pre, width=100)], hide=("Value #C",))
    table(t("Downloads by file", "Скачивания по файлам"), [f"topk(40, github_repo_release_downloads{R})"], 12, y, 12, 8, {"asset": file, "repo": repo, "tag": version, "Value": down}, down,
          [props(version, width=90), props(down, width=140, cell=gauge, color=FIXED, min=0, fieldMinMax=True)])
    y += 8

    # ---- Telegram · сообщения в Telegram
    row(t("Messages to Telegram (github-notify)", "Сообщения в Telegram (github-notify)"), y)
    y += 1
    stat(t("Service", "Сервис"), f"min(up{{{N}}}) * min(github_notify_up{{{N}}})", 0, y, steps(RED, (1, GREEN)), background=True, mappings=updown, no_value=t("no data", "нет данных"),
         desc=t("Prometheus gets the metrics, and the last poll of GitHub was not long ago", "Prometheus получает метрики, и последний опрос GitHub был недавно"))
    stat(t("Sent, 24 h", "За сутки"), f"sum(increase(github_notify_sent_total{{{N}}}[24h]))", 3, y, steps(GREEN))
    stat(t("In the queue", "В очереди"), f"sum(github_notify_outbox{{{N}}})", 6, y, steps(GREEN, (1, ORANGE), (20, RED)), background=True,
         desc=t("Telegram has not taken them yet, the service tries again by itself", "Telegram их ещё не принял, сервис повторит сам"))
    stat(t("API limit", "Лимит API"), "min(github_api_rate_remaining) or min(github_notify_github_rate_remaining)", 9, y, steps(RED, (500, ORANGE), (1500, GREEN)), background=True,
         desc=t("Requests left of 5000 in an hour, both services use one token", "Осталось запросов из 5000 в час, у обоих сервисов один токен"))
    stat(t("Sources off", "Отключено"), f"sum(github_notify_source_disabled{{{N}}}) or vector(0)", 12, y, steps(GREEN, (2, ORANGE)), background=True,
         desc=t("Sources the token has no rights for. 1 is normal: personal notifications need a classic token",
                "Источники, на которые у токена нет прав. 1 это норма: личным уведомлениям нужен classic-токен"))
    stat(t("Works for", "Работает"), f"min(github_notify_uptime_seconds{{{N}}})", 15, y, steps(TEXT), unit="s")
    stat(t("Version", "Версия"), f"github_notify_info{{{N}}}", 18, y, steps(PURPLE), legend="{{version}}")
    stat(t("Watched", "В опросе"), f"max(github_notify_repos{{{N}}})", 21, y)
    y += 4
    graph(t("What was sent", "Что отправлено"), [tgt(f"sum by (kind) (increase(github_notify_sent_total{{{N}}}[$__interval]))", "{{kind}}", interval="1h")], 0, y, 6, 7, bars=True, stack=True)
    routes = [(t("by the bot", "ботом"), "sent_direct", BLUE), (t("through the gateway", "через шлюз"), "sent_gateway", GREEN),
              (t("bypassed the gateway", "мимо шлюза"), "sent_fallback", ORANGE), (t("GitHub was late", "GitHub опоздал"), "events_late", GREY)]
    graph(t("How messages went", "Как ушли сообщения"), [tgt(f'sum(increase(github_notify_events_total{{{N}, what="{what}"}}[$__interval]))', name, ref, interval="1h")
                                                          for ref, (name, what, _) in zip("ABCD", routes)], 6, y, 6, 7, [paint(name, color) for name, _, color in routes], bars=True,
          desc=t("By the bot, or through the optional alert gateway (TV_URL). Late: events that GitHub showed later than LATE_AFTER",
                 "Ботом или через необязательный шлюз алертов (TV_URL). Опоздал: события, которые GitHub показал позже LATE_AFTER"))
    errors = [(t("loop", "цикл"), "pass_errors", RED), ("GitHub", "gh_errors", PURPLE), ("Telegram", "tg_errors", ORANGE)]
    graph(t("Errors", "Ошибки"), [tgt(f'sum(increase(github_notify_events_total{{{N}, what="{what}"}}[$__interval]))', name, ref, interval="1h")
                                  for ref, (name, what, _) in zip("ABC", errors)], 12, y, 6, 7, [paint(name, color) for name, _, color in errors], bars=True)
    graph(t("GitHub requests left in the hour", "Остаток запросов GitHub в часе"),
          [tgt("max(github_api_rate_remaining)", "exporter"), tgt("max(github_notify_github_rate_remaining)", "notify", "B")], 18, y, 6, 7)
    y += 7

    # ---- exporter · экспортёр
    row(t("Exporter (github-exporter)", "Экспортер (github-exporter)"), y)
    y += 1
    part, on, errs, fresh, secs = t("part", "часть"), t("on", "включена"), t("errors", "ошибок"), t("updated ago", "обновлено назад"), t("took", "собиралась")
    stat(t("Exporter", "Экспортер"), f"min(up{{{E}}}) * min(github_exporter_up{{{E}}})", 0, y, steps(RED, (1, GREEN)), w=4, h=8, background=True, mappings=updown,
         no_value=t("no data", "нет данных"))
    table(t("Parts", "Части сбора"), [by("part", "github_exporter_source_enabled", f"{{{E}}}"),
                                      f"time() - {by('part', 'github_exporter_part_last_success_timestamp_seconds', f'{{{E}}}')}",
                                      by("part", "github_exporter_part_duration_seconds", f"{{{E}}}"), by("part", "github_exporter_part_errors_total", f"{{{E}}}")], 4, y, 20, 8,
          {"part": part, "Value #A": on, "Value #B": fresh, "Value #C": secs, "Value #D": errs}, on,
          [props(on, mappings=words(t("no, the token has no rights", "нет, у токена нет прав"), t("yes", "да"), ORANGE), cell=colored), props(fresh, unit="s", decimals=0),
           props(secs, unit="s", decimals=1), props(errs, thresholds=level(GREEN, (1, ORANGE)), cell=colored)])

    return {"uid": f"github-notify-{lang}", "title": t("GitHub repositories", "Репозитории GitHub"),
            "description": t("Stars, traffic, CI, releases and security of your GitHub repositories, and your activity on GitHub",
                             "Звёзды, трафик, CI, релизы и безопасность ваших репозиториев GitHub, и ваша активность на GitHub")
            + ". https://github.com/play4cake/github-notify",
            "tags": ["github"], "timezone": "browser", "schemaVersion": 41, "editable": True, "time": {"from": "now-30d", "to": "now"}, "refresh": "5m",
            "graphTooltip": 1, "panels": panels,
            "templating": {"list": [
                {"name": "datasource", "label": "Prometheus", "type": "datasource", "query": "prometheus", "hide": 0, "refresh": 1, "current": {}, "options": [],
                 "includeAll": False, "multi": False, "regex": ""},
                {"name": "repo", "label": t("Repository", "Репозиторий"), "type": "query", "datasource": DS, "hide": 0, "definition": "label_values(github_repo_info, repo)",
                 "query": {"query": "label_values(github_repo_info, repo)", "refId": "repo"}, "refresh": 2, "sort": 1, "regex": "", "includeAll": True, "allValue": ".*",
                 "multi": True, "current": {"selected": True, "text": ["All"], "value": ["$__all"]}, "options": []}]}}


bad = 0
for language in ("en", "ru"):
    path = OUT / f"github-{language}.json"
    text = json.dumps(build(language), ensure_ascii=False, indent=2) + "\n"
    if "--check" in sys.argv:
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            print(f"{path.name}: old, run tools/make-dashboards.py")
            bad = 1
    else:
        OUT.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(path.name)
sys.exit(bad)
