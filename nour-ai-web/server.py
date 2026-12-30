from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import URLError,HTTPError
import json
ROOT=Path(__file__).resolve().parent
class H(BaseHTTPRequestHandler):
 def log_message(self,*a): print("[NOUR]",*a)
 def send(self,code,data,kind):
  self.send_response(code);self.send_header("Content-Type",kind);self.send_header("Cache-Control","no-store");self.end_headers();self.wfile.write(data)
 def do_GET(self):
  if self.path.startswith("/api/v1/"): return self.proxy("GET")
  p=self.path.split("?",1)[0]
  if p=="/":p="/index.html"
  f=(ROOT/p.lstrip("/")).resolve()
  if ROOT not in f.parents or not f.is_file(): return self.send_error(404)
  kind={".html":"text/html; charset=utf-8",".css":"text/css; charset=utf-8",".js":"application/javascript; charset=utf-8"}.get(f.suffix,"application/octet-stream")
  self.send(200,f.read_bytes(),kind)
 def do_POST(self):
  if self.path.startswith("/api/v1/"): return self.proxy("POST")
  self.send_error(404)
 def proxy(self,method):
  path=self.path[5:]
  data=self.rfile.read(int(self.headers.get("Content-Length","0"))) if method=="POST" else None
  try:
   with urlopen(Request("http://127.0.0.1:8080/"+path,data=data,method=method,headers={"Content-Type":"application/json"}),timeout=180) as r:self.send(r.status,r.read(),r.headers.get("Content-Type","application/json"))
  except HTTPError as e:self.send(e.code,e.read(),"application/json")
  except (URLError,OSError,TimeoutError) as e:self.send(503,json.dumps({"error":{"message":str(e)}}).encode(),"application/json")
if __name__=="__main__":
 print("NOUR AI: http://127.0.0.1:8787",flush=True)
 ThreadingHTTPServer(("127.0.0.1",8787),H).serve_forever()
