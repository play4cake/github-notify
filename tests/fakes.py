"""EN: Fake GitHub and Telegram on localhost. The tests never go to the internet.
RU: Поддельные GitHub и Telegram на localhost. Тесты никогда не выходят в интернет.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Fake:
    def __init__(self, handler_cls, bind="127.0.0.1", port=0):
        self.srv = ThreadingHTTPServer((bind, port), handler_cls)
        self.srv.fake = self
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=lambda: self.srv.serve_forever(poll_interval=0.01), daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class GHHandler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        f = self.server.fake
        path = self.path.split("?")[0]
        f.calls.append((path, dict(self.headers)))
        f.queries.append(self.path)
        route = f.routes.get(path)
        if route is None:
            code, body, hd = 404, {"message": "Not Found"}, {}
        else:
            code, body, hd = route() if callable(route) else route
        if code == 200 and f.etags.get(path) and self.headers.get("If-None-Match") == f.etags[path]:
            code, body = 304, None
        raw = b"" if body is None else json.dumps(body).encode()
        self.send_response(code)
        if f.etags.get(path):
            self.send_header("ETag", f.etags[path])
        self.send_header("X-RateLimit-Remaining", str(f.remaining))
        self.send_header("X-RateLimit-Reset", "0")
        for k, v in hd.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):                             # GraphQL · запрос GraphQL
        f = self.server.fake
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        f.posts.append((self.path, body))
        route = f.routes.get(self.path)
        code, resp, hd = (route(body) if callable(route) else route) if route else (404, {"message": "Not Found"}, {})
        raw = json.dumps(resp).encode()
        self.send_response(code)
        self.send_header("X-RateLimit-Resource", "graphql")
        self.send_header("X-RateLimit-Remaining", "4000")
        for k, v in hd.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class FakeGH(Fake):
    def __init__(self, *where):
        self.routes, self.etags, self.calls, self.queries, self.remaining = {}, {}, [], [], 4999
        self.posts = []
        super().__init__(GHHandler, *where)


class TGHandler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_POST(self):
        f = self.server.fake
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        f.requests.append((self.path, body))
        f.headers.append(dict(self.headers))       # the gateway: the header Authorization · шлюз: заголовок Authorization
        code, resp = f.script.pop(0) if f.script else (200, {"ok": True})
        raw = json.dumps(resp).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class FakeTG(Fake):
    def __init__(self, *where):
        # EN: script: answers to give, (code, json)
        # RU: script: ответы, которые отдавать, (код, json)
        self.requests, self.script = [], []
        self.headers = []
        super().__init__(TGHandler, *where)

    @property
    def texts(self):
        return [b["text"] for _, b in self.requests]
