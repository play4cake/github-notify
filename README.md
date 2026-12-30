<p align="center"><img src="docs/banner.png" alt="github-notify" width="100%"></p>

<p align="center"><a href="#english">🇬🇧 English</a> · <a href="#russian">🇷🇺 Русский</a></p>

<p align="center">
  <a href="https://github.com/play4cake/github-notify/releases"><img src="https://img.shields.io/github/v/release/play4cake/github-notify?style=flat-square&amp;color=7cc4ff&amp;labelColor=231b4a" alt="Release"></a>
  <a href="https://github.com/play4cake/github-notify/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/play4cake/github-notify/ci.yml?branch=main&amp;label=CI&amp;style=flat-square&amp;labelColor=231b4a" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/play4cake/github-notify?style=flat-square&amp;color=a99be0&amp;labelColor=231b4a" alt="License: MIT"></a>
  <img src="docs/badges/github.svg" alt="GitHub events">
  <img src="docs/badges/telegram.svg" alt="Telegram messages">
  <img src="docs/badges/prometheus.svg" alt="Prometheus metrics">
  <img src="docs/badges/grafana.svg" alt="Grafana dashboards">
  <a href="https://github.com/play4cake/github-notify/pkgs/container/github-notify"><img src="docs/badges/container-image.svg" alt="Container image: Docker, Podman"></a>
</p>

<a id="contents"></a>

## 📖 Contents · Содержание

