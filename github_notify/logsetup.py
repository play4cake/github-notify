"""EN: Logs with rotation: github-notify.log for the work and sent.jsonl for the messages that were sent.
   The same lines go to stdout, for `docker logs` and journald.
RU: Журналы с ротацией: github-notify.log о работе и sent.jsonl об отправленных сообщениях.
   Те же строки идут в stdout, для `docker logs` и journald.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import os
import sys
import time

log = logging.getLogger("github-notify")
sent = logging.getLogger("github-notify.sent")


def setup(data_dir: str, log_mb: int, log_backups: int, journal_mb: int, journal_backups: int, level: str = "INFO") -> None:
    for lg in (log, sent):
        lg.handlers.clear()
    log.setLevel(getattr(logging, level, logging.INFO))
    sent.setLevel(logging.INFO)
    sent.propagate = False
    out = logging.StreamHandler(sys.stdout)
    # EN: Docker and journald add the time
    # RU: время добавляют Docker и journald
    out.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    log.addHandler(out)
    if not data_dir:
        return
    try:
        d = os.path.join(data_dir, "logs")
        os.makedirs(d, exist_ok=True)
        fh = logging.handlers.RotatingFileHandler(os.path.join(d, "github-notify.log"),
                                                  maxBytes=log_mb << 20, backupCount=log_backups, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(fh)
        jh = logging.handlers.RotatingFileHandler(os.path.join(d, "sent.jsonl"),
                                                  maxBytes=journal_mb << 20, backupCount=journal_backups, encoding="utf-8")
        jh.setFormatter(logging.Formatter("%(message)s"))
        sent.addHandler(jh)
    except OSError as e:
        log.warning("no log files (%s), stdout only", e)


def journal(kind: str, text: str, url: str | None, silent: bool) -> None:
    sent.info(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "kind": kind, "silent": silent,
                          "url": url, "text": text}, ensure_ascii=False))
