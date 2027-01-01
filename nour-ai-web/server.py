"""Local NOUR AI web server.

Legacy interactive agent routes remain available. The /api/tasks routes expose
the durable SQLite queue for orchestration workers and survive server restarts.
"""

import json
import os
import secrets
import signal
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent
if str(REPO_ROOT) not in sys.path:
	sys.path.insert(0, str(REPO_ROOT))
if str(ROOT) not in sys.path:
	sys.path.insert(0, str(ROOT))

import stt
from agent import Task, check_model_url, close_browser

from nour_ai_core import locker
from nour_ai_core.task_store import TaskStore
from nour_ai_core.vault import load_vault
from nour_ai_core.worker import NonRetryableTaskError, Worker

TOKEN = secrets.token_urlsafe(24)
LLM = check_model_url(os.environ.get('NOUR_LLM_URL', 'http://127.0.0.1:8080'))
HOSTS = {'127.0.0.1:8787', 'localhost:8787'}
DATA_HOME = Path(os.environ.get('NOUR_HOME', Path.home() / 'nour-ai')).expanduser()
DATA_HOME.mkdir(parents=True, exist_ok=True)
VAULT = load_vault(DATA_HOME)
if VAULT is None:
	print('WARNING: the "cryptography" package is missing, so tasks, memory and logs are stored unencrypted.', flush=True)
TASK_STORE = TaskStore(DATA_HOME / 'tasks.sqlite3', vault=VAULT)
task = None  # the agent currently executing
task_id = None
lock = threading.Lock()


def run_task(record, checkpoint, save):
	"""Worker handler: every task, interactive or queued, runs through the same agent."""
	global task, task_id

	def stopped():
		current = TASK_STORE.get(record.task_id)
		return current.status != 'running'

	team = os.environ.get('NOUR_TEAM', '1') == '1'
	agent = Task(record.goal, checkpoint=checkpoint, save=save, stopped=stopped, team=team, vault=VAULT)
	task, task_id = agent, record.task_id
	agent.run()
	if agent.status != 'done':
		raise NonRetryableTaskError(agent.answer or agent.status)
	return agent.answer


def agent_state():
	"""State of the newest task, in the shape the web page expects."""
	records = TASK_STORE.list(limit=1000)
	active = [r for r in records if r.status in ('running', 'queued')]
	record = active[0] if active else (TASK_STORE.get(task_id) if task_id else None)
	if record is None:
		return {'status': 'idle'}
	live = task if task_id == record.task_id else None
	state = live.state() if live else {'goal': record.goal, 'pending': None, 'steps': record.checkpoint.get('steps', [])}
	if record.status in ('running', 'queued'):
		state['status'] = 'waiting' if state['pending'] else 'running'
	else:
		state.update(status=record.status, answer=record.result or record.error or '', pending=None)
	return state


def agent_command(name, body):
	"""What the web page and a paired phone may ask the agent; returns (HTTP status, reply)."""
	if name == 'state':
		return 200, agent_state()
	with lock:
		if name == 'start':
			goal = str(body.get('goal', '')).strip()
			if not goal:
				return 400, {'error': 'empty goal'}
			if TASK_STORE.list(statuses=('queued', 'running')):
				return 409, {'error': 'a task is already running'}
			TASK_STORE.enqueue(goal)
			return 200, agent_state()
		if task and name == 'decide':
			accepted = task.decide(body.get('id'), body.get('allow') is True)
			return (200 if accepted else 409), agent_state()
		if name == 'cancel':
			for record in TASK_STORE.list(statuses=('queued', 'running'), limit=1000):
				TASK_STORE.cancel(record.task_id)
			if task:
				task.cancel()
			return 200, agent_state()
	return 404, {'error': 'not found'}


SHUTDOWN = threading.Event()


def start_worker():
	worker = Worker(TASK_STORE, run_task, worker_id='local-' + secrets.token_hex(4), idle_sleep=0.3, max_idle_sleep=1.0)

	def work():
		try:
			worker.run_forever()
		finally:
			close_browser()

	thread = threading.Thread(target=work, daemon=True)
	thread.start()
	return worker, thread


def locking():
	return VAULT is not None and os.environ.get('NOUR_LOCK', '1') == '1'


def unlock_folders():
	# Also with NOUR_LOCK=0: folders locked by an earlier run must not look empty.
	for name in locker.FOLDERS:
		locker.unlock(DATA_HOME, name, VAULT)


