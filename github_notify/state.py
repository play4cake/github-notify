"""EN: What we have already seen, ETags and the queue of messages. SQLite, so it survives a restart.
RU: Что мы уже видели, ETag и очередь сообщений. SQLite, поэтому переживает перезапуск.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time

from .logsetup import log


class State:
    def __init__(self, path: str):
        self.lock = threading.RLock()
        try:
            self.db = self._open(path)
        except sqlite3.OperationalError:
            # EN: no rights or no space, the file itself may be good
            # RU: нет прав или места, сам файл может быть цел
            raise
        except sqlite3.DatabaseError as e:
            # EN: damaged: without this the container would restart forever
            # RU: повреждён: без этого контейнер перезапускался бы бесконечно
            log.warning("%s is damaged (%s). It is kept as %s.broken, starting with an empty one", path, e, path)
            for end in ("-wal", "-shm"):
                if os.path.exists(path + end):
                    os.remove(path + end)
            os.replace(path, path + ".broken")
            self.db = self._open(path)

    @staticmethod
    def _open(path: str) -> sqlite3.Connection:
        db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        try:
            bad = db.execute("PRAGMA quick_check").fetchone()[0]
            if bad != "ok":
                raise sqlite3.DatabaseError(bad)
            db.executescript("""
              PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;
              CREATE TABLE IF NOT EXISTS seen(k TEXT PRIMARY KEY, ts INTEGER NOT NULL);
              CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS outbox(
                id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, label TEXT, url TEXT,
                silent INTEGER NOT NULL DEFAULT 0, kind TEXT, created INTEGER NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT);
            """)
        except Exception:
            db.close()
            raise
        return db

    def seen(self, k: str) -> bool:
        with self.lock:
            return self.db.execute("SELECT 1 FROM seen WHERE k=?", (k,)).fetchone() is not None

    def mark(self, *keys: str) -> None:
        now = int(time.time())
        with self.lock:
            self.db.executemany("INSERT OR IGNORE INTO seen(k,ts) VALUES(?,?)", [(k, now) for k in keys])

    def get(self, k: str, default=None):
        with self.lock:
            r = self.db.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
        return json.loads(r[0]) if r else default

    def set(self, k: str, v) -> None:
        with self.lock:
            self.db.execute("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                            (k, json.dumps(v, ensure_ascii=False)))

    def enqueue(self, text: str, label: str | None, url: str | None, silent: bool, kind: str,
                mark: list[str] | None = None) -> None:
        """EN: The message and the mark "seen" in one transaction: nothing is lost, nothing comes twice.
        RU: Сообщение и отметка «уже видели» в одной транзакции: ничего не теряется и не приходит дважды.
        """
        now = int(time.time())
        with self.lock:
            self.db.execute("BEGIN")
            try:
                self.db.execute("INSERT INTO outbox(text,label,url,silent,kind,created) VALUES(?,?,?,?,?,?)",
                                (text, label, url, int(silent), kind, now))
                self.db.executemany("INSERT OR IGNORE INTO seen(k,ts) VALUES(?,?)", [(k, now) for k in mark or []])
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise

    def pending(self, limit: int = 100) -> list[tuple]:
        with self.lock:
            return self.db.execute("SELECT id,text,label,url,silent,kind,attempts,created FROM outbox "
                                   "ORDER BY id LIMIT ?", (limit,)).fetchall()

    def done(self, i: int) -> None:
        with self.lock:
            self.db.execute("DELETE FROM outbox WHERE id=?", (i,))

    def failed(self, i: int, err: str) -> None:
        with self.lock:
            self.db.execute("UPDATE outbox SET attempts=attempts+1,last_error=? WHERE id=?", (err[:200], i))

    def outbox_size(self) -> int:
        with self.lock:
            return self.db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]

    def prune(self, keep_days: int) -> int:
        """EN: Only marks of events get old, the API shows 30 days of them. An alert or a failed run can stay in the answers for years.
        RU: Устаревают только отметки событий, API показывает их за 30 дней. Алерт или неудачный запуск могут оставаться в ответах годами.
        """
        with self.lock:
            cur = self.db.execute("DELETE FROM seen WHERE k LIKE 'ev:%' AND ts<?", (int(time.time()) - keep_days * 86400,))
            self.db.execute("DELETE FROM outbox WHERE created<?", (int(time.time()) - 7 * 86400,))
            return cur.rowcount

    def close(self) -> None:
        with self.lock:
            self.db.close()
