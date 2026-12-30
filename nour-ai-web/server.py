"""Local NOUR AI web server.

Legacy interactive agent routes remain available. The /api/tasks routes expose
the durable SQLite queue for orchestration workers and survive server restarts.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from urllib.parse import urlsplit
import json
import os
import secrets
import sys
import threading

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nour_ai_core.task_store import TaskStore
from agent import Task

TOKEN = secrets.token_urlsafe(24)
LLM = os.environ.get("NOUR_LLM_URL", "http://127.0.0.1:8080")
HOSTS = {"127.0.0.1:8787", "localhost:8787"}
DATA_HOME = Path(os.environ.get("NOUR_HOME", Path.home() / "nour-ai")).expanduser()
DATA_HOME.mkdir(parents=True, exist_ok=True)
TASK_STORE = TaskStore(DATA_HOME / "tasks.sqlite3")
task = None
lock = threading.Lock()


class H(BaseHTTPRequestHandler):
    def log_message(self, *args):
        print("[NOUR]", *args)

    def send(self, code, data, kind):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        # Refuses other websites (Origin) and DNS rebinding (Host).
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in HOSTS and (
            origin is None or urlsplit(origin).netloc in HOSTS
        )

    def authorized(self):
        supplied = self.headers.get("X-Nour-Token", "")
        return secrets.compare_digest(supplied.encode(), TOKEN.encode())

    def reply(self, code, value):
        self.send(
            code,
            json.dumps(value, ensure_ascii=False).encode(),
            "application/json; charset=utf-8",
        )

    def body(self):
        raw_length = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_length)
        except ValueError:
            raise ValueError("invalid content length")
        if length < 0 or length > 1024 * 1024:
            raise ValueError("request body too large")
        raw = self.rfile.read(length)
        value = json.loads(raw or b"{}")
        if not isinstance(value, dict):
            raise ValueError("JSON body must be an object")
        return value

    def require_token(self):
        if not self.authorized():
            self.reply(401, {"error": "bad token"})
            return False
        return True

    def durable_tasks(self, method):
        if not self.require_token():
            return
        path = urlsplit(self.path).path
        parts = [part for part in path.split("/") if part]
        try:
            if method == "GET" and path == "/api/tasks":
                records = TASK_STORE.list(limit=100)
                return self.reply(200, {"tasks": [self.task_json(item) for item in records]})
            if method == "POST" and path == "/api/tasks":
                body = self.body()
                goal = str(body.get("goal", "")).strip()
                if not goal:
                    return self.reply(400, {"error": "empty goal"})
                maximum = body.get("max_attempts", 5)
                if isinstance(maximum, bool) or not isinstance(maximum, int):
                    return self.reply(400, {"error": "max_attempts must be an integer"})
                record = TASK_STORE.enqueue(goal, max_attempts=maximum)
                return self.reply(201, self.task_json(record))
            if len(parts) == 4 and parts[:2] == ["api", "tasks"] and parts[3] == "events" and method == "GET":
                task_id = parts[2]
                if TASK_STORE.get(task_id) is None:
                    return self.reply(404, {"error": "task not found"})
                return self.reply(200, {"events": TASK_STORE.events(task_id)})
            if len(parts) == 3 and parts[:2] == ["api", "tasks"]:
                task_id, operation = parts[2], None
                record = TASK_STORE.get(task_id)
                if record is None:
                    return self.reply(404, {"error": "task not found"})
                if method == "GET":
                    return self.reply(200, self.task_json(record))
                if method == "POST":
                    body = self.body()
                    operation = str(body.get("action", ""))
                    if operation == "cancel":
                        changed = TASK_STORE.cancel(task_id)
                    elif operation == "pause":
                        changed = TASK_STORE.pause(task_id)
                    elif operation == "resume":
                        changed = TASK_STORE.resume(task_id)
                    else:
                        return self.reply(400, {"error": "action must be cancel, pause or resume"})
                    updated = TASK_STORE.get(task_id)
                    return self.reply(200 if changed else 409, self.task_json(updated))
            return self.reply(404, {"error": "not found"})
        except (ValueError, TypeError) as error:
            return self.reply(400, {"error": str(error)})

    @staticmethod
    def task_json(record):
        if record is None:
            return {"error": "task not found"}
        return {
            "task_id": record.task_id,
            "goal": record.goal,
            "status": record.status,
            "attempt": record.attempt,
            "max_attempts": record.max_attempts,
            "checkpoint": record.checkpoint,
            "result": record.result,
            "error": record.error,
            "available_at": record.available_at,
        }

    def agent(self, method):
        global task
        if not self.require_token():
            return
        if method == "GET" and self.path == "/agent/state":
            return self.reply(200, task.state() if task else {"status": "idle"})
        if method != "POST":
            return self.reply(404, {"error": "not found"})
        try:
            body = self.body()
        except (ValueError, json.JSONDecodeError) as error:
            return self.reply(400, {"error": f"bad JSON: {error}"})
        with lock:
            if self.path == "/agent/start":
                goal = str(body.get("goal", "")).strip()
                if not goal:
                    return self.reply(400, {"error": "empty goal"})
                if task and task.status in ("running", "waiting"):
                    return self.reply(409, {"error": "a task is already running"})
                task = Task(goal)
                threading.Thread(target=task.run, daemon=True).start()
                return self.reply(200, task.state())
            if task and self.path == "/agent/decide":
                accepted = task.decide(body.get("id"), body.get("allow") is True)
                return self.reply(200 if accepted else 409, task.state())
            if task and self.path == "/agent/cancel":
                task.cancel()
                return self.reply(200, task.state())
        return self.reply(404, {"error": "not found"})

    def do_GET(self):
        if not self.local():
            return self.send_error(403)
        if self.path.startswith("/agent/"):
            return self.agent("GET")
        if urlsplit(self.path).path == "/api/tasks" or urlsplit(self.path).path.startswith("/api/tasks/"):
            return self.durable_tasks("GET")
        if self.path.startswith("/api/v1/"):
            return self.proxy("GET")
        path = urlsplit(self.path).path
        if path == "/":
            path = "/index.html"
        file_path = (ROOT / path.lstrip("/")).resolve()
        if ROOT not in file_path.parents or not file_path.is_file():
            return self.send_error(404)
        kind = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
        }.get(file_path.suffix, "application/octet-stream")
        self.send(200, file_path.read_bytes(), kind)

    def do_POST(self):
        if not self.local():
            return self.send_error(403)
        if self.path.startswith("/agent/"):
            return self.agent("POST")
        if urlsplit(self.path).path == "/api/tasks" or urlsplit(self.path).path.startswith("/api/tasks/"):
            return self.durable_tasks("POST")
        if self.path.startswith("/api/v1/"):
            return self.proxy("POST")
        return self.send_error(404)

    def proxy(self, method):
        path = self.path[4:]
        data = self.rfile.read(int(self.headers.get("Content-Length", "0"))) if method == "POST" else None
        try:
            with urlopen(
                Request(LLM + path, data=data, method=method,
                        headers={"Content-Type": "application/json"}),
                timeout=180,
            ) as response:
                self.send(response.status, response.read(),
                          response.headers.get("Content-Type", "application/json"))
        except HTTPError as error:
            self.send(error.code, error.read(), "application/json")
        except (URLError, OSError, TimeoutError) as error:
            self.send(503, json.dumps({"error": {"message": str(error)}}).encode(),
                      "application/json")


if __name__ == "__main__":
    print("NOUR AI (افتح هاد الرابط بالضبط): http://127.0.0.1:8787/#token=" + TOKEN, flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8787), H).serve_forever()
