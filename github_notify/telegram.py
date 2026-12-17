"""Telegram Bot API: HTML, a button, a wait after 429, plain text when the markup is broken."""
from __future__ import annotations

import html
import http.client
import json
import re
import urllib.error
import urllib.request

LIMIT = 4096


class TgError(Exception):
    def __init__(self, msg: str, retry_after: int = 0, permanent: bool = False):
        super().__init__(msg)
        self.retry_after, self.permanent = retry_after, permanent


class Telegram:
    def __init__(self, base: str, token: str, chat: str, thread: str = "", timeout: int = 15):
        self.base, self.token, self.chat, self.thread, self.timeout = base.rstrip("/"), token, chat, thread, timeout

    def _call(self, payload: dict) -> None:
        # The token is a part of the URL. Python puts the URL into some errors, so only the type of the error goes out.
        try:
            req = urllib.request.Request(f"{self.base}/bot{self.token}/sendMessage", data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=self.timeout) as f:
                f.read()
        except urllib.error.HTTPError as e:
            try:
                body = json.loads(e.read() or b"{}")
            except (ValueError, OSError, http.client.HTTPException):
                body = {}
            finally:
                e.close()
            body = body if isinstance(body, dict) else {}
            if e.code == 429:
                wait = int((body.get("parameters") or {}).get("retry_after", 0) or 0)
                raise TgError("429, too many messages", retry_after=wait or 5) from None
            # a wrong token or chat, or the bot was removed: another try will not help
            raise TgError(f"HTTP {e.code}: {body.get('description', '')}", permanent=e.code in (400, 401, 403, 404)) from None
        except (OSError, ValueError, http.client.HTTPException) as e:
            raise TgError(f"network: {type(e).__name__}") from None

    def send(self, text: str, button: tuple[str, str] | None = None, silent: bool = False) -> None:
        payload = {"chat_id": self.chat, "text": text[:LIMIT], "parse_mode": "HTML",
                   "link_preview_options": {"is_disabled": True}, "disable_notification": silent}
        if self.thread:
            payload["message_thread_id"] = int(self.thread)
        if button:
            payload["reply_markup"] = {"inline_keyboard": [[{"text": button[0], "url": button[1]}]]}
        try:
            self._call(payload)
        except TgError as e:
            if not (e.permanent and "parse" in str(e).lower()):
                raise
            # a message without the look is better than no message
            payload["text"] = html.unescape(re.sub(r"<[^>]+>", "", text))[:LIMIT]
            payload.pop("parse_mode")
            self._call(payload)
