from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import URLError,HTTPError
import json,os,secrets,threading
from agent import Task
ROOT=Path(__file__).resolve().parent
TOKEN=secrets.token_urlsafe(24)
LLM=os.environ.get("NOUR_LLM_URL","http://127.0.0.1:8080")
HOSTS={"127.0.0.1:8787","localhost:8787"}
task=None
lock=threading.Lock()
class H(BaseHTTPRequestHandler):
 def log_message(self,*a): print("[NOUR]",*a)
 def send(self,code,data,kind):
  self.send_response(code);self.send_header("Content-Type",kind);self.send_header("Cache-Control","no-store");self.end_headers();self.wfile.write(data)
 def local(self):
  # Refuses other websites (Origin) and DNS rebinding (Host).
  origin=self.headers.get("Origin")
  return self.headers.get("Host") in HOSTS and (origin is None or origin.split("//")[-1] in HOSTS)
 def reply(self,code,value):
  self.send(code,json.dumps(value,ensure_ascii=False).encode(),"application/json; charset=utf-8")
 def agent(self,method):
  global task
  if not secrets.compare_digest(self.headers.get("X-Nour-Token","").encode(),TOKEN.encode()): return self.reply(401,{"error":"bad token"})
  if method=="GET" and self.path=="/agent/state": return self.reply(200,task.state() if task else {"status":"idle"})
  if method!="POST": return self.reply(404,{"error":"not found"})
  try: body=json.loads(self.rfile.read(int(self.headers.get("Content-Length","0"))) or b"{}")
  except ValueError: return self.reply(400,{"error":"bad JSON"})
  with lock:
   if self.path=="/agent/start":
    goal=str(body.get("goal","")).strip()
    if not goal: return self.reply(400,{"error":"empty goal"})
    if task and task.status in ("running","waiting"): return self.reply(409,{"error":"a task is already running"})
    task=Task(goal);threading.Thread(target=task.run,daemon=True).start()
    return self.reply(200,task.state())
   if task and self.path=="/agent/decide": return self.reply(200 if task.decide(body.get("id"),body.get("allow") is True) else 409,task.state())
   if task and self.path=="/agent/cancel":
    task.cancel();return self.reply(200,task.state())
  self.reply(404,{"error":"not found"})
 def do_GET(self):
  if not self.local(): return self.send_error(403)
  if self.path.startswith("/agent/"): return self.agent("GET")
  if self.path.startswith("/api/v1/"): return self.proxy("GET")
  p=self.path.split("?",1)[0]
  if p=="/":p="/index.html"
  f=(ROOT/p.lstrip("/")).resolve()
  if ROOT not in f.parents or not f.is_file(): return self.send_error(404)
  kind={".html":"text/html; charset=utf-8",".css":"text/css; charset=utf-8",".js":"application/javascript; charset=utf-8"}.get(f.suffix,"application/octet-stream")
  self.send(200,f.read_bytes(),kind)
 def do_POST(self):
  if not self.local(): return self.send_error(403)
  if self.path.startswith("/agent/"): return self.agent("POST")
  if self.path.startswith("/api/v1/"): return self.proxy("POST")
  self.send_error(404)
 def proxy(self,method):
  path=self.path[4:]
  data=self.rfile.read(int(self.headers.get("Content-Length","0"))) if method=="POST" else None
  try:
   with urlopen(Request(LLM+path,data=data,method=method,headers={"Content-Type":"application/json"}),timeout=180) as r:self.send(r.status,r.read(),r.headers.get("Content-Type","application/json"))
  except HTTPError as e:self.send(e.code,e.read(),"application/json")
  except (URLError,OSError,TimeoutError) as e:self.send(503,json.dumps({"error":{"message":str(e)}}).encode(),"application/json")
if __name__=="__main__":
 print("NOUR AI (افتح هاد الرابط بالضبط): http://127.0.0.1:8787/#token="+TOKEN,flush=True)
 ThreadingHTTPServer(("127.0.0.1",8787),H).serve_forever()
