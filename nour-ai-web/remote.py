"""Encrypted link for a paired phone. Off unless NOUR_LAN=1.

The phone gets one pairing line holding the address, a secret token and the fingerprint of this computer's certificate.
It accepts only that certificate, so no certificate authority is involved and nothing goes through the internet.
"""

import datetime
import hashlib
import json
import os
import secrets
import socket
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

MAX_BODY = 8 * 1024 * 1024  # a screen picture for the model
MAX_FAILURES = 10  # wrong tokens from one address per minute


def private_write(path, data):
	fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
	with os.fdopen(fd, 'wb') as f:
		f.write(data)


def identity(home, vault=None):
	"""Load or create the certificate and the pairing token. Delete the folder to unpair every phone."""
	from cryptography import x509
	from cryptography.hazmat.primitives import hashes, serialization
	from cryptography.hazmat.primitives.asymmetric import ec
	from cryptography.x509.oid import NameOID

	folder = Path(home) / 'remote'
	folder.mkdir(parents=True, exist_ok=True)
	cert_path, key_path, token_path = folder / 'cert.pem', folder / 'key.pem', folder / 'token'
	if not (cert_path.exists() and key_path.exists() and token_path.exists()):
		token = secrets.token_urlsafe(32)
		key = ec.generate_private_key(ec.SECP256R1())
		name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'NOUR AI')])
		now = datetime.datetime.now(datetime.UTC)
		cert = (
			x509.CertificateBuilder()
			.subject_name(name)
			.issuer_name(name)
			.public_key(key.public_key())
			.serial_number(x509.random_serial_number())
			.not_valid_before(now - datetime.timedelta(days=1))
			.not_valid_after(now + datetime.timedelta(days=3650))
			.sign(key, hashes.SHA256())
		)
		private_write(
			key_path,
			key.private_bytes(
				serialization.Encoding.PEM,
				serialization.PrivateFormat.PKCS8,
				serialization.BestAvailableEncryption(token.encode()),
			),
		)
		private_write(cert_path, cert.public_bytes(serialization.Encoding.PEM))
		private_write(token_path, (vault.seal(token) if vault else token).encode())
	stored = token_path.read_text()
	token = vault.open(stored) if vault else stored
	der = ssl.PEM_cert_to_DER_cert(cert_path.read_text())
	return cert_path, key_path, token, hashlib.sha256(der).hexdigest()


def lan_address():
	with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
		try:
			probe.connect(('10.255.255.255', 1))  # sends nothing; only picks the outgoing interface
			return probe.getsockname()[0]
		except OSError:
			return '127.0.0.1'


class Server(ThreadingHTTPServer):
	daemon_threads = True

	def __init__(self, address, command, llm, cert, key, token):
		self.command, self.llm, self.token = command, llm, token
		self.failures, self.failures_lock = {}, threading.Lock()
		self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
		self.context.minimum_version = ssl.TLSVersion.TLSv1_2
		self.context.load_cert_chain(cert, key, password=token)
		super().__init__(address, Handler)

	def finish_request(self, request, client_address):
		# The handshake runs in the request's own thread, so a silent client cannot stall the others.
		request.settimeout(30)
		try:
			with self.context.wrap_socket(request, server_side=True) as secure:
				self.RequestHandlerClass(secure, client_address, self)
		except (ssl.SSLError, OSError):
			pass

	def blocked(self, ip, failed=False):
		with self.failures_lock:
			recent = [t for t in self.failures.get(ip, []) if time.monotonic() - t < 60]
			if failed:
				recent.append(time.monotonic())
			self.failures[ip] = recent
			return len(recent) > MAX_FAILURES


class Handler(BaseHTTPRequestHandler):
	def log_message(self, *args):
		print('[NOUR phone]', self.client_address[0], args[0] % args[1:])

	def reply(self, code, value):
		data = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode()
		self.send_response(code)
		self.send_header('Content-Type', 'application/json; charset=utf-8')
		self.send_header('Content-Length', str(len(data)))
		self.send_header('Cache-Control', 'no-store')
		self.end_headers()
		self.wfile.write(data)

	def allowed(self):
		ip = self.client_address[0]
		if self.server.blocked(ip):
			self.reply(429, {'error': 'too many wrong tokens; wait a minute'})
			return False
		supplied = self.headers.get('Authorization', '').removeprefix('Bearer ')
		if not secrets.compare_digest(supplied.encode(), self.server.token.encode()):
			self.server.blocked(ip, failed=True)
			self.reply(401, {'error': 'bad token'})
			return False
		return True

	def do_GET(self):
		if not self.allowed():
			return
		if self.path == '/ping':
			return self.reply(200, {'nour': True})
		if self.path == '/agent/state':
			return self.reply(*self.server.command('state', {}))
		self.reply(404, {'error': 'not found'})

	def do_POST(self):
		if not self.allowed():
			return
		try:
			length = int(self.headers.get('Content-Length', '0'))
		except ValueError:
			length = -1
		if not 0 <= length <= MAX_BODY:
			return self.reply(413, {'error': 'request body too large'})
		data = self.rfile.read(length)
		if self.path == '/v1/chat/completions':
			return self.model(data)
		name = self.path.removeprefix('/agent/')
		if self.path.startswith('/agent/') and name in ('start', 'decide', 'cancel'):
			try:
				body = json.loads(data or b'{}')
				if not isinstance(body, dict):
					raise ValueError
			except ValueError:
				return self.reply(400, {'error': 'bad JSON'})
			return self.reply(*self.server.command(name, body))
		self.reply(404, {'error': 'not found'})

	def model(self, data):
		request = Request(self.server.llm + '/v1/chat/completions', data=data, headers={'Content-Type': 'application/json'})
		try:
			with urlopen(request, timeout=600) as response:
				self.reply(response.status, response.read())
		except HTTPError as error:
			self.reply(error.code, error.read())
		except (URLError, OSError, TimeoutError) as error:
			self.reply(503, {'error': f'the model server did not answer: {error}'})


def start(command, llm, home, vault=None, port=None, host=None):
	cert, key, token, fingerprint = identity(home, vault)
	port = int(os.environ.get('NOUR_LAN_PORT', '8788')) if port is None else port
	server = Server(('0.0.0.0', port), command, llm, cert, key, token)
	threading.Thread(target=server.serve_forever, daemon=True).start()
	host = host or os.environ.get('NOUR_LAN_HOST') or lan_address()
	link = f'nour://{host}:{server.server_port}#token={token}&fp={fingerprint}'
	return server, link


def show(link):
	print('\nربط الهاتف — سطر الربط سري، ما تشاركوش مع حتى واحد:\n' + link)
	try:
		import qrcode

		code = qrcode.QRCode(border=2)
		code.add_data(link)
		code.print_ascii(invert=True)
	except ImportError:
		pass