| 🇬🇧 English | 🇷🇺 Русский |
| --- | --- |
| [🔔 github-notify](#english) | [🔔 github-notify](#russian) |
| [✨ What it tells you](#en-what-it-tells) | [✨ О чём пишет](#ru-what-it-tells) |
| [📅 Weekly summary](#en-weekly) | [📅 Сводка за неделю](#ru-weekly) |
| [📦 What you need](#en-what-you-need) | [📦 Что нужно](#ru-what-you-need) |
| [🤖 1. Make a bot](#en-make-a-bot) | [🤖 1. Сделать бота](#ru-make-a-bot) |
| [🔑 2. Make a token](#en-token) | [🔑 2. Сделать токен](#ru-token) |
| [🐳 3. Start with Docker](#en-docker) | [🐳 3. Запустить с Docker](#ru-docker) |
| [🦭 Or with Podman](#en-podman) | [🦭 Или с Podman](#ru-podman) |
| [🦭 Or with Podman compose](#en-podman-compose) | [🦭 Или с Podman compose](#ru-podman-compose) |
| [🐳 Or with Docker, without compose](#en-docker-run) | [🐳 Или с Docker без compose](#ru-docker-run) |
| [🦭 Or with Podman, without Quadlet](#en-podman-run) | [🦭 Или с Podman без Quadlet](#ru-podman-run) |
| [📊 Dashboard for Grafana](#en-dashboard) | [📊 Дашборд для Grafana](#ru-dashboard) |
| [⚙️ Settings](#en-settings) | [⚙️ Настройки](#ru-settings) |
| [🛠️ Commands](#en-commands) | [🛠️ Команды](#ru-commands) |
| [🔒 Safety](#en-safety) | [🔒 Безопасность](#ru-safety) |
| [🧹 Update and remove](#en-remove) | [🧹 Обновить и удалить](#ru-remove) |
| [❓ Problems](#en-problems) | [❓ Если что-то не так](#ru-problems) |
| [📄 License](#en-license) | [📄 Лицензия](#ru-license) |

<a id="english"></a>

# 🔔 github-notify

Somebody starred your project, opened an issue or sent a pull request, and the email from GitHub got lost? This service writes to your Telegram.

It asks the GitHub API once a minute, so it needs no webhooks and no open ports. New repositories are picked up by themselves. There is also an exporter for **Prometheus** and a dashboard for **Grafana**, you can skip them.

| | |
|---|---|
| 🔔 **Messages** | stars, forks, issues, pull requests, reviews, comments, pushes, releases, CI, security alerts, followers |
| 📅 **Weekly summary** | merged PRs, issues, stars, comments, CI, contributions and Pull Shark progress in one message |
| 📊 **Metrics** | a Prometheus exporter, Grafana dashboards in English and Russian, example alert rules |
| 📦 **Runs as** | a container for Docker or Podman; Python with no dependencies, no open ports to the outside |
| 🔑 **Needs** | a Telegram bot and a GitHub token that can only read |

<p align="center"><img src="docs/example-en.png" alt="Example messages" width="70%"></p>

<a id="en-what-it-tells"></a>
## ✨ What it tells you

| Message | About |
|---|---|
| ⭐ 💔 | new star, star removed |
| 🍴 | fork |
| 🐞 ✅ 🔁 | issue opened, closed, reopened |
| 🔀 🟣 🚫 👀 | pull request opened, merged, closed, ready for review |
| 💬 | comments on issues, pull requests, code and commits |
| ✅ 🔧 | review: approved, asks for changes |
| 📦 🌱 🏷 🗑 | push with the list of commits, new branch, new tag, deleted |
| 🚀 | release |
| ❌ ⏳ | CI failed, CI waits for your approval (a pull request from a new contributor) |
| 🔴 🔑 | Dependabot alert, a secret found in the repository |
| 👤 👋 | new follower, somebody unfollowed you |
| 🆕 🌍 👥 | new repository, it became public, access changed |
| 🕓 | a line under the title: GitHub showed this event late, with how long ago it happened |
| 📊 | once a week: a summary of your week on GitHub, see below |

Your own actions come without sound, `github-actions[bot]` is ignored. Both can be changed. If a lot happens at once, you get 15 messages at most, the last one is a summary.

The first start is quiet: old events are only remembered. If Telegram is down, messages wait in a queue on the disk.

<p align="center"><img src="docs/messages-events-en.png" alt="Telegram chat: a new issue with a quote, a push with three commits, a star that GitHub showed a day late, a secret found in a repository, each with a button" width="75%"><br><sub>A new issue, your own push without sound (🔕), a late star, a leaked key. Example data.</sub></p>

<p align="center"><img src="docs/how-it-works.png" alt="How it works: github-notify polls the GitHub API every 60 seconds, makes cards, keeps them in a queue in SQLite and sends them to Telegram or to an optional gateway; github-exporter gives metrics to Prometheus and Grafana" width="100%"></p>

> GitHub shows public events with a delay, from seconds to a few minutes. Reactions to comments are not in the API events, so there are no messages about them.

<a id="en-weekly"></a>
## 📅 Weekly summary

Once a week (`WEEKLY_AT`, by default Sunday 12:00 at `WEEKLY_TZ`, by default UTC) one message with sound comes:

<p align="center"><img src="docs/weekly-en.png" alt="Telegram message: the weekly summary with merged PRs, issues, stars, comments, pushes, CI, contributions, totals and Pull Shark progress" width="70%"><br><sub>The weekly summary. Example data.</sub></p>

<details><summary>The same as text</summary>

```
📊 GitHub this week · Dec 20–Dec 27

🟣 Your PRs merged: 28 · opened 30
📥 PRs from other people to your repositories: 4
🐞 Issues: opened 1 · closed 1
⭐ stars +2 · 🍴 forks 0 · 👥 followers +1
💬 Comments: 12 (from other people 3)
⬆️ Pushes: 40 · 🏷 releases 2
✅ CI: no failures
🟩 Contributions this week: 95 (commits 50 · PRs 30 · issues 1 · reviews 0)
🔥 Most active: tiny-server (21), weather-cli (14), dotfiles (9)

Total: 🟣 PRs merged 78 · ⭐ 12 · 👥 3 · 🟩 contributions in a year 640
🦈 Pull Shark x3: 78/128, 50 to go
                                   [ Profile on GitHub ]
```

</details>

Where the numbers come from:

- PRs and issues: the GitHub search, in all repositories, not only yours.
- Comments, pushes and releases: the events of your repositories.
- Stars and followers: the difference with the snapshot of the last week.
- Contributions: GraphQL, as in the calendar of your profile.

What GitHub did not give is left out of the message, it is not shown as a zero. The first start only remembers the starting point. If the service was stopped at the time of the summary, the summary comes at the start, for the whole missed period. `WEEKLY_AT=off` turns it off.

To see it now: `docker compose run --rm github-notify weekly-preview` (or `weekly-preview 30` for 30 days), nothing is sent.

<a id="en-what-you-need"></a>
## 📦 What you need

- Docker with the compose plugin, or Podman 4.4+
- a Telegram bot and a GitHub token, see below
- it watches repositories that belong to your account. Repositories of organizations are not supported

<a id="en-make-a-bot"></a>
## 🤖 1. Make a bot

1. Write `/newbot` to [@BotFather](https://t.me/BotFather) and copy the token.
2. Write anything to your new bot, or add it to a group.
3. Open `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser. Your chat ID is in `chat.id`. Groups have a negative number.

<a id="en-token"></a>
## 🔑 2. Make a token

The token only has to read. Don't use the one you push with.

1. Open [a new fine-grained token](https://github.com/settings/personal-access-tokens/new).
2. **Repository access**: All repositories.
3. **Permissions → Repositories**, everything **Read-only**:

| Permission | What for |
|---|---|
| Metadata | added by itself |
| Issues, Pull requests | titles and text in messages |
| Actions | CI |
| Dependabot alerts, Secret scanning alerts | security alerts |
| Contents | *optional:* commits of a push to a **private** repository |
| Administration | *optional:* views and clones on the dashboard. A wide right, even for reading: skip it if you don't need the traffic |

If a right is missing, that part turns itself off and the rest works.

Messages about mentions and review requests in other people's repositories need a classic token with the right `notifications`. GitHub doesn't give them to fine-grained tokens.

<a id="en-docker"></a>
## 🐳 3. Start with Docker

```sh
git clone https://github.com/play4cake/github-notify.git
cd github-notify
cp .env.example .env && chmod 600 .env
nano .env
```

In `.env` set your login, the token, the bot, the chat and the language of the messages: `UI_LANG=en` or `UI_LANG=ru`. Then start the service:

```sh
docker compose up -d --build
```

In a minute the bot writes "github-notify started". Want to see the cards first? This prints the latest events of your repositories and sends nothing:

```sh
docker compose run --rm github-notify dry-run
```

<p align="center"><img src="docs/terminal-start.svg" alt="Animated terminal: dry-run prints a card of a pull request, docker compose starts the service, the log of the first start" width="90%"><br><sub><code>dry-run</code>, then the first start: old events are only remembered. Example data. A still frame: <a href="docs/terminal-start.png">terminal-start.png</a>.</sub></p>

**Ready image.** Each release is also published to the GitHub Container Registry: `ghcr.io/play4cake/github-notify:<version>` (and `:latest`). No login is needed. To skip the build, pull it (`docker pull ghcr.io/play4cake/github-notify:1.4.2` or `podman pull …`) and use that name instead of the locally built `github-notify` image, in `compose.yaml` (`image:`, without `--build`) or in the commands below.

**Signed image.** Since 1.4.2 every published image has a signed build provenance attestation (SLSA). It proves that the release workflow of this repository built the image from the tagged commit. Check it with GitHub CLI:

```sh
gh attestation verify oci://ghcr.io/play4cake/github-notify:1.4.2 --repo play4cake/github-notify
```

The command compares the image digest with the attestation.

<a id="en-podman"></a>
## 🦭 Or with Podman

As root, the container becomes a systemd service:

```sh
podman build -t localhost/github-notify .
install -m 600 .env.example /etc/github-notify.env
nano /etc/github-notify.env
install -m 644 deploy/quadlet/github-notify.container /etc/containers/systemd/
systemctl daemon-reload && systemctl start github-notify
```

<a id="en-podman-compose"></a>
## 🦭 Or with Podman compose

The same `compose.yaml`. `podman compose` runs docker-compose or podman-compose, whichever is installed. With docker-compose, start the Podman socket first. As root:

```sh
systemctl enable --now podman.socket
```

Without root:

```sh
systemctl --user enable --now podman.socket
```

Fill in the settings, build the image and start the service:

```sh
cp .env.example .env && chmod 600 .env
nano .env
podman build --format docker -t github-notify .
podman compose up -d
```

The image is built by `podman build`, so the build does not depend on the provider. `--format docker` keeps the health check of the image (the OCI format has none).

To start the exporter too:

```sh
podman compose --profile metrics up -d
```

<a id="en-docker-run"></a>
## 🐳 Or with Docker, without compose

Build the image and look at the cards first, nothing is sent:

```sh
docker build -t github-notify .
docker run --rm --env-file .env github-notify dry-run
```

Start the service:

```sh
docker volume create github-notify-data
docker run -d --name github-notify --restart unless-stopped --env-file .env \
  -v github-notify-data:/data -p 127.0.0.1:9886:8080 \
  --read-only --cap-drop ALL --security-opt no-new-privileges --memory 128m --pids-limit 64 \
  --log-opt max-size=2m --log-opt max-file=3 \
  github-notify
```

Metrics for Prometheus, optional. The same image, it never sees the token of the bot:

```sh
docker run -d --name github-exporter --restart unless-stopped --env-file .env -e TG_BOT_TOKEN= -e TG_CHAT_ID= -e TV_TOKEN= \
  -p 127.0.0.1:9887:8080 \
  --read-only --cap-drop ALL --security-opt no-new-privileges --memory 128m --pids-limit 64 \
  --log-opt max-size=2m --log-opt max-file=3 \
  github-notify exporter
```

The health check comes from the image: `docker ps` shows `healthy` in a minute.

<a id="en-podman-run"></a>
## 🦭 Or with Podman, without Quadlet

```sh
podman build -t localhost/github-notify .
podman run -d --name github-notify --restart unless-stopped --env-file .env \
  -v github-notify-data:/data -p 127.0.0.1:9886:8080 \
  --read-only --cap-drop ALL --security-opt no-new-privileges --memory 128m --pids-limit 64 \
  --health-cmd "python -m github_notify healthcheck" --health-interval 30s --health-timeout 10s \
  --health-retries 3 --health-start-period 60s \
  localhost/github-notify
podman run -d --name github-exporter --restart unless-stopped --env-file .env -e TG_BOT_TOKEN= -e TG_CHAT_ID= -e TV_TOKEN= \
  -p 127.0.0.1:9887:8080 \
  --read-only --cap-drop ALL --security-opt no-new-privileges --memory 128m --pids-limit 64 \
  --health-cmd "python -m github_notify healthcheck" --health-interval 30s --health-timeout 10s \
  --health-retries 3 --health-start-period 60s \
  localhost/github-notify exporter
```

Podman builds images in the OCI format, which has no health check, so it is given here. `--restart` does not survive a reboot of the host by itself: use Quadlet above for that, or enable `podman-restart.service`.

<a id="en-dashboard"></a>
## 📊 Dashboard for Grafana

Stars, forks, traffic, CI, releases and security alerts of all your repositories. GitHub keeps views and clones only for 14 days, Prometheus keeps them as long as you want.

The row "Activity and achievements" shows your merged and all pull requests, issues and contributions in a year on all of GitHub (`github_user_pull_requests`, `github_user_issues_opened`, `github_user_contributions_year`) and the progress of the Pull Shark achievement (`github_user_achievement_tier`, `github_user_achievement_next`). The exporter counts them every 30 minutes; contributions need a token, without one only the search works.

<p align="center"><img src="docs/dashboard-en.png" alt="Dashboard with GitHub repositories" width="100%"></p>

> The repositories on the picture are invented. The same demo on your computer: `docker compose -f demo/compose.yaml up -d`, then open <http://localhost:3000>. The first start takes a minute or two.

1. Start the exporter: `docker compose --profile metrics up -d --build`. With Podman install [github-exporter.container](deploy/quadlet/github-exporter.container) the same way as the first one.
2. Add the jobs from [scrape.yml](deploy/prometheus/scrape.yml) to `prometheus.yml`. Is Prometheus in a container? Put it in the same network and use `github-exporter:8080` and `github-notify:8080`.
3. In Grafana: Dashboards → New → Import → [github-en.json](dashboards/github-en.json).

Alert rules are in [alerts.yml](deploy/prometheus/alerts.yml), if you want them: a service is down, messages are stuck in the queue, a part of the exporter was not collected for 3 hours, CI of the main branch has been red for 2 hours, fewer than 300 requests to the GitHub API are left, a repository has open security alerts.

<a id="en-settings"></a>
## ⚙️ Settings

They are in `.env`, with Podman in `/etc/github-notify.env`. After a change: `docker compose up -d` or `systemctl restart github-notify`.

| Setting | Default | What it does |
|---|---|---|
| `GITHUB_USER`, `GITHUB_TOKEN` | | whose repositories to watch |
| `TG_BOT_TOKEN`, `TG_CHAT_ID` | | your bot and chat |
| `TG_THREAD_ID` | | topic in a group with topics |
| `HOST_LABEL` | | signature under each message |
| `UI_LANG` | `en` | `en` or `ru` |
| `OWN_ACTIVITY` | `quiet` | your own actions: `quiet` without sound, `all` like the others, `off` no messages |
| `IGNORE_ACTORS` | `github-actions[bot]` | logins to ignore, with a comma |
| `GITHUB_REPOS`, `EXCLUDE_REPOS` | all | only these repositories, or all except these |
| `POLL_INTERVAL` | `60` | seconds between polls |
| `WATCH_CI`, `WATCH_ALERTS`, `WATCH_FOLLOWERS` | `1` | `0` turns the part off |
| `NOTIFY_CI_SUCCESS` | `0` | `1` = also write when CI passes |
| `MAX_PER_PASS` | `15` | more messages than this become one summary |
| `LATE_AFTER` | `1800` | an event older than this many seconds gets the 🕓 late line, `0` = off |
| `WEEKLY_AT` | `sun 12:00` | the weekly summary: a day (`mon`…`sun`) and a time, `off` = no summary |
| `WEEKLY_TZ` | `+00:00` | the offset from UTC for `WEEKLY_AT` and the dates in the summary, like `+02:00` |
| `TV_URL`, `TV_TOKEN` | | an optional alert gateway, see below |
| `TV_FALLBACK_AFTER` | `600` | the gateway does not answer longer than this many seconds: the message goes to the bot directly |
| `STARTUP_MESSAGE` | `1` | `0` = quiet start |
| `LOG_LEVEL` | `INFO` | `DEBUG` shows every event |

**An optional alert gateway.** If several of your services write to Telegram, they may send through one gateway of your own. With `TV_URL` and `TV_TOKEN` set, every message goes to `POST {TV_URL}/v1/send` with the header `Authorization: Bearer {TV_TOKEN}` and the JSON `{"service": "github-notify", "text": …, "level": "info" | "warn" | "crit", "silent": …, "ts": …, "reply_markup": …}`.

- The text is Telegram HTML without the signature, the gateway signs the message itself.
- `level`: security alerts are `crit`, summaries and the start message are `info`, the rest is `warn`.

What the answers of the gateway mean:

- `2xx`: the message is sent.
- `400` or `413`: the message is dropped.
- `401` or `403` (the key is refused): the bot sends the message at once.
- No answer, `429` or `5xx`: the message waits in the queue, and after `TV_FALLBACK_AFTER` seconds the bot sends it with the note "⚠️ bypassed the gateway".

With a gateway the bot is optional: without `TG_BOT_TOKEN` and `TG_CHAT_ID` messages wait for the gateway. Without `TV_*` the bot sends everything.

<a id="en-commands"></a>
## 🛠️ Commands

```sh
docker compose run --rm github-notify send-test
docker compose run --rm github-notify dry-run
docker compose run --rm github-notify weekly-preview
curl -s http://127.0.0.1:9886/status
docker compose logs -f github-notify
```

- `send-test`: send a test message.
- `dry-run`: print the cards to the console, nothing is sent.
- `weekly-preview`: print the weekly summary to the console, nothing is sent.
- `/status`: what works and what is turned off.
- `logs -f`: follow the log.

With Podman: `podman exec github-notify python -m github_notify send-test`, `journalctl -u github-notify -f`.

<p align="center"><img src="docs/terminal-metrics.png" alt="Terminal: /status of github-notify with a source that is turned off, and metrics of one repository from github-exporter" width="90%"><br><sub><code>/status</code> of the notifier and a part of the metrics of the exporter. Example data.</sub></p>

<a id="en-safety"></a>
## 🔒 Safety

- **Give it a token that can only read.** Then nobody can change anything with a stolen token. It can still read your repositories and, with the right *Secret scanning alerts*, the secrets that GitHub found in them. Skip that right if you don't need these messages.
- The container runs as `nobody`, without capabilities, with a read-only file system. It can write only to its own volume.
- It listens on `127.0.0.1` only: status and metrics for Prometheus.
- Tokens don't get into the logs, not even with an error. The exporter doesn't get the token of the bot.
- **Messages about private repositories also go to Telegram**: titles, comments, names of files, commits. Use `EXCLUDE_REPOS` if they must stay on GitHub.
- Comments come to you as people wrote them, and Telegram makes links of the addresses in them. Open them with the same care as on GitHub.
- The volume keeps a log of the sent messages (`/data/logs/sent.jsonl`, 110 MB at most). If GitHub finds a secret, the message says only its type.
- Only the standard library of Python, so there are no packages that could be replaced by somebody.

<a id="en-remove"></a>
## 🧹 Update and remove

Update. Settings and data stay:

```sh
git pull && docker compose up -d --build
```

Remove together with the data:

```sh
docker compose --profile metrics down -v
```

<a id="en-problems"></a>
## ❓ Problems

- 📭 **No messages.** Run `send-test`. `HTTP 401` or `404` is a wrong bot token, `400` is a wrong chat ID. You must write to the bot first, bots can't start a chat.
- 🔕 **"… is off" in the log.** The token has no right for this part. Add it on GitHub, the token stays the same. The service tries again once a day, or restart it.
- 📦 **A push without the list of commits.** For a private repository the token needs Contents: read.
- 🐢 **The event is on GitHub, but there is no message.** GitHub sometimes shows events a few minutes late.
- 📉 **No views and clones on the dashboard.** The token needs Administration: read.
- 📅 **No weekly summary.** The start itself only sets the starting point, the first summary comes at the next `WEEKLY_AT`. `weekly-preview` shows what it would say now.

Found a bug? Open an [issue](https://github.com/play4cake/github-notify/issues), but remove tokens and private names from the logs.

<a id="en-license"></a>
## 📄 License

[MIT](LICENSE). The project is not connected with GitHub or Telegram.

<p align="right"><a href="#contents">⬆️ Contents</a></p>

---

<a id="russian"></a>

# 🔔 github-notify

Кто-то поставил звезду, открыл issue или прислал pull request, а письмо от GitHub потерялось? Этот сервис пишет вам в Telegram.

Раз в минуту он опрашивает GitHub API, поэтому вебхуки и открытые порты не нужны. Новые репозитории он подхватывает сам. Ещё есть экспортер для **Prometheus** и дашборд для **Grafana**, их можно не ставить.

| | |
|---|---|
| 🔔 **Сообщения** | звёзды, форки, issues, pull request, ревью, комментарии, push, релизы, CI, алерты безопасности, подписчики |
| 📅 **Сводка за неделю** | влитые PR, issues, звёзды, комментарии, CI, вклад и прогресс Pull Shark одним сообщением |
| 📊 **Метрики** | экспортер для Prometheus, дашборды Grafana на русском и английском, примеры правил алертов |
| 📦 **Работает как** | контейнер для Docker или Podman; Python без зависимостей, наружу портов не открывает |
| 🔑 **Нужны** | бот в Telegram и токен GitHub, который умеет только читать |

<p align="center"><img src="docs/example-ru.png" alt="Пример сообщений" width="70%"></p>

<a id="ru-what-it-tells"></a>
## ✨ О чём пишет

| Сообщение | О чём |
|---|---|
| ⭐ 💔 | новая звезда, звезду убрали |
| 🍴 | форк |
| 🐞 ✅ 🔁 | issue открыт, закрыт, открыт снова |
| 🔀 🟣 🚫 👀 | pull request открыт, влит, закрыт, готов к ревью |
| 💬 | комментарии к issue, pull request, коду и коммитам |
| ✅ 🔧 | ревью: одобрено, просят изменений |
| 📦 🌱 🏷 🗑 | push со списком коммитов, новая ветка, новый тег, удаление |
| 🚀 | релиз |
| ❌ ⏳ | CI упал, CI ждёт вашего подтверждения (pull request от нового автора) |
| 🔴 🔑 | алерт Dependabot, в репозитории найден секрет |
| 👤 👋 | новый подписчик, кто-то отписался |
| 🆕 🌍 👥 | новый репозиторий, он стал публичным, изменён доступ |
| 🕓 | строка под заголовком: GitHub показал событие с опозданием, и сколько времени прошло |
| 📊 | раз в неделю: сводка вашей недели на GitHub, см. ниже |

Ваши собственные действия приходят без звука, `github-actions[bot]` пропускается. И то и другое можно поменять. Если событий сразу много, придёт не больше 15 сообщений, последнее будет сводкой.

Первый запуск тихий: старые события только запоминаются. Если Telegram недоступен, сообщения ждут в очереди на диске.

<p align="center"><img src="docs/messages-events-ru.png" alt="Чат Telegram: новый issue с цитатой, push с тремя коммитами, звезда, которую GitHub показал через сутки, найденный в репозитории секрет, у каждого сообщения есть кнопка" width="75%"><br><sub>Новый issue, ваш собственный push без звука (🔕), запоздалая звезда, утёкший ключ. Данные вымышленные.</sub></p>

<p align="center"><img src="docs/how-it-works.png" alt="Как работает: github-notify раз в 60 секунд опрашивает GitHub API, делает карточки, держит их в очереди в SQLite и отправляет в Telegram или в необязательный шлюз; github-exporter отдаёт метрики для Prometheus и Grafana" width="100%"><br><sub>Схема (подписи на английском)</sub></p>

> GitHub отдаёт публичные события с задержкой, от секунд до нескольких минут. Реакций на комментарии в событиях API нет, поэтому о них сообщений не будет.

<a id="ru-weekly"></a>
## 📅 Сводка за неделю

Раз в неделю (`WEEKLY_AT`, по умолчанию воскресенье 12:00 по `WEEKLY_TZ`, по умолчанию UTC) приходит одно сообщение со звуком:

<p align="center"><img src="docs/weekly-ru.png" alt="Сообщение Telegram: сводка за неделю с влитыми PR, issues, звёздами, комментариями, push, CI, вкладом, итогами и прогрессом Pull Shark" width="70%"><br><sub>Сводка за неделю. Данные вымышленные.</sub></p>

<details><summary>То же текстом</summary>

```
📊 GitHub за неделю · 20.12–27.12

🟣 Влито ваших PR: 28 · открыто 30
📥 PR от других в ваши репозитории: 4
🐞 Issues: открыто 1 · закрыто 1
⭐ звёзды +2 · 🍴 форки 0 · 👥 подписчики +1
💬 Комментарии: 12 (от других 3)
⬆️ Push: 40 · 🏷 релизы 2
✅ CI: без падений
🟩 Вклад за неделю: 95 (коммиты 50 · PR 30 · issues 1 · ревью 0)
🔥 Активнее всего: tiny-server (21), weather-cli (14), dotfiles (9)

Всего: 🟣 влито PR 78 · ⭐ 12 · 👥 3 · 🟩 вклад за год 640
🦈 Pull Shark x3: 78/128 - ещё 50
                                   [ Профиль на GitHub ]
```

</details>

Откуда берутся числа:

- PR и issues: поиск GitHub, во всех репозиториях, не только ваших.
- Комментарии, push и релизы: события ваших репозиториев.
- Звёзды и подписчики: разница со снимком прошлой недели.
- Вклад: GraphQL, как в календаре профиля.

Чего GitHub не отдал, того в сообщении нет, нулём оно не показывается. Первый запуск только запоминает точку отсчёта. Если в момент сводки сервис стоял, она придёт при запуске, за весь пропущенный период. `WEEKLY_AT=off` выключает сводку.

Посмотреть сейчас: `docker compose run --rm github-notify weekly-preview` (или `weekly-preview 30` за 30 дней), ничего не отправляется.

<a id="ru-what-you-need"></a>
## 📦 Что нужно

- Docker с плагином compose или Podman 4.4+
- бот в Telegram и токен GitHub, как их сделать, написано ниже
- сервис следит за репозиториями вашего аккаунта. Репозитории организаций не поддерживаются

<a id="ru-make-a-bot"></a>
## 🤖 1. Сделать бота

1. Напишите `/newbot` боту [@BotFather](https://t.me/BotFather) и скопируйте токен.
2. Напишите что угодно своему новому боту или добавьте его в группу.
3. Откройте в браузере `https://api.telegram.org/bot<TOKEN>/getUpdates`. ID чата лежит в `chat.id`. У групп это отрицательное число.

<a id="ru-token"></a>
## 🔑 2. Сделать токен

Токену хватит прав на чтение. Не берите тот, с которым делаете push.

1. Откройте [новый fine-grained токен](https://github.com/settings/personal-access-tokens/new).
2. **Repository access**: All repositories.
3. **Permissions → Repositories**, везде **Read-only**:

| Право | Для чего |
|---|---|
| Metadata | добавится само |
| Issues, Pull requests | заголовки и текст в сообщениях |
| Actions | CI |
| Dependabot alerts, Secret scanning alerts | алерты безопасности |
| Contents | *по желанию:* коммиты при push в **приватный** репозиторий |
| Administration | *по желанию:* просмотры и клоны на дашборде. Право широкое, даже на чтение: не ставьте его, если трафик не нужен |

Если права не хватает, эта часть отключится сама, остальное будет работать.

Для сообщений об упоминаниях и просьбах о ревью в чужих репозиториях нужен classic-токен с правом `notifications`. Fine-grained токенам GitHub их не отдаёт.

<a id="ru-docker"></a>
## 🐳 3. Запустить с Docker

```sh
git clone https://github.com/play4cake/github-notify.git
cd github-notify
cp .env.example .env && chmod 600 .env
nano .env
```

В `.env` укажите логин, токен, бота, чат и язык сообщений: `UI_LANG=ru` или `UI_LANG=en`. Потом запустите сервис:

```sh
docker compose up -d --build
```

Через минуту бот напишет «github-notify запущен». Хотите сначала посмотреть на карточки? Эта команда покажет последние события ваших репозиториев и ничего не отправит:

```sh
docker compose run --rm github-notify dry-run
```

<p align="center"><img src="docs/terminal-start.svg" alt="Анимированный терминал: dry-run печатает карточку pull request, docker compose запускает сервис, журнал первого запуска" width="90%"><br><sub><code>dry-run</code>, потом первый запуск: старые события только запоминаются. Данные вымышленные. Статичный кадр: <a href="docs/terminal-start.png">terminal-start.png</a>.</sub></p>

**Готовый образ.** Каждый релиз публикуется и в GitHub Container Registry: `ghcr.io/play4cake/github-notify:<версия>` (и `:latest`). Входить в реестр не нужно. Чтобы не собирать образ, скачайте его (`docker pull ghcr.io/play4cake/github-notify:1.4.2` или `podman pull …`) и подставьте это имя вместо собранного локально `github-notify` в `compose.yaml` (`image:`, без `--build`) или в командах ниже.

**Подпись образа.** С версии 1.4.2 у каждого опубликованного образа есть подписанная аттестация сборки (SLSA). Она подтверждает, что образ собран процессом релиза этого репозитория из коммита с тегом. Проверка через GitHub CLI:

```sh
gh attestation verify oci://ghcr.io/play4cake/github-notify:1.4.2 --repo play4cake/github-notify
```

Команда сверяет дайджест образа с аттестацией.

<a id="ru-podman"></a>
## 🦭 Или с Podman

От root, контейнер станет службой systemd:

```sh
podman build -t localhost/github-notify .
install -m 600 .env.example /etc/github-notify.env
nano /etc/github-notify.env
install -m 644 deploy/quadlet/github-notify.container /etc/containers/systemd/
systemctl daemon-reload && systemctl start github-notify
```

<a id="ru-podman-compose"></a>
## 🦭 Или с Podman compose

Тот же `compose.yaml`. `podman compose` запускает docker-compose или podman-compose, смотря какой установлен. Для docker-compose сначала включите сокет Podman. От root:

```sh
systemctl enable --now podman.socket
```

Без root:

```sh
systemctl --user enable --now podman.socket
```

Заполните настройки, соберите образ и запустите сервис:

```sh
cp .env.example .env && chmod 600 .env
nano .env
podman build --format docker -t github-notify .
podman compose up -d
```

Образ собирает `podman build`, поэтому сборка не зависит от провайдера. `--format docker` сохраняет проверку здоровья из образа (в формате OCI её нет).

Запустить ещё и экспортер:

```sh
podman compose --profile metrics up -d
```

<a id="ru-docker-run"></a>
## 🐳 Или с Docker без compose

Соберите образ и сначала посмотрите на карточки, ничего не отправляется:

```sh
docker build -t github-notify .
docker run --rm --env-file .env github-notify dry-run
```

Запустите сервис:

```sh
docker volume create github-notify-data
docker run -d --name github-notify --restart unless-stopped --env-file .env \
  -v github-notify-data:/data -p 127.0.0.1:9886:8080 \
  --read-only --cap-drop ALL --security-opt no-new-privileges --memory 128m --pids-limit 64 \
  --log-opt max-size=2m --log-opt max-file=3 \
  github-notify
```

Метрики для Prometheus, по желанию. Тот же образ, токен бота он не видит:

```sh
docker run -d --name github-exporter --restart unless-stopped --env-file .env -e TG_BOT_TOKEN= -e TG_CHAT_ID= -e TV_TOKEN= \
  -p 127.0.0.1:9887:8080 \
  --read-only --cap-drop ALL --security-opt no-new-privileges --memory 128m --pids-limit 64 \
  --log-opt max-size=2m --log-opt max-file=3 \
  github-notify exporter
```

Проверка здоровья встроена в образ: через минуту `docker ps` покажет `healthy`.

<a id="ru-podman-run"></a>
## 🦭 Или с Podman без Quadlet

```sh
podman build -t localhost/github-notify .
podman run -d --name github-notify --restart unless-stopped --env-file .env \
  -v github-notify-data:/data -p 127.0.0.1:9886:8080 \
  --read-only --cap-drop ALL --security-opt no-new-privileges --memory 128m --pids-limit 64 \
  --health-cmd "python -m github_notify healthcheck" --health-interval 30s --health-timeout 10s \
  --health-retries 3 --health-start-period 60s \
  localhost/github-notify
podman run -d --name github-exporter --restart unless-stopped --env-file .env -e TG_BOT_TOKEN= -e TG_CHAT_ID= -e TV_TOKEN= \
  -p 127.0.0.1:9887:8080 \
  --read-only --cap-drop ALL --security-opt no-new-privileges --memory 128m --pids-limit 64 \
  --health-cmd "python -m github_notify healthcheck" --health-interval 30s --health-timeout 10s \
  --health-retries 3 --health-start-period 60s \
  localhost/github-notify exporter
```

Podman собирает образы в формате OCI, где нет проверки здоровья, поэтому она задана здесь. Сам по себе `--restart` перезагрузку хоста не переживает: для этого есть Quadlet выше или служба `podman-restart.service`.

<a id="ru-dashboard"></a>
## 📊 Дашборд для Grafana

Звёзды, форки, трафик, CI, релизы и алерты безопасности всех ваших репозиториев. GitHub хранит просмотры и клоны только 14 дней, а Prometheus столько, сколько вы захотите.

Ряд «Активность и достижения» показывает ваши влитые и все pull request'ы, issues и вклад за год по всему GitHub (`github_user_pull_requests`, `github_user_issues_opened`, `github_user_contributions_year`) и прогресс достижения Pull Shark (`github_user_achievement_tier`, `github_user_achievement_next`). Экспортер считает их раз в 30 минут; для вклада нужен токен, без него работает только поиск.

<p align="center"><img src="docs/dashboard-ru.png" alt="Дашборд с репозиториями GitHub" width="100%"></p>

> Репозитории на картинке выдуманы. То же демо на вашем компьютере: `docker compose -f demo/compose.yaml up -d`, потом откройте <http://localhost:3000>. Первый запуск занимает минуту-две.

1. Запустите экспортер: `docker compose --profile metrics up -d --build`. С Podman установите [github-exporter.container](deploy/quadlet/github-exporter.container) так же, как первый контейнер.
2. Добавьте задания из [scrape.yml](deploy/prometheus/scrape.yml) в `prometheus.yml`. Prometheus в контейнере? Подключите его к той же сети и укажите `github-exporter:8080` и `github-notify:8080`.
3. В Grafana: Dashboards → New → Import → [github-ru.json](dashboards/github-ru.json).

Правила алертов лежат в [alerts.yml](deploy/prometheus/alerts.yml), если они вам нужны: сервис не работает, сообщения застряли в очереди, часть экспортера не собиралась 3 часа, CI основной ветки красный 2 часа, лимит GitHub API меньше 300 запросов, в репозитории открыты алерты безопасности.

<a id="ru-settings"></a>
## ⚙️ Настройки

Они лежат в `.env`, с Podman в `/etc/github-notify.env`. После правки: `docker compose up -d` или `systemctl restart github-notify`.

| Настройка | По умолчанию | Что делает |
|---|---|---|
| `GITHUB_USER`, `GITHUB_TOKEN` | | за чьими репозиториями следить |
| `TG_BOT_TOKEN`, `TG_CHAT_ID` | | ваш бот и чат |
| `TG_THREAD_ID` | | тема в группе с темами |
| `HOST_LABEL` | | подпись под каждым сообщением |
| `UI_LANG` | `en` | `en` или `ru` |
| `OWN_ACTIVITY` | `quiet` | ваши действия: `quiet` без звука, `all` как у всех, `off` не писать |
| `IGNORE_ACTORS` | `github-actions[bot]` | о ком молчать, через запятую |
| `GITHUB_REPOS`, `EXCLUDE_REPOS` | все | только эти репозитории или все, кроме этих |
| `POLL_INTERVAL` | `60` | сколько секунд между опросами |
| `WATCH_CI`, `WATCH_ALERTS`, `WATCH_FOLLOWERS` | `1` | `0` отключает эту часть |
| `NOTIFY_CI_SUCCESS` | `0` | `1` = писать и об успешном CI |
| `MAX_PER_PASS` | `15` | если сообщений больше, лишние станут одной сводкой |
| `LATE_AFTER` | `1800` | если событие старше стольких секунд, в карточке будет строка 🕓 «Запоздало», `0` = выключить |
| `WEEKLY_AT` | `sun 12:00` | сводка за неделю: день (`mon`…`sun`) и время, `off` = не присылать |
| `WEEKLY_TZ` | `+00:00` | смещение от UTC для `WEEKLY_AT` и дат в сводке, например `+02:00` |
| `TV_URL`, `TV_TOKEN` | | необязательный шлюз алертов, см. ниже |
| `TV_FALLBACK_AFTER` | `600` | если шлюз не отвечает дольше стольких секунд, сообщение отправляет сам бот |
| `STARTUP_MESSAGE` | `1` | `0` = не писать о запуске |
| `LOG_LEVEL` | `INFO` | `DEBUG` показывает каждое событие |

**Необязательный шлюз алертов.** Если в Telegram пишут несколько ваших сервисов, они могут слать через один свой шлюз. Когда заданы `TV_URL` и `TV_TOKEN`, каждое сообщение уходит `POST {TV_URL}/v1/send` с заголовком `Authorization: Bearer {TV_TOKEN}` и JSON `{"service": "github-notify", "text": …, "level": "info" | "warn" | "crit", "silent": …, "ts": …, "reply_markup": …}`.

- Текст передаётся как Telegram HTML без подписи, подпись ставит сам шлюз.
- `level`: у алертов безопасности `crit`, у сводок и сообщения о запуске `info`, у остального `warn`.

Что значат ответы шлюза:

- `2xx`: сообщение отправлено.
- `400` или `413`: сообщение выбрасывается.
- `401` или `403` (ключ не принят): сообщение сразу отправляет бот.
- Нет ответа, `429` или `5xx`: сообщение ждёт в очереди, а через `TV_FALLBACK_AFTER` секунд его отправляет бот с пометкой «⚠️ мимо шлюза».

Со шлюзом бот не обязателен: без `TG_BOT_TOKEN` и `TG_CHAT_ID` сообщения ждут шлюз. Без `TV_*` всё отправляет бот.

<a id="ru-commands"></a>
## 🛠️ Команды

```sh
docker compose run --rm github-notify send-test
docker compose run --rm github-notify dry-run
docker compose run --rm github-notify weekly-preview
curl -s http://127.0.0.1:9886/status
docker compose logs -f github-notify
```

- `send-test`: отправить тестовое сообщение.
- `dry-run`: показать карточки в консоли, ничего не отправляется.
- `weekly-preview`: показать сводку за неделю в консоли, ничего не отправляется.
- `/status`: что работает и что отключено.
- `logs -f`: следить за логом.

С Podman: `podman exec github-notify python -m github_notify send-test`, `journalctl -u github-notify -f`.

<p align="center"><img src="docs/terminal-metrics.png" alt="Терминал: /status сервиса github-notify с одной выключенной частью и метрики одного репозитория из github-exporter" width="90%"><br><sub><code>/status</code> сервиса и часть метрик экспортера. Данные вымышленные.</sub></p>

<a id="ru-safety"></a>
## 🔒 Безопасность

- **Дайте токен только на чтение.** Тогда с украденным токеном никто ничего не изменит. Но прочитать с ним можно ваши репозитории, а с правом *Secret scanning alerts* ещё и секреты, которые GitHub в них нашёл. Не давайте это право, если такие сообщения не нужны.
- Контейнер работает от `nobody`, без capabilities, файловая система только для чтения. Писать он может только в свой том.
- Он слушает только `127.0.0.1`: статус и метрики для Prometheus.
- Токены не попадают в логи, даже вместе с ошибкой. Экспортер не получает токен бота.
- **Сообщения о приватных репозиториях тоже уходят в Telegram**: заголовки, комментарии, имена файлов, коммиты. Если им нельзя покидать GitHub, добавьте репозитории в `EXCLUDE_REPOS`.
- Комментарии приходят такими, какими их написали люди, и адреса в них Telegram превращает в ссылки. Открывайте их так же осторожно, как на GitHub.
- В томе лежит журнал отправленных сообщений (`/data/logs/sent.jsonl`, не больше 110 МБ). Если GitHub нашёл секрет, в сообщении будет только его тип.
- Только стандартная библиотека Python, поэтому нет пакетов, которые кто-то мог бы подменить.

<a id="ru-remove"></a>
## 🧹 Обновить и удалить

Обновить. Настройки и данные останутся:

```sh
git pull && docker compose up -d --build
```

Удалить вместе с данными:

```sh
docker compose --profile metrics down -v
```

<a id="ru-problems"></a>
## ❓ Если что-то не так

- 📭 **Нет сообщений.** Запустите `send-test`. `HTTP 401` или `404` это неверный токен бота, `400` неверный ID чата. Первым боту должны написать вы, сам он чат начать не может.
- 🔕 **В логе «… is off».** У токена нет права на эту часть. Добавьте его на GitHub, сам токен при этом не меняется. Сервис пробует снова раз в сутки, или перезапустите его.
- 📦 **Push без списка коммитов.** Для приватного репозитория токену нужно право Contents: read.
- 🐢 **На GitHub событие есть, а сообщения нет.** GitHub иногда отдаёт события на несколько минут позже.
- 📉 **На дашборде нет просмотров и клонов.** Токену нужно право Administration: read.
- 📅 **Нет сводки за неделю.** Запуск только задаёт точку отсчёта, первая сводка придёт в ближайшее `WEEKLY_AT`. `weekly-preview` покажет, что в ней было бы сейчас.

Нашли ошибку? Откройте [issue](https://github.com/play4cake/github-notify/issues), но уберите из логов токены и личные имена.

<a id="ru-license"></a>
## 📄 Лицензия

[MIT](LICENSE). Проект не связан с GitHub и Telegram.

<p align="right"><a href="#contents">⬆️ К содержанию</a></p>
