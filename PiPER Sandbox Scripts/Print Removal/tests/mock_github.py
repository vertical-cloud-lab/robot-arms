"""A stand-in for the few GitHub REST endpoints campaign_watch.py reads, with ETags and 304s, so
the stop signal can be tested without touching the real thread.

    srv = MockGitHub(repo="o/r", thread=119, comment=1000); srv.start()
    srv.add_reaction("someone")          # a thumbs-down on the motion comment
    srv.add_label("campaign-stop")
    srv.add_comment("someone", "hello")  # -> (id, time); age_s=60 back-dates it
    srv.edit_comment(cid, "new text")
    srv.fail = 500                       # every request fails with this status until reset
    srv.hang_s = 10                      # every request hangs this long (a dead network)
"""
import hashlib
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def gh_time(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


class MockGitHub:
    def __init__(self, repo="o/r", thread=119, comment=1000):
        self.repo, self.thread, self.comment = repo, thread, comment
        self.reactions, self.labels, self.comments = [], [], []
        self.requests = []            # (time, path, status)
        self.fail = None
        self.hang_s = 0.0
        self.next_id = 5000
        self.lock = threading.Lock()
        mock = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if mock.hang_s:
                    time.sleep(mock.hang_s)
                status, body = mock.route(self.path)
                if mock.fail:
                    status, body = mock.fail, {"message": "mock failure"}
                data = json.dumps(body).encode()
                etag = '"' + hashlib.sha256(data).hexdigest() + '"'
                if status == 200 and self.headers.get("If-None-Match") == etag:
                    status = 304
                with mock.lock:
                    mock.requests.append((time.time(), self.path, status))
                self.send_response(status)
                self.send_header("ETag", etag)
                self.send_header("X-RateLimit-Remaining", "4999")
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                if status != 304:
                    self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"

    def start(self):
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return self

    def stop(self):
        self.httpd.shutdown()

    def route(self, path):
        p = path.split("?")[0]
        base = f"/repos/{self.repo}"
        with self.lock:
            if p == f"{base}/issues/comments/{self.comment}/reactions":
                return 200, [r for r in self.reactions if r["content"] == "-1"]
            if p == f"{base}/issues/{self.thread}/labels":
                return 200, [{"name": n} for n in self.labels]
            if p == f"{base}/issues/{self.thread}/comments":
                return 200, [dict(c) for c in self.comments]
            m = re.fullmatch(f"{base}/issues/comments/(\\d+)", p)
            if m:
                for c in self.comments:
                    if c["id"] == int(m.group(1)):
                        return 200, dict(c)
                return 404, {"message": "Not Found"}
            m = re.fullmatch(f"{base}/collaborators/(.+)/permission", p)
            if m:
                return 200, {"permission": "write" if "writer" in m.group(1) else "read"}
        return 404, {"message": "Not Found"}

    def add_reaction(self, user, content="-1"):
        with self.lock:
            self.reactions.append({"id": len(self.reactions) + 1, "content": content,
                                   "user": {"login": user}, "created_at": gh_time(time.time())})
        return time.time()

    def add_label(self, name):
        with self.lock:
            self.labels.append(name)
        return time.time()

    def add_comment(self, user, body, age_s=0.0):
        with self.lock:
            self.next_id += 1
            created = gh_time(time.time() - age_s)
            c = {"id": self.next_id, "user": {"login": user}, "body": body,
                 "created_at": created, "updated_at": created,
                 "issue_url": f"https://api.github.com/repos/{self.repo}/issues/{self.thread}"}
            self.comments.append(c)
        return c["id"], time.time()

    def edit_comment(self, cid, body):
        with self.lock:
            for c in self.comments:
                if c["id"] == cid:
                    c["body"] = body
                    c["updated_at"] = gh_time(time.time())
        return time.time()
