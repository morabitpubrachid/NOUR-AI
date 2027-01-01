"""The app's Java link and agent team, run on a JVM. The link tests use the real computer server and agent; only the
model is scripted here (the real model runs in the emulator workflow)."""

import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ANDROID = Path(__file__).resolve().parent.parent
JSON_JAR = Path(os.environ.get('NOUR_JSON_JAR', '/usr/share/java/android-json-org.jar'))
pytestmark = pytest.mark.skipif(not (shutil.which('javac') and JSON_JAR.exists()), reason='needs a JDK and org.json')


@pytest.fixture(scope='module')
def classes(tmp_path_factory):
	out = tmp_path_factory.mktemp('classes')
	sources = [ANDROID / 'src/com/nour/ai/Link.java', ANDROID / 'src/com/nour/ai/Team.java', ANDROID / 'src/com/nour/ai/ChatContext.java', ANDROID / 'tests/Harness.java']
	subprocess.run(['javac', '-encoding', 'UTF-8', '-nowarn', '-cp', JSON_JAR, '-d', out, *sources], check=True)
	return out


def java(classes, *args):
	done = subprocess.run(
		['java', '-Dfile.encoding=UTF-8', '-Dstdout.encoding=UTF-8', '-cp', f'{classes}{os.pathsep}{JSON_JAR}']
		+ ['com.nour.ai.Harness', *args],
		capture_output=True,
		text=True,
		encoding='utf-8',
		timeout=90,
	)
	return done.returncode, done.stdout + done.stderr


def team(classes, mode, *replies):
	code, out = java(classes, 'team', mode, json.dumps(replies))
	assert code == 0, out
	return json.loads(next(line for line in out.splitlines() if line.startswith('{')))


def call(tool, **args):
	return {'tool': tool, 'args': args}


def test_team_sends_computer_work_to_the_computer_without_asking_the_model_again(classes):
	plan = {'steps': [{'agent': 'computer', 'task': 'x'}]}
	result = team(classes, 'paired', plan, {'ok': True, 'report': 'the agent did well'})
	# The user sees what was done, not the verifier's opinion of the agent.
	assert result == {'ok': True, 'answer': 'done: ok', 'calls': ['computer افتح التطبيق']}


def test_without_a_pairing_there_is_no_computer_agent(classes):
	plan = {'steps': [{'agent': 'computer', 'task': 'x'}]}
	result = team(classes, 'alone', plan, call('finish', answer='no computer'), {'ok': True, 'report': 'r'})
	assert result['calls'] == []


def test_an_agent_cannot_use_another_agents_tools(classes):
	plan = {'steps': [{'agent': 'files', 'task': 'x'}]}
	finish = call('finish', answer='done')
	result = team(classes, 'alone', plan, call('tap', n=1), finish, finish, {'ok': True, 'report': 'r'})
	assert result['calls'] == [] and result['ok'] is False


def test_refused_work_is_never_reported_as_done(classes):
	plan = {'steps': [{'agent': 'phone', 'task': 'x'}]}
	result = team(classes, 'alone', plan, call('tap', n=1, refuse=True), call('finish', answer='sent'), {'ok': True})
	assert result['ok'] is False



def test_chat_context_includes_previous_turns_and_avoids_duplicate_current_message(classes):
	history = [
		{'u': True, 't': 'أنا كنسمى أمين'},
		{'u': False, 't': 'مرحبا أمين'},
		{'u': True, 't': 'شنو سميتي؟'},
	]
	code, out = java(classes, 'chat-context', json.dumps(history, ensure_ascii=False))
	assert code == 0, out
	messages = json.loads(out)
	assert messages[0]['role'] == 'system' and 'NOUR AI' in messages[0]['content']
	assert [(m['role'], m['content']) for m in messages[1:]] == [
		('user', 'أنا كنسمى أمين'),
		('assistant', 'مرحبا أمين'),
		('user', 'شنو النتيجة؟'),
	]


def test_chat_context_is_bounded_to_recent_messages(classes):
	history = [{'u': bool(i % 2), 't': 'رسالة رقم ' + str(i)} for i in range(30)]
	code, out = java(classes, 'chat-context', json.dumps(history, ensure_ascii=False))
	assert code == 0, out
	messages = json.loads(out)
	assert len(messages) <= 14
	assert messages[-1] == {'role': 'user', 'content': 'شنو النتيجة؟'}
	assert all(m['role'] in ('system', 'user', 'assistant') for m in messages)

class Scripted(BaseHTTPRequestHandler):
	replies = []

	def log_message(self, *args):
		pass

	def do_POST(self):
		self.rfile.read(int(self.headers['Content-Length']))
		data = json.dumps({'choices': [{'message': {'content': json.dumps(self.replies.pop(0))}}]}).encode()
		self.send_response(200)
		self.send_header('Content-Length', str(len(data)))
		self.end_headers()
		self.wfile.write(data)


def free_port():
	with socket.socket() as s:
		s.bind(('127.0.0.1', 0))
		return s.getsockname()[1]


@pytest.fixture
def computer(tmp_path):
	pytest.importorskip('cryptography')
	with socket.socket() as s:
		if s.connect_ex(('127.0.0.1', 8787)) == 0:
			pytest.skip('NOUR is already running on this machine')
	model = ThreadingHTTPServer(('127.0.0.1', 0), Scripted)
	threading.Thread(target=model.serve_forever, daemon=True).start()
	env = dict(
		os.environ,
		NOUR_HOME=str(tmp_path),
		NOUR_LAN='1',
		NOUR_LAN_HOST='127.0.0.1',
		NOUR_LAN_PORT=str(free_port()),
		NOUR_LLM_URL=f'http://127.0.0.1:{model.server_port}',
		PYTHONUTF8='1',
	)
	log = tmp_path / 'server.log'
	with open(log, 'w', encoding='utf-8') as out:
		server = subprocess.Popen(
			[sys.executable, '-u', str(ANDROID.parent / 'nour-ai-web/server.py')], env=env, stdout=out, stderr=out
		)
	link = ''
	for _ in range(200):
		link = next((x for x in log.read_text(encoding='utf-8').splitlines() if x.startswith('nour://')), '')
		if link:
			break
		time.sleep(0.1)
	assert link, log.read_text(encoding='utf-8')
	yield link, Scripted.replies, tmp_path
	server.terminate()
	server.wait(10)
	model.shutdown()


@pytest.mark.parametrize('answer', ['allow', 'deny'])
def test_the_phone_approves_or_refuses_what_the_computer_wants_to_do(classes, computer, answer):
	link, replies, home = computer
	(home / 'workspace').mkdir(exist_ok=True)
	replies[:] = [
		{'steps': [{'agent': 'files', 'task': 'x'}]},
		call('write_file', path='a.txt', content='new'),
		call('finish', answer='ok'),
		{'ok': True, 'report': 'تم'},
	]
	(home / 'workspace' / 'a.txt').write_text('old', encoding='utf-8')
	code, out = java(classes, 'link', link, answer, 'بدل a.txt')
	assert code == 0 and 'asked:' in out and 'write_file' in out, out
	assert (home / 'workspace' / 'a.txt').read_text(encoding='utf-8') == ('new' if answer == 'allow' else 'old')


def test_a_different_certificate_is_refused(classes, computer):
	link, _, _ = computer
	wrong = link.split('&fp=')[0] + '&fp=' + '0' * 64
	code, out = java(classes, 'link', wrong, 'allow', 'x')
	assert code != 0 and 'not the paired computer' in out
