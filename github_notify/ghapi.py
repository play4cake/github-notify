"""A thin client of the GitHub REST API: ETag, Last-Modified, rate limits. No dependencies."""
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


MAX_BYTES = 8 << 20       # other people write a part of the answers, and the container has little memory


class GHError(Exception):
    """No network, or the answer makes no sense."""


class TooBig(GHError):
    """The answer is longer than MAX_BYTES."""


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
    """Python sends the token along with a redirect to any address. Only redirects inside the same host are followed."""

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
        """Only for GraphQL (contributions). It reads, even though it is a POST."""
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
                with network():           # a stop signal drops the wait (stopping.py)
                    status, raw, hd = e.code, e.read(MAX_BYTES + 1), e.headers
            finally:
                e.close()
        except (OSError, http.client.HTTPException) as e:
            raise GHError(f"{path}: {e}") from None
        except ValueError as e:              # for example a line break in the token: the text of the error has the token
            raise GHError(f"{path}: {type(e).__name__}, check GITHUB_TOKEN") from None
        self._limits(hd)
        if status in (403, 429):
            if self.remaining == 0:
                raise RateLimited(self.reset)
            wait = str(hd.get("Retry-After") or "")           # the second limit: too many requests at once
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
            # search (30 a minute) and GraphQL have their own limits, they must not replace the main one (5000 an hour)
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
        """All pages of a list (up to max_pages). An error status becomes an exception."""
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
        """How many issues or PRs the GitHub search finds (total_count), without the items."""
        r = self.get("/search/issues", {"q": q, "per_page": 1})
        if r.status != 200 or not isinstance(r.data, dict) or not isinstance(r.data.get("total_count"), int):
            raise GHError(f"search: HTTP {r.status}")
        return r.data["total_count"]

    def graphql(self, query: str, variables: dict | None = None) -> dict:
        """GraphQL is only for the contributions (contributionsCollection). GitHub doesn't give it without a token."""
        if not self.token:
            raise PermissionError("GraphQL needs a token")
        r = self.post("/graphql", {"query": query, "variables": variables or {}})
        if r.status in (401, 403):
            raise PermissionError(f"GraphQL: HTTP {r.status}")
        if r.status != 200 or not isinstance(r.data, dict) or r.data.get("errors") or not isinstance(r.data.get("data"), dict):
            raise GHError(f"GraphQL: HTTP {r.status}" + (" (errors in the answer)" if isinstance(r.data, dict) and r.data.get("errors") else ""))
        return r.data["data"]
