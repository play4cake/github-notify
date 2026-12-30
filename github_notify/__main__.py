"""EN: Commands:
  run          watch GitHub and write to Telegram (the default)
  exporter     metrics of the repositories for Prometheus
  dry-run      print the latest events as cards: nothing is sent, nothing is written to the disk
  once         one pass and exit
  send-test    one test message to Telegram (through the alert gateway, if it is set)
  weekly-preview [DAYS]
               print the weekly summary (or of the last DAYS days): nothing is sent, nothing is written
  healthcheck  for the healthcheck of the container
  version
RU: Команды:
  run          следить за GitHub и писать в Telegram (по умолчанию)
  exporter     метрики репозиториев для Prometheus
  dry-run      показать последние события карточками: ничего не отправляется и не пишется на диск
  once         один проход и выход
  send-test    одно тестовое сообщение в Telegram (через шлюз алертов, если он задан)
  weekly-preview [ДНИ]
               показать сводку за неделю (или за последние ДНИ дней): ничего не отправляется и не пишется
  healthcheck  для healthcheck контейнера
  version
"""
from __future__ import annotations

import os
import re
import sys
import urllib.request

from . import __version__, exporter, render, server, stopping, texts
from .config import Config
from .ghapi import GHError, GitHub
from .logsetup import log, setup
from .service import Service
from .state import State
from .telegram import Telegram, TgError


def usage() -> str:
    """EN: The help (the docstring of this file) in one language: UI_LANG, otherwise the locale.
    RU: Справка (docstring этого файла) на одном языке: UI_LANG, иначе локаль.
    """
    en, ru = __doc__.removeprefix("EN: ").rstrip().split("\nRU: ")
    env = os.environ.get
    lang = env("UI_LANG") or env("LC_ALL") or env("LC_MESSAGES") or env("LANG") or ""
    return ru if lang.strip().lower().startswith("ru") else en


def healthcheck(cfg: Config) -> int:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{cfg.status_port}/health", timeout=5) as f:
            return 0 if f.status == 200 else 1
    except Exception:
        return 1


def plain(msg: render.Msg) -> str:
    text = re.sub(r"<[^>]+>", "", msg.text.replace("<blockquote>", "  | "))
    return f"{text}\n   [{msg.label}] {msg.url or ''}{'  (no sound)' if msg.silent else ''}\n" + "-" * 60


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "run"
    if cmd in ("-h", "--help", "help"):
        print(usage())
        return 0
    if cmd in ("version", "--version"):
        print(__version__)
        return 0
    if cmd not in ("run", "exporter", "dry-run", "once", "send-test", "healthcheck", "weekly-preview"):
        print(f"unknown command: {cmd}\n{usage()}", file=sys.stderr)
        return 2
    cfg = Config.from_env()
    if cmd == "healthcheck":
        return healthcheck(cfg)
    dry = cmd in ("dry-run", "weekly-preview")
    bad = cfg.problems(need_telegram=cmd not in ("dry-run", "exporter", "weekly-preview"))
    if bad:
        print("Settings: " + "; ".join(bad), file=sys.stderr)
        return 2
    texts.set_lang(cfg.ui_lang)
    # EN: the other commands write nothing to the disk
    # RU: остальные команды ничего не пишут на диск
    files = cmd in ("run", "once")
    setup(cfg.data_dir if files else "", cfg.log_max_mb, cfg.log_backups, cfg.journal_max_mb, cfg.journal_backups, cfg.log_level)
    gh = GitHub(cfg.github_api, cfg.github_token)

    if cmd == "exporter":
        exp = exporter.Exporter(cfg, gh)
        srv = exporter.serve(exp, cfg.status_bind, cfg.status_port)
        stopping.install(exp.stop)
        try:
            exp.run()
        except stopping.Stopping as e:
            log.info("stopped (%s while waiting for GitHub)", e)
        finally:
            srv.shutdown()
            srv.server_close()
        return 0

    tg = None if dry else Telegram(cfg.tg_api, cfg.tg_token, cfg.tg_chat, cfg.tg_thread, gateway_url=cfg.tv_url,
                                   gateway_token=cfg.tv_token, gateway_fallback=cfg.tv_fallback)
    if cmd == "send-test":
        # EN: no queue here: a gateway that does not answer is an error at once
        # RU: здесь нет очереди: если шлюз не отвечает, это сразу ошибка
        try:
            tg.send(render.test_message().text, None, True, level="info", footer=render.footer(cfg.host_label))
        except TgError as e:
            print(texts.t("test_not_sent", error=e), file=sys.stderr)
            return 1
        print(texts.t({"gateway": "test_sent_gateway", "fallback": "test_sent_fallback"}.get(tg.last_route, "test_sent")))
        return 0

    st = State(":memory:" if dry else f"{cfg.data_dir}/state.db")
    svc = Service(cfg, gh, st, tg, dry_run=dry)
    try:
        if cmd == "weekly-preview":
            days = max(1, int(argv[1])) if len(argv) > 1 and argv[1].isdigit() else 7
            print(plain(svc.weekly_preview(days)))
            print(f"requests to GitHub: {gh.requests}; left in this hour: {gh.remaining}")
        elif dry:
            svc.pass_once()
            for m in svc.printed:
                print(plain(m))
            print(f"cards: {len(svc.printed)}; requests to GitHub: {gh.requests}; left in this hour: {gh.remaining}")
        elif cmd == "once":
            svc.pass_once()
        else:
            srv = server.start(svc, cfg.status_bind, cfg.status_port)
            stopping.install(svc.stop)
            try:
                svc.run()
            except stopping.Stopping as e:
                log.info("stopped (%s while waiting for the network; what was not sent stays in the queue)", e)
            finally:
                srv.shutdown()
                srv.server_close()
    except GHError as e:
        # EN: without the list of repositories (or with no limit left) there is nothing to show: one line, not a traceback
        # RU: без списка репозиториев (или когда лимит исчерпан) показывать нечего: одна строка, а не traceback
        print(f"{cmd} failed: {e}", file=sys.stderr)
        print(f"requests to GitHub: {gh.requests}; left in this hour: {gh.remaining}", file=sys.stderr)
        return 1
    finally:
        st.close()
    return 0


def cli(argv: list[str]) -> int:
    """EN: Ctrl+C in a one-shot command (dry-run, weekly-preview, once): exit code 130 without a traceback.
    RU: Ctrl+C в разовой команде (dry-run, weekly-preview, once): код возврата 130 без traceback.
    """
    try:
        return main(argv)
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1:]))
