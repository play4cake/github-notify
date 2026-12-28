"""Commands:
  run          watch GitHub and write to Telegram (the default)
  exporter     metrics of the repositories for Prometheus
  dry-run      print the latest events as cards: nothing is sent, nothing is written to the disk
  once         one pass and exit
  send-test    one test message to Telegram (through the alert gateway, if it is set)
  weekly-preview [DAYS]
               print the weekly summary (or of the last DAYS days): nothing is sent, nothing is written
  healthcheck  for the healthcheck of the container
  version"""
from __future__ import annotations

import re
import signal
import sys
import urllib.request

from . import __version__, exporter, render, server, texts
from .config import Config
from .ghapi import GitHub
from .logsetup import setup
from .service import Service
from .state import State
from .telegram import Telegram, TgError


def healthcheck(cfg: Config) -> int:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{cfg.status_port}/health", timeout=5) as f:
            return 0 if f.status == 200 else 1
    except Exception:
        return 1


def stop_on_signal(event) -> None:
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: event.set())


def plain(msg: render.Msg) -> str:
    text = re.sub(r"<[^>]+>", "", msg.text.replace("<blockquote>", "  | "))
    return f"{text}\n   [{msg.label}] {msg.url or ''}{'  (no sound)' if msg.silent else ''}\n" + "-" * 60


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "run"
    if cmd in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    if cmd in ("version", "--version"):
        print(__version__)
        return 0
    if cmd not in ("run", "exporter", "dry-run", "once", "send-test", "healthcheck", "weekly-preview"):
        print(f"unknown command: {cmd}\n{__doc__}", file=sys.stderr)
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
    files = cmd in ("run", "once")               # the other commands write nothing to the disk
    setup(cfg.data_dir if files else "", cfg.log_max_mb, cfg.log_backups, cfg.journal_max_mb, cfg.journal_backups, cfg.log_level)
    gh = GitHub(cfg.github_api, cfg.github_token)

    if cmd == "exporter":
        exp = exporter.Exporter(cfg, gh)
        srv = exporter.serve(exp, cfg.status_bind, cfg.status_port)
        stop_on_signal(exp.stop)
        try:
            exp.run()
        finally:
            srv.shutdown()
        return 0

    tg = None if dry else Telegram(cfg.tg_api, cfg.tg_token, cfg.tg_chat, cfg.tg_thread, gateway_url=cfg.tv_url,
                                   gateway_token=cfg.tv_token, gateway_fallback=cfg.tv_fallback)
    if cmd == "send-test":
        # no queue here: a gateway that does not answer is an error at once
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
            days = int(argv[1]) if len(argv) > 1 and argv[1].isdigit() else 7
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
            stop_on_signal(svc.stop)
            try:
                svc.run()
            finally:
                srv.shutdown()
    finally:
        st.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