def lock_folders(worker, thread):
	"""Stop the agent, close its browser, then encrypt the folders. An interrupted task resumes next time."""
	worker.stop()
	if task and task.status in ('running', 'waiting'):
		task.cancel()
	thread.join(20)
	if not locking():
		return
	if thread.is_alive():
		print('الوكيل مازال خدام، الملفات ما تشفراتش. غادي تتشفر فالإغلاق الجاي.', flush=True)
		return
	for name in locker.FOLDERS:
		try:
			if locker.lock(DATA_HOME, name, VAULT):
				print('تشفر:', name, flush=True)
		except (OSError, ValueError) as error:
			print(f'تعذر تشفير {name}، الملفات باقية كيف كانت: {error}', flush=True)


def on_close(stop, finished):
	"""Ctrl+C, a kill signal and (on Windows) closing the window all end through the same locking path."""
	signal.signal(signal.SIGTERM, lambda *_: stop())
	if sys.platform == 'win32':
		import ctypes

		kind = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)

		def handler(event):
			if event not in (2, 5, 6):  # close, logoff, shutdown
				return 0
			stop()
			finished.wait(25)  # Windows ends the process when this returns, and after a few seconds anyway
			return 1

		on_close.handler = kind(handler)  # keep it alive
		ctypes.windll.kernel32.SetConsoleCtrlHandler(on_close.handler, 1)


