"""Runs on a booted emulator: NOUR reads the screen and opens Settings, driven by a scripted model (no real model)."""

import json
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

seen = []


class Model(BaseHTTPRequestHandler):
	def do_POST(self):
		body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
		seen.append(body['messages'][1]['content'])
		if 'app: com.android.settings' in seen[-1]:
			call = {'tool': 'finish', 'args': {'answer': 'ok'}}
		else:
			call = {'tool': 'open_app', 'args': {'name': 'Settings'}}
		data = json.dumps({'choices': [{'message': {'content': json.dumps(call)}}]}).encode()
		self.send_response(200)
		self.send_header('Content-Length', str(len(data)))
		self.end_headers()
		self.wfile.write(data)


def adb(*args):
	return subprocess.run(['adb', *args], check=True, capture_output=True, text=True, errors='replace').stdout


def center(label):
	adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml')
	for node in re.findall(r'<node [^>]*>', adb('shell', 'cat', '/sdcard/ui.xml')):
		if label in node:
			x1, y1, x2, y2 = map(int, re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node).groups())
			return str((x1 + x2) // 2), str((y1 + y2) // 2)
	raise SystemExit(f'not on screen: {label}')


server = ThreadingHTTPServer(('127.0.0.1', 8080), Model)
threading.Thread(target=server.serve_forever, daemon=True).start()
adb('install', '-r', sys.argv[1])
adb('reverse', 'tcp:8080', 'tcp:8080')
adb('shell', 'am', 'start', '-W', '-n', 'com.nour.ai/.MainActivity')
time.sleep(3)
adb('shell', 'input', 'tap', *center('class="android.widget.EditText"'))
adb('shell', 'input', 'text', 'open-settings')
adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')  # close the keyboard
time.sleep(2)
# Find the button first: uiautomator suspends accessibility services while it dumps.
start = center('ابدا المهمة')
adb('shell', 'settings', 'put', 'secure', 'enabled_accessibility_services', 'com.nour.ai/com.nour.ai.NourService')
adb('shell', 'settings', 'put', 'secure', 'accessibility_enabled', '1')
time.sleep(5)
adb('shell', 'input', 'tap', *start)
for _ in range(60):
	if seen and 'app: com.android.settings' in seen[-1]:
		break
	time.sleep(1)
else:
	print(adb('logcat', '-d', '-t', '200'))
	raise SystemExit(f'FAILED, model saw: {seen}')
print('PASSED. Screen read on the device:\n' + seen[-1][:800])
