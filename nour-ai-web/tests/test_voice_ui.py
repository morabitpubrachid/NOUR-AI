"""The web page's voice path, with the browser's speech engines replaced by fakes (no real microphone or speaker)."""

import json
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

pytest.importorskip('playwright')
from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parent.parent
FAKES = """
window.spoken = [];
window.SpeechRecognition = window.webkitSpeechRecognition = class {
  start() { window.heardLang = this.lang;
    setTimeout(() => { this.onresult({results: [[{transcript: 'سلام نور'}]]}); this.onend() }, 50) }
  stop() {} abort() {}
};
window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text } };
Object.defineProperty(window, 'speechSynthesis', {value: {speak: u => window.spoken.push([u.text, u.lang]), cancel() {}}});
"""


class Handler(SimpleHTTPRequestHandler):
	sent = []
	extensions_map = {'.html': 'text/html; charset=utf-8', '.js': 'application/javascript; charset=utf-8', '.css': 'text/css'}

	def log_message(self, *args):
		pass

	def reply(self, value):
		data = json.dumps(value).encode()
		self.send_response(200)
		self.send_header('Content-Type', 'application/json')
		self.send_header('Content-Length', str(len(data)))
		self.end_headers()
		self.wfile.write(data)

	def do_GET(self):
		if self.path.startswith('/api/'):
			return self.reply({'data': [{'id': 'fake'}]})
		super().do_GET()

	def do_POST(self):
		self.sent.append(json.loads(self.rfile.read(int(self.headers['Content-Length'])))['messages'])
		self.reply({'choices': [{'message': {'content': 'وعليكم السلام'}}]})


@pytest.mark.skipif(sys.platform == 'darwin', reason='not a supported target yet')
def test_speech_is_sent_and_the_reply_is_read_aloud(tmp_path):
	server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(WEB)))
	threading.Thread(target=server.serve_forever, daemon=True).start()
	with sync_playwright() as p:
		try:
			browser = p.chromium.launch(channel='chrome', headless=True)
		except Exception:
			pytest.skip('Chrome is not installed')
		page = browser.new_page()
		errors = []
		page.on('pageerror', lambda error: errors.append(str(error)))
		page.add_init_script(FAKES)
		page.goto(f'http://127.0.0.1:{server.server_port}/')
		page.check('#speak')
		page.select_option('#lang', 'fr-FR')
		page.click('#mic')
		page.wait_for_function('window.spoken.length === 1')
		assert page.evaluate('window.heardLang') == 'fr-FR'
		assert Handler.sent[-1][-1] == {'role': 'user', 'content': 'سلام نور'}
		assert page.evaluate('window.spoken') == [['وعليكم السلام', 'fr-FR']]
		assert not errors
		browser.close()
	server.shutdown()
