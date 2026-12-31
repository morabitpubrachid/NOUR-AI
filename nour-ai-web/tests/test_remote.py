import hashlib
import http.client
import json
import socket
import ssl
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
remote = pytest.importorskip('remote')
pytest.importorskip('cryptography')
from nour_ai_core.vault import Vault


@pytest.fixture
def linked(tmp_path):
	asked = []

	def command(name, body):
		asked.append((name, body))
		return 200, {'status': 'idle'}

	server, link = remote.start(command, 'http://127.0.0.1:9', tmp_path, Vault(tmp_path), port=0, host='127.0.0.1')
	parts = urlsplit(link)
	pairing = {k: v[0] for k, v in parse_qs(parts.fragment).items()}
	yield parts.port, pairing, asked, tmp_path
	server.shutdown()
	server.server_close()


def call(port, token, method, path, body=None):
	context = ssl.create_default_context()
	context.check_hostname = False
	context.verify_mode = ssl.CERT_NONE  # the fingerprint is compared below, as the phone does
	connection = http.client.HTTPSConnection('127.0.0.1', port, context=context, timeout=10)
	connection.request(method, path, body, {'Authorization': 'Bearer ' + token})
	fingerprint = hashlib.sha256(connection.sock.getpeercert(binary_form=True)).hexdigest()
	response = connection.getresponse()
	return response.status, json.loads(response.read()), fingerprint


def test_a_paired_phone_reaches_the_agent_over_the_pinned_certificate(linked):
	port, pairing, asked, home = linked
	status, _, fingerprint = call(port, pairing['token'], 'POST', '/agent/start', json.dumps({'goal': 'مرحبا'}))
	assert status == 200 and fingerprint == pairing['fp']
	assert asked == [('start', {'goal': 'مرحبا'})]
	# The secret is not left readable on disk.
	for path in (home / 'remote').iterdir():
		assert pairing['token'].encode() not in path.read_bytes()


def test_wrong_tokens_are_refused_then_locked_out(linked):
	port, pairing, asked, _ = linked
	codes = [call(port, 'wrong', 'GET', '/agent/state')[0] for _ in range(remote.MAX_FAILURES + 2)]
	assert codes[0] == 401 and codes[-1] == 429
	assert call(port, pairing['token'], 'GET', '/agent/state')[0] == 429
	assert not asked


def test_plain_http_and_a_silent_client_get_nothing(linked):
	port, pairing, asked, _ = linked
	idle = socket.create_connection(('127.0.0.1', port))
	plain = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
	with pytest.raises((http.client.HTTPException, OSError)):
		plain.request('GET', '/agent/state', headers={'Authorization': 'Bearer ' + pairing['token']})
		plain.getresponse()
	assert call(port, pairing['token'], 'GET', '/ping')[0] == 200
	idle.close()
