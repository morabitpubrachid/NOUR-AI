"""The real server: files are plain while it runs, encrypted after it is closed, and come back on the next start."""

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

import pytest

pytest.importorskip('cryptography')
SERVER = Path(__file__).resolve().parent.parent / 'server.py'


def start(home):
	env = dict(os.environ, NOUR_HOME=str(home), PYTHONUTF8='1', NOUR_LAN='0')
	log = home / 'server.log'
	with open(log, 'w', encoding='utf-8') as out:
		server = subprocess.Popen([sys.executable, '-u', str(SERVER)], env=env, stdout=out, stderr=out)
	for _ in range(200):
		text = log.read_text(encoding='utf-8')
		if '#token=' in text:
			return server, text.split('#token=')[1].split()[0]
		time.sleep(0.1)
	raise AssertionError(log.read_text(encoding='utf-8'))


def close(server, token):
	urlopen(Request('http://127.0.0.1:8787/agent/shutdown', b'{}', {'X-Nour-Token': token}), timeout=10).read()
	server.wait(40)


def test_closing_nour_encrypts_the_folders_and_starting_restores_them(tmp_path):
	with socket.socket() as s:
		if s.connect_ex(('127.0.0.1', 8787)) == 0:
			pytest.skip('NOUR is already running on this machine')
	(tmp_path / 'workspace').mkdir()
	(tmp_path / 'workspace' / 'a.txt').write_text('private')
	(tmp_path / 'browser-profile' / 'Default').mkdir(parents=True)
	(tmp_path / 'browser-profile' / 'Default' / 'Cookies').write_bytes(b'cookie-data')
	server, token = start(tmp_path)
	try:
		assert json.load(urlopen(Request('http://127.0.0.1:8787/agent/state', headers={'X-Nour-Token': token})))
		close(server, token)
	finally:
		server.kill()
	assert not (tmp_path / 'workspace').exists() and not (tmp_path / 'browser-profile').exists()
	assert (tmp_path / 'workspace.locked').exists() and (tmp_path / 'browser-profile.locked').exists()
	server, token = start(tmp_path)
	try:
		assert (tmp_path / 'workspace' / 'a.txt').read_text() == 'private'
		assert (tmp_path / 'browser-profile' / 'Default' / 'Cookies').read_bytes() == b'cookie-data'
		close(server, token)
	finally:
		server.kill()
