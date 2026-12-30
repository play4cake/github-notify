#!/usr/bin/env bash
# EN: Builds the image and runs both services against a fake GitHub and a fake Telegram. Needs Docker, writes .env in this folder.
# RU: Собирает образ и запускает обе службы с поддельными GitHub и Telegram. Нужен Docker, пишет .env в эту папку.
set -euo pipefail
cd "$(dirname "$0")/.."
[ ! -e .env ] || { echo ".env exists, it would be lost"; exit 1; }
finish() {
  code=$?
  [ "$code" = 0 ] || { docker compose --profile metrics logs --tail 40; curl -s http://127.0.0.1:9887/metrics | grep -v '^#' | head -40; }
  docker compose --profile metrics down -v >/dev/null 2>&1 || true
  docker rm -f stand >/dev/null 2>&1 || true
  rm -f .env
  exit "$code"
}
trap finish EXIT

cat > .env <<'ENV'
GITHUB_USER=octocat
GITHUB_TOKEN=not-a-token
GITHUB_API_URL=http://stand:8001
TG_BOT_TOKEN=not-a-bot
TG_CHAT_ID=1
TG_API_URL=http://stand:8002
HOST_LABEL=my-host
POLL_INTERVAL=10
ENV
# EN: GitHub Actions sets them, and they are stronger than .env
# RU: их задаёт GitHub Actions, и они сильнее .env
unset GITHUB_API_URL GITHUB_TOKEN
docker compose --profile metrics build --quiet
docker compose --profile metrics create
docker run -d --name stand --network "$(docker inspect github-notify -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}')" \
  -p 127.0.0.1:8003:8003 -v "$PWD:/repo:ro" -w /repo -e PYTHONDONTWRITEBYTECODE=1 python:3.13-alpine python3 -m tests.stand >/dev/null
for _ in $(seq 30); do curl -fs http://127.0.0.1:8003 >/dev/null && break; sleep 1; done
docker compose --profile metrics up -d

for _ in $(seq 40); do
  texts="$(curl -fs http://127.0.0.1:8003 || true)"
  grep -q "PR merged" <<<"$texts" && break
  sleep 2
done
echo "$texts" | jq -r '.[]'
for part in "github-notify started" "New star" "1 commit" "Say hello" "PR merged" "Add a greeting" "🖥 my-host"; do
  grep -qF "$part" <<<"$texts" || { echo "FAIL: no message with: $part"; docker logs github-notify; exit 1; }
done
[ "$(jq length <<<"$texts")" = 4 ] || { echo "FAIL: 4 messages expected"; exit 1; }

curl -fs http://127.0.0.1:9886/metrics | grep -F 'github_notify_sent_total{kind="PushEvent"} 1'
curl -fs http://127.0.0.1:9887/metrics | grep -F 'github_repo_stars{repo="octocat/hello-world"} 42'
curl -fs http://127.0.0.1:9887/metrics | grep -F 'github_repo_pushed_timestamp_seconds{repo="octocat/hello-world"} 1767323045'
for c in github-notify github-exporter; do
  for _ in $(seq 40); do [ "$(docker inspect -f '{{.State.Health.Status}}' "$c")" = healthy ] && break; sleep 2; done
  [ "$(docker inspect -f '{{.State.Health.Status}}' "$c")" = healthy ] || { echo "FAIL: $c is not healthy"; docker logs "$c"; exit 1; }
done
! docker exec github-exporter env | grep -E '^TG_' || { echo "FAIL: the exporter has the token of the bot"; exit 1; }
! docker compose --profile metrics logs | grep -E 'not-a-(token|bot)' || { echo "FAIL: a token in the logs"; exit 1; }

# EN: a restart sends nothing twice; a stop is quick (no SIGKILL after the 10 s timeout) and clean (exit code 0)
# RU: перезапуск ничего не отправляет дважды; остановка быстрая (без SIGKILL после таймаута 10 с) и чистая (код возврата 0)
for c in github-notify github-exporter; do
  start=$(date +%s); docker compose --profile metrics stop "$c"; took=$(($(date +%s) - start))
  [ "$took" -lt 5 ] || { echo "FAIL: the stop of $c took $took s"; exit 1; }
  [ "$(docker inspect -f '{{.State.ExitCode}}' "$c")" = 0 ] || { echo "FAIL: $c stopped with code $(docker inspect -f '{{.State.ExitCode}}' "$c")"; exit 1; }
done
docker compose start github-notify; sleep 15
[ "$(curl -fs http://127.0.0.1:8003 | jq '[.[] | select(contains("New star"))] | length')" = 1 ] || { echo "FAIL: a message came twice"; exit 1; }
echo OK