class H(BaseHTTPRequestHandler):
	def log_message(self, *args):
		print('[NOUR]', *args)

	def send(self, code, data, kind):
		self.send_response(code)
		self.send_header('Content-Type', kind)
		self.send_header('Cache-Control', 'no-store')
		self.send_header('X-Content-Type-Options', 'nosniff')
		self.end_headers()
		self.wfile.write(data)

	def local(self):
		# Refuses other websites (Origin) and DNS rebinding (Host).
		origin = self.headers.get('Origin')
		return self.headers.get('Host') in HOSTS and (origin is None or urlsplit(origin).netloc in HOSTS)

	def authorized(self):
		supplied = self.headers.get('X-Nour-Token', '')
		return secrets.compare_digest(supplied.encode(), TOKEN.encode())

	def reply(self, code, value):
		self.send(
			code,
			json.dumps(value, ensure_ascii=False).encode(),
			'application/json; charset=utf-8',
		)

	def body(self):
		raw_length = self.headers.get('Content-Length', '0')
		try:
			length = int(raw_length)
		except ValueError:
			raise ValueError('invalid content length')
		if length < 0 or length > 1024 * 1024:
			raise ValueError('request body too large')
		raw = self.rfile.read(length)
		value = json.loads(raw or b'{}')
		if not isinstance(value, dict):
			raise ValueError('JSON body must be an object')
		return value

	def require_token(self):
		if not self.authorized():
			self.reply(401, {'error': 'bad token'})
			return False
		return True

	def durable_tasks(self, method):
		if not self.require_token():
			return
		path = urlsplit(self.path).path
		parts = [part for part in path.split('/') if part]
		try:
			if method == 'GET' and path == '/api/tasks':
				records = TASK_STORE.list(limit=100)
				return self.reply(200, {'tasks': [self.task_json(item) for item in records]})
			if method == 'POST' and path == '/api/tasks':
				body = self.body()
				goal = str(body.get('goal', '')).strip()
				if not goal:
					return self.reply(400, {'error': 'empty goal'})
				maximum = body.get('max_attempts', 5)
				if isinstance(maximum, bool) or not isinstance(maximum, int):
					return self.reply(400, {'error': 'max_attempts must be an integer'})
				record = TASK_STORE.enqueue(goal, max_attempts=maximum)
				return self.reply(201, self.task_json(record))
			if len(parts) == 4 and parts[:2] == ['api', 'tasks'] and parts[3] == 'events' and method == 'GET':
				task_id = parts[2]
				if TASK_STORE.get(task_id) is None:
					return self.reply(404, {'error': 'task not found'})
				return self.reply(200, {'events': TASK_STORE.events(task_id)})
			if len(parts) == 3 and parts[:2] == ['api', 'tasks']:
				task_id, operation = parts[2], None
				record = TASK_STORE.get(task_id)
				if record is None:
					return self.reply(404, {'error': 'task not found'})
				if method == 'GET':
					return self.reply(200, self.task_json(record))
				if method == 'POST':
					body = self.body()
					operation = str(body.get('action', ''))
					if operation == 'cancel':
						changed = TASK_STORE.cancel(task_id)
					elif operation == 'pause':
						changed = TASK_STORE.pause(task_id)
					elif operation == 'resume':
						changed = TASK_STORE.resume(task_id)
					else:
						return self.reply(400, {'error': 'action must be cancel, pause or resume'})
					updated = TASK_STORE.get(task_id)
					return self.reply(200 if changed else 409, self.task_json(updated))
			return self.reply(404, {'error': 'not found'})
		except (ValueError, TypeError) as error:
			return self.reply(400, {'error': str(error)})

	@staticmethod
	def task_json(record):
		if record is None:
			return {'error': 'task not found'}
		return {
			'task_id': record.task_id,
			'goal': record.goal,
			'status': record.status,
			'attempt': record.attempt,
			'max_attempts': record.max_attempts,
			'checkpoint': record.checkpoint,
			'result': record.result,
			'error': record.error,
			'available_at': record.available_at,
		}

	def speech(self, method):
		if method == 'GET':
			return self.reply(200, {'available': stt.available()})
		try:
			length = int(self.headers.get('Content-Length', '0'))
		except ValueError:
			length = -1
		if not 0 < length <= 10 * 1024 * 1024:
			return self.reply(413, {'error': 'recording is empty or too large'})
		audio = self.rfile.read(length)
		if not stt.available():
			return self.reply(501, {'error': 'faster-whisper is not installed'})
		language = urlsplit(self.path).query.removeprefix('lang=')[:2]
		try:
			return self.reply(200, {'text': stt.transcribe(audio, language)})
		except Exception as error:  # a model download or audio decoding failure is reported, not a crash
			return self.reply(500, {'error': f'speech recognition failed: {error}'})

	def agent(self, method):
		if not self.require_token():
			return
		if urlsplit(self.path).path == '/agent/stt':
			return self.speech(method)
		if method == 'GET' and self.path == '/agent/state':
			return self.reply(200, agent_state())
		if method != 'POST':
			return self.reply(404, {'error': 'not found'})
		try:
			body = self.body()
		except (ValueError, json.JSONDecodeError) as error:
			return self.reply(400, {'error': f'bad JSON: {error}'})
		if self.path == '/agent/shutdown':
			# Only from this computer: a paired phone has no such command.
			self.reply(200, {'status': 'closing'})
			SHUTDOWN.set()
			return
		if not self.path.startswith('/agent/'):
			return self.reply(404, {'error': 'not found'})
		return self.reply(*agent_command(self.path.removeprefix('/agent/'), body))

	def do_GET(self):
		if not self.local():
			return self.send_error(403)
		if self.path.startswith('/agent/'):
			return self.agent('GET')
		if urlsplit(self.path).path == '/api/tasks' or urlsplit(self.path).path.startswith('/api/tasks/'):
			return self.durable_tasks('GET')
		if self.path.startswith('/api/v1/'):
			return self.proxy('GET')
		path = urlsplit(self.path).path
		if path == '/':
			path = '/index.html'
		file_path = (ROOT / path.lstrip('/')).resolve()
		if ROOT not in file_path.parents or not file_path.is_file():
			return self.send_error(404)
		kind = {
			'.html': 'text/html; charset=utf-8',
			'.css': 'text/css; charset=utf-8',
			'.js': 'application/javascript; charset=utf-8',
		}.get(file_path.suffix, 'application/octet-stream')
		self.send(200, file_path.read_bytes(), kind)

	def do_POST(self):
		if not self.local():
			return self.send_error(403)
		if self.path.startswith('/agent/'):
			return self.agent('POST')
		if urlsplit(self.path).path == '/api/tasks' or urlsplit(self.path).path.startswith('/api/tasks/'):
			return self.durable_tasks('POST')
		if self.path.startswith('/api/v1/'):
			return self.proxy('POST')
		return self.send_error(404)

	def proxy(self, method):
		path = self.path[4:]
		data = self.rfile.read(int(self.headers.get('Content-Length', '0'))) if method == 'POST' else None
		try:
			with urlopen(
				Request(LLM + path, data=data, method=method, headers={'Content-Type': 'application/json'}),
				timeout=180,
			) as response:
				self.send(response.status, response.read(), response.headers.get('Content-Type', 'application/json'))
		except HTTPError as error:
			self.send(error.code, error.read(), 'application/json')
		except (URLError, OSError, TimeoutError) as error:
			self.send(503, json.dumps({'error': {'message': str(error)}}).encode(), 'application/json')


if __name__ == '__main__':
	server = ThreadingHTTPServer(('127.0.0.1', 8787), H)  # fails first if NOUR is already running
	unlock_folders()  # before the link is shown, so nothing can run on half-restored files
	print('NOUR AI (افتح هاد الرابط بالضبط): http://127.0.0.1:8787/#token=' + TOKEN, flush=True)
	finished = threading.Event()
	on_close(SHUTDOWN.set, finished)
	worker, thread = start_worker()
	if os.environ.get('NOUR_LAN') == '1':
		import remote

		remote.show(remote.start(agent_command, LLM, DATA_HOME, VAULT)[1])
	threading.Thread(target=server.serve_forever, daemon=True).start()
	try:
		while not SHUTDOWN.wait(0.5):
			pass
	except KeyboardInterrupt:
		pass
	server.shutdown()
	lock_folders(worker, thread)
	finished.set()
