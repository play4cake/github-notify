"""Telegram Bot API: HTML, a button, a wait after 429, plain text when the markup is broken.

An optional alert gateway (TV_URL, TV_TOKEN, TV_FALLBACK_AFTER) may stand in front of the bot: then a message goes
to POST {TV_URL}/v1/send with a Bearer key. The gateway signs messages itself, so the own footer is added only when
the bot sends directly. Answers of the gateway: 2xx = taken; 400/413 = a bad message, drop it; 401/403 = the key
is refused, send it to the bot at once; anything else (network, 429, 5xx) = the message waits in the queue, and
once it is older than TV_FALLBACK_AFTER seconds it goes to the bot with a "bypassed the gateway" note.
"""
from __future__ import annotations

import html
import http.client
import json
import re
import time
import urllib.error
import urllib.request

from .stopping import network
from .texts import plural, t

LIMIT = 4096


class TgError(Exception):
    def __init__(self, msg: str, retry_after: int = 0, permanent: bool = False, drop: bool = False):
        super().__init__(msg)
        # drop: the gateway said the message itself is bad (400/413), another try will not help
        self.retry_after, self.permanent, self.drop = retry_after, permanent, drop


class Telegram:
    def __init__(self, base: str, token: str, chat: str, thread: str = "", timeout: int = 15,
                 gateway_url: str = "", gateway_token: str = "", gateway_fallback: int = 600):
        self.base, self.token, self.chat, self.thread, self.timeout = base.rstrip("/"), token, chat, thread, timeout
        self.gateway_url, self.gateway_token, self.gateway_fallback = gateway_url.rstrip("/"), gateway_token, gateway_fallback
        self.last_route = ""                     # where the last message went: gateway | direct | fallback

    @property
    def direct_ok(self) -> bool:
        return bool(self.token and self.chat)

    @property
    def gateway_on(self) -> bool:
        return bool(self.gateway_url and self.gateway_token)

    def _gateway(self, body: dict) -> int:
        """POST to the gateway: the HTTP status, 0 = no answer. The key is in a header and never in an error."""
        req = urllib.request.Request(self.gateway_url + "/v1/send", json.dumps(body, ensure_ascii=False).encode(),
                                     {"Content-Type": "application/json", "Authorization": "Bearer " + self.gateway_token}, method="POST")
        try:
            with network(), urllib.request.urlopen(req, timeout=self.timeout) as f:   # a stop signal drops the wait
                f.read()
                return f.status
        except urllib.error.HTTPError as e:
            e.close()
            return e.code
        except (OSError, ValueError, http.client.HTTPException):
            return 0

    def _call(self, payload: dict) -> None:
        # The token is a part of the URL. Python puts the URL into some errors, so only the type of the error goes out.
        try:
            req = urllib.request.Request(f"{self.base}/bot{self.token}/sendMessage", data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json"})
            with network(), urllib.request.urlopen(req, timeout=self.timeout) as f:
                f.read()
        except urllib.error.HTTPError as e:
            try:
                with network():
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

    def send(self, text: str, button: tuple[str, str] | None = None, silent: bool = False,
             level: str = "warn", created: float | None = None, footer: str = "") -> None:
        """text is without the footer: the gateway signs by itself, footer is only for the bot.
        created = when the message got into the queue (for TV_FALLBACK_AFTER and the field ts of the gateway)."""
        self.last_route = "direct"
        if self.gateway_on:
            body = {"service": "github-notify", "text": text, "level": level, "silent": bool(silent)}
            if created:
                body["ts"] = float(created)
            if button:
                body["reply_markup"] = {"inline_keyboard": [[{"text": button[0], "url": button[1]}]]}
            code = self._gateway(body)
            if 200 <= code < 300:
                self.last_route = "gateway"
                return
            if code in (400, 413):
                raise TgError(f"the gateway refused the message: HTTP {code}", permanent=True, drop=True)
            if code not in (401, 403):
                age = time.time() - created if created else 0.0
                if age < self.gateway_fallback or not self.direct_ok:
                    raise TgError(f"the gateway does not answer (HTTP {code or 'no answer'})")
                footer += f"\n<i>⚠️ {t('bypassed', minutes=plural(int(age // 60), 'minute'))}</i>"
            elif not self.direct_ok:
                raise TgError(f"the gateway refused the key TV_TOKEN (HTTP {code}), and there is no bot to send directly", permanent=True)
            self.last_route = "fallback"
        self._direct(text + footer, button, silent)

    def _direct(self, text: str, button: tuple[str, str] | None, silent: bool) -> None:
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
