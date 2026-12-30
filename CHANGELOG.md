# Changelog

## Unreleased

- README: a short overview, new pictures (chats, the weekly summary, terminals, a diagram) and one row of badges.
- README: the English and Russian parts now say the same, explanations moved out of the code blocks; documentation only.

## 1.4.2

- Published images carry a signed build provenance attestation; the README shows how to check it.
- Invisible characters are removed from texts with a translate table instead of a regular expression (same result).

## 1.4.1

- **A quick stop.** `docker stop` (SIGTERM) or Ctrl+C now ends `run` and `exporter` in about a second with exit code 0, even while a request to GitHub, Telegram or the gateway is waiting for an answer. Before, the stop flag was seen only between repositories, so a stop during a request could outlast the stop timeout and end with SIGKILL. A dropped request breaks nothing: the state is written only after an answer, and a message that was not sent stays in the queue.
- **`weekly-preview` without a traceback.** When the GitHub search does not answer (it has its own limit of 30 requests a minute), only the line "PRs merged" is left out of the summary. When GitHub does not give the list of repositories, the command prints one line with the reason and exits with code 1. The scheduled weekly summary gets the same fix: a failed search no longer delays the whole summary. `dry-run` and `once` with no limit left print one line and exit with 1; Ctrl+C in these commands exits with 130.

## 1.4.0

Everything since 1.0.1.

### Telegram

- **Weekly summary.** Once a week (`WEEKLY_AT`, default `sun 12:00`; `WEEKLY_TZ`, default `+00:00`; `off` turns it off) one message with sound: your merged and opened PRs, PRs from other people, issues, stars, forks and followers of the week, comments and reviews, pushes and releases, failed CI runs, contributions of the week, the most active repositories, totals and the progress of the Pull Shark achievement. It is never squeezed into a digest and never comes twice after a restart; a summary missed while the service was stopped comes at the start. The first start only remembers the starting point, and the first summary covers the whole week from the previous slot, not only the hours since the start. Parts that GitHub did not give are left out, not shown as zeros. Preview: `python -m github_notify weekly-preview [DAYS]`.
- **Optional alert gateway.** With `TV_URL` and `TV_TOKEN` messages go to `POST {TV_URL}/v1/send` with a Bearer key: the text without the own signature, the button as `reply_markup`, `silent`, the time it was queued (`ts`) and a level (`crit` for security alerts, `info` for summaries and the start, `warn` for the rest). Answers: `2xx` sent; `400`/`413` the message is dropped; `401`/`403` the bot sends it at once; network errors, `429` and `5xx` keep it in the queue, and after `TV_FALLBACK_AFTER` seconds (default 600) the bot sends it with a "bypassed the gateway" note. With a gateway the own bot is optional. Without `TV_*` nothing changes.
- `send-test` goes through the gateway when it is set and says which way the message went.
- Counters `sent_gateway`, `sent_direct`, `sent_fallback` in `github_notify_events_total`.
- `__version__` is in step with the release tag again (it said 1.0.0 in 1.0.1).

### Exporter and dashboard

- New part `activity`, every 30 minutes: `github_user_pull_requests{state="merged"|"all"}` and `github_user_issues_opened` (GitHub search, all repositories), `github_user_contributions_year` and `github_user_contributions_year_kind{kind}` (GraphQL, like the calendar of the profile), `github_user_achievement_tier` and `github_user_achievement_next{achievement="pull_shark"}`. Without GraphQL (no token) only the search numbers.
- The search (30 requests a minute) and GraphQL have their own rate limits; they no longer replace `github_api_rate_remaining`.
- Dashboard: a new row "Activity and achievements" (merged and all PRs, issues, contributions in a year, the Pull Shark tier, how many PRs to the next one, progress, graphs of PRs and of contributions by kind) and a graph "How messages went" (by the bot, through the gateway, bypassing it, late events).
- Prometheus alert rules: a part of the exporter was not collected for 3 hours, CI of the main branch has been red for 2 hours, fewer than 300 requests to the GitHub API left.

## 1.0.1

- **"Late" line.** An event that GitHub put into the API more than `LATE_AFTER` seconds after it happened (default 1800, `0` = off) gets a 🕓 line under the title with how long ago it happened. Counter `events_late` in `/metrics`.
- The image of every release is published to `ghcr.io/play4cake/github-notify`; the base image is `python:3.15-alpine`; Dependabot keeps the actions and the base image up to date; `SECURITY.md`; README: `docker run`, `podman run` and `podman compose`.

## 1.0.0

The first public release: messages about events, CI, security alerts, followers and personal notifications; Prometheus exporter; Grafana dashboard in English and Russian; Docker, Podman and Quadlet.
