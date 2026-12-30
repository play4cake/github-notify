"""EN: A thin client of the GitHub REST API: ETag, Last-Modified, rate limits. No dependencies.
RU: Тонкий клиент GitHub REST API: ETag, Last-Modified, лимиты запросов. Без зависимостей.
"""
from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from . import __version__
from .stopping import network


# EN: other people write a part of the answers, and the container has little memory
# RU: часть ответов пишут чужие люди, а у контейнера мало памяти
MAX_BYTES = 8 << 20


class GHError(Exception):
    """EN: No network, or the answer makes no sense.
    RU: Нет сети, или ответ не имеет смысла.
    """


class TooBig(GHError):
    """EN: The answer is longer than MAX_BYTES.
    RU: Ответ длиннее MAX_BYTES.
    """


class RateLimited(GHError):
    def __init__(self, reset: float):
        super().__init__(f"the GitHub rate limit is used up until {time.strftime('%H:%M:%S', time.localtime(reset))}")
        self.reset = reset


@dataclass
class Resp:
    status: int
    data: object = None
    etag: str = ""
    last_modified: str = ""
    headers: dict = field(default_factory=dict)


class SameHost(urllib.request.HTTPRedirectHandler):
    """EN: Python sends the token along with a redirect to any address. Only redirects inside the same host are followed.
    RU: При перенаправлении Python отправляет токен на любой адрес. Переходим только по перенаправлениям внутри того же хоста.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if (old.scheme, old.netloc) != (new.scheme, new.netloc):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class GitHub:
    def __init__(self, base: str, token: str = "", timeout: int = 15):
        self.base, self.token, self.timeout = base.rstrip("/"), token, timeout
        self.remaining: int | None = None
        self.reset: float = 0
        self.poll_interval: int = 0
        self.requests = 0
        self.opener = urllib.request.build_opener(SameHost)

    def get(self, path: str, params: dict | None = None, etag: str = "", modified: str = "") -> Resp:
        return self._req("GET", path, params, etag, modified)

    def post(self, path: str, body: dict) -> Resp:
        """EN: Only for GraphQL (contributions). It reads, even though it is a POST.
        RU: Только для GraphQL (вклад). Это чтение, хотя и POST.
        """
        return self._req("POST", path, None, "", "", json.dumps(body).encode())

    def _req(self, method: str, path: str, params: dict | None, etag: str, modified: str, body: bytes | None = None) -> Resp:
        url = self.base + path + (("?" + urllib.parse.urlencode(params)) if params else "")
        h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
             "User-Agent": f"github-notify/{__version__}"}
        if body is not None:
            h["Content-Type"] = "application/json"
        if self.token:
            h["Authorization"] = "Bearer " + self.token
        if etag:
            h["If-None-Match"] = etag
        if modified:
            h["If-Modified-Since"] = modified
        self.requests += 1
        try:
            with network(), self.opener.open(urllib.request.Request(url, data=body, headers=h, method=method), timeout=self.timeout) as f:
                status, raw, hd = f.status, f.read(MAX_BYTES + 1), f.headers
        except urllib.error.HTTPError as e:
            try:
                # EN: a stop signal drops the wait (stopping.py)
                # RU: сигнал остановки прерывает ожидание (stopping.py)
                with network():
                    status, raw, hd = e.code, e.read(MAX_BYTES + 1), e.headers
            finally:
                e.close()
        except (OSError, http.client.HTTPException) as e:
            raise GHError(f"{path}: {e}") from None
        except ValueError as e:
            # EN: for example a line break in the token: the text of the error has the token
            # RU: например, перевод строки в токене: в тексте ошибки есть токен
            raise GHError(f"{path}: {type(e).__name__}, check GITHUB_TOKEN") from None
        self._limits(hd)
        if status in (403, 429):
            if self.remaining == 0:
                raise RateLimited(self.reset)
            # EN: the second limit: too many requests at once
            # RU: второй лимит: слишком много запросов сразу
            wait = str(hd.get("Retry-After") or "")
            if status == 429 or wait:
                raise RateLimited(time.time() + (int(wait) if wait.isdigit() else 60))
        if len(raw) > MAX_BYTES:
            raise TooBig(f"{path}: the answer is longer than {MAX_BYTES >> 20} MB")
        data = None
        if raw and status != 304:
            try:
                data = json.loads(raw)
            except ValueError:
                if status < 300:
                    raise GHError(f"{path}: the answer is not JSON") from None
        return Resp(status, data, hd.get("ETag", ""), hd.get("Last-Modified", ""), dict(hd.items()))

    def _limits(self, hd) -> None:
        try:
            # EN: search (30 a minute) and GraphQL have their own limits, they must not replace the main one (5000 an hour)
            # RU: у поиска (30 в минуту) и GraphQL свои лимиты, они не должны подменять основной (5000 в час)
            if hd.get("X-RateLimit-Resource", "core") not in ("core", ""):
                return
            if hd.get("X-RateLimit-Remaining") is not None:
                self.remaining = int(hd["X-RateLimit-Remaining"])
                self.reset = float(hd.get("X-RateLimit-Reset", 0))
            if hd.get("X-Poll-Interval"):
                self.poll_interval = int(hd["X-Poll-Interval"])
        except ValueError:
            pass

    def pages(self, path: str, params: dict | None = None, max_pages: int = 5) -> list:
        """EN: All pages of a list (up to max_pages). An error status becomes an exception.
        RU: Все страницы списка (до max_pages). Статус ошибки превращается в исключение.
        """
        out: list = []
        for page in range(1, max_pages + 1):
            r = self.get(path, {**(params or {}), "per_page": 100, "page": page})
            if r.status != 200 or not isinstance(r.data, list):
                raise GHError(f"{path}: HTTP {r.status}")
            out += r.data
            if len(r.data) < 100:
                break
        return out

    def search_count(self, q: str) -> int:
        """EN: How many issues or PRs the GitHub search finds (total_count), without the items.
        RU: Сколько issues или PR находит поиск GitHub (total_count), без самих записей.
        """
        r = self.get("/search/issues", {"q": q, "per_page": 1})
        if r.status != 200 or not isinstance(r.data, dict) or not isinstance(r.data.get("total_count"), int):
            raise GHError(f"search: HTTP {r.status}")
        return r.data["total_count"]

    def graphql(self, query: str, variables: dict | None = None) -> dict:
        """EN: GraphQL is only for the contributions (contributionsCollection). GitHub doesn't give it without a token.
        RU: GraphQL нужен только для вклада (contributionsCollection). Без токена GitHub его не отдаёт.
        """
        if not self.token:
            raise PermissionError("GraphQL needs a token")
        r = self.post("/graphql", {"query": query, "variables": variables or {}})
        if r.status in (401, 403):
            raise PermissionError(f"GraphQL: HTTP {r.status}")
        if r.status != 200 or not isinstance(r.data, dict) or r.data.get("errors") or not isinstance(r.data.get("data"), dict):
            raise GHError(f"GraphQL: HTTP {r.status}" + (" (errors in the answer)" if isinstance(r.data, dict) and r.data.get("errors") else ""))
        return r.data["data"]
