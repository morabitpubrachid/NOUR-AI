import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
pytest.importorskip('playwright')
from browser_ui import Browser

PAGE = """<title>Shop</title><input placeholder="name"><input type="password" value="hunter2">
<button onclick="document.body.append('hello ' + document.querySelector('input').value)">Greet</button>"""


class Handler(BaseHTTPRequestHandler):
	def log_message(self, *args):
		pass

	def do_GET(self):
		self.send_response(200)
		self.send_header('Content-Type', 'text/html; charset=utf-8')
		self.end_headers()
		self.wfile.write(PAGE.encode())


def test_reads_types_clicks_and_hides_passwords(tmp_path):
	server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
	threading.Thread(target=server.serve_forever, daemon=True).start()
	browser = Browser(tmp_path, headless=not os.environ.get('NOUR_HEADED'))
	try:
		listing = browser.open(f'http://127.0.0.1:{server.server_port}/')
		assert 'hunter2' not in listing
		numbers = {line.split('"')[1]: int(line.split('.')[0]) for line in listing.splitlines() if line[:1].isdigit()}
		browser.type_text(numbers['name'], 'نور')
		browser.click(numbers['Greet'])
		assert 'hello نور' in browser.read(), json.dumps(listing)
		assert browser.screenshot()[:2] == b'\xff\xd8'
		with pytest.raises(ValueError):
			browser.open('http://127.0.0.1:8787/')
	finally:
		browser.close()
		server.shutdown()
