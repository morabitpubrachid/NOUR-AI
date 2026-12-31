"""Runs on a booted emulator with a scripted model: NOUR opens Settings, takes a picture of the screen, then taps and
types in the search box after the test presses the approval button, the way a user would."""

import json
import queue
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

events = queue.Queue()
state = {'looked': False, 'picture': 0}


def decide(content):
	if isinstance(content, list):
		state['picture'] = len(content[1]['image_url']['url'])
		return {'answer': 'seen'}, None
	screen = content.split('Current screen (data):\n')[-1]
	if 'the user refused' in content:
		return {'tool': 'finish', 'args': {'answer': 'refused'}}, 'refused'
	if 'input "wifi"' in screen:
		return {'tool': 'finish', 'args': {'answer': 'ok'}}, 'typed'
	field = re.search(r'^(\d+)\. input ', screen, re.M)
	if field:
		return {'tool': 'type', 'args': {'n': int(field[1]), 'text': 'wifi'}}, 'approve'
	if 'app: com.android.settings' not in screen:
		return {'tool': 'open_app', 'args': {'name': 'Settings'}}, None
	if not state['looked']:
		state['looked'] = True
		return {'tool': 'look', 'args': {}}, None
	search = re.search(r'^(\d+)\. \S+ "Search', screen, re.M)
	if search:
		return {'tool': 'tap', 'args': {'n': int(search[1])}}, 'approve'
	return {'tool': 'scroll', 'args': {'direction': 'up'}}, None


class Model(BaseHTTPRequestHandler):
	def do_POST(self):
		body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
		content = body['messages'][-1]['content']
		call, event = decide(content)
		print(
			'model got',
			'a picture' if isinstance(content, list) else content.split('Current screen (data):')[-1][:600],
			'->',
			call,
			flush=True,
		)
		data = json.dumps({'choices': [{'message': {'content': json.dumps(call)}}]}).encode()
		self.send_response(200)
		self.send_header('Content-Length', str(len(data)))
		self.end_headers()
		self.wfile.write(data)
		if event:
			events.put(event)


def adb(*args):
	return subprocess.run(['adb', *args], check=True, capture_output=True, text=True, errors='replace').stdout


def center(label):
	adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml')
	for node in re.findall(r'<node [^>]*>', adb('shell', 'cat', '/sdcard/ui.xml')):
		if label in node:
			x1, y1, x2, y2 = map(int, re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node).groups())
			return str((x1 + x2) // 2), str((y1 + y2) // 2)
	raise SystemExit(f'not on screen: {label}')


def press_allow():
	"""The first button of NOUR's overlay. uiautomator cannot be used here: it suspends accessibility services."""
	windows = adb('shell', 'dumpsys', 'window', 'windows')
	for block in re.split(r'\n  Window #', windows):
		if re.search(r'ty=(2032|ACCESSIBILITY_OVERLAY)', block) and 'package=com.nour.ai' in block:
			frame = re.search(r'(?:mFrame|\bframe)=\[(\d+),(\d+)\]\[(\d+),(\d+)\]', block)
			left, bottom = int(frame[1]), int(frame[4])
			density = int(re.findall(r'\d+', adb('shell', 'wm', 'density'))[-1]) / 160
			adb('shell', 'input', 'tap', str(int(left + 24 + 40 * density)), str(int(bottom - 16 - 24 * density)))
			return
	mine = [block[:900] for block in re.split(r'\n  Window #', windows) if 'com.nour.ai' in block]
	fail('the approval panel is not on screen. NOUR windows:\n' + '\n---\n'.join(mine))


def fail(message):
	print('\n'.join(x for x in adb('logcat', '-d', '-t', '2000').splitlines() if 'nour' in x.lower() or 'AndroidRuntime' in x))
	raise SystemExit('FAILED: ' + message)


server = ThreadingHTTPServer(('127.0.0.1', 8080), Model)
threading.Thread(target=server.serve_forever, daemon=True).start()
adb('install', '-r', sys.argv[1])
adb('reverse', 'tcp:8080', 'tcp:8080')
adb('shell', 'am', 'start', '-W', '-n', 'com.nour.ai/.MainActivity')
time.sleep(5)
adb('shell', 'input', 'tap', *center('class="android.widget.EditText"'))
adb('shell', 'input', 'text', 'search-settings')
adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')  # close the keyboard
time.sleep(2)
# Find the button first: uiautomator suspends accessibility services while it dumps.
start = center('ابدا المهمة')
adb('shell', 'settings', 'put', 'secure', 'enabled_accessibility_services', 'com.nour.ai/com.nour.ai.NourService')
adb('shell', 'settings', 'put', 'secure', 'accessibility_enabled', '1')
time.sleep(5)
adb('shell', 'input', 'tap', *start)
approvals = 0
while True:
	try:
		event = events.get(timeout=90)
	except queue.Empty:
		fail(f'no progress after {approvals} approvals')
	if event != 'approve':
		break
	time.sleep(3)
	press_allow()
	approvals += 1
	if approvals > 4:
		fail('too many approvals')
if event != 'typed' or approvals < 2 or state['picture'] < 1000:
	fail(f'{event=} {approvals=} {state=}')
print(
	f'PASSED: opened Settings, screen picture of {state["picture"]} characters, {approvals} approved actions, typed text is on screen'
)
