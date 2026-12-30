import importlib.util
import json
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError


def load_server_module():
    server_path = Path(__file__).resolve().parents[2] / "nour-ai-web" / "server.py"
    spec = importlib.util.spec_from_file_location("nour_server_test_module", server_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def request(base, token, method, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = Request(base + path, data=data, method=method,
                  headers={"X-Nour-Token": token, "Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=5) as response:
            return response.status, json.loads(response.read())
    except HTTPError as error:
        return error.code, json.loads(error.read())


def test_persistent_task_api_survives_server_module_reload(tmp_path, monkeypatch):
    monkeypatch.setenv("NOUR_HOME", str(tmp_path))
    module = load_server_module()
    server = ThreadingHTTPServer(("127.0.0.1", 0), module.H)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    module.HOSTS.add(f"127.0.0.1:{server.server_port}")
    token = module.TOKEN
    try:
        status, created = request(base, token, "POST", "/api/tasks", {"goal": "inspect screen"})
        assert status == 201
        task_id = created["task_id"]
        status, listed = request(base, token, "GET", "/api/tasks")
        assert status == 200
        assert any(item["task_id"] == task_id for item in listed["tasks"])
        status, events = request(base, token, "GET", f"/api/tasks/{task_id}/events")
        assert status == 200
        assert events["events"][0]["kind"] == "created"
        assert request(base, token, "POST", f"/api/tasks/{task_id}", {"action": "pause"})[0] == 200
        assert request(base, token, "POST", f"/api/tasks/{task_id}", {"action": "resume"})[0] == 200
        assert request(base, token, "POST", f"/api/tasks/{task_id}", {"action": "cancel"})[0] == 200
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    # A fresh server module instance reads the same SQLite file.
    module2 = load_server_module()
    assert module2.TASK_STORE.get(task_id).status == "cancelled"


def test_persistent_task_api_requires_token(tmp_path, monkeypatch):
    monkeypatch.setenv("NOUR_HOME", str(tmp_path))
    module = load_server_module()
    server = ThreadingHTTPServer(("127.0.0.1", 0), module.H)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        module.HOSTS.add(f"127.0.0.1:{server.server_port}")
        status, payload = request(base, "wrong-token", "POST", "/api/tasks", {"goal": "x"})
        assert status == 401
        assert payload["error"] == "bad token"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
