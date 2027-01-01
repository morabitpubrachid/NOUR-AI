"""adb helpers shared by the two emulator tests."""

import base64
import re
import subprocess
import time


def adb(*args):
	return subprocess.run(['adb', *args], check=True, capture_output=True, text=True, encoding='utf-8', errors='replace').stdout


def root():
	"""adbd restarts to become root, and right after boot that sometimes fails once."""
	for attempt in range(5):
		try:
			adb('root')
			adb('wait-for-device')
			return
		except subprocess.CalledProcessError:
			if attempt == 4:
				raise
			time.sleep(5)


def center(label):
	"""Position of a control. uiautomator suspends accessibility services, so call this before enabling NOUR's."""
	adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml')
	for node in re.findall(r'<node [^>]*>', adb('shell', 'cat', '/sdcard/ui.xml')):
		if label in node:
			x1, y1, x2, y2 = map(int, re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node).groups())
			return str((x1 + x2) // 2), str((y1 + y2) // 2)
	raise SystemExit(f'not on screen: {label}')


def ensure_task_mode():
	"""Turn on task mode from the "+" menu unless its chip already shows that it is on."""
	adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml')
	if 'وضع المهام مفعّل' in adb('shell', 'cat', '/sdcard/ui.xml'):
		return
	adb('shell', 'input', 'tap', *center('content-desc="المزيد"'))
	time.sleep(1)
	adb('shell', 'input', 'tap', *center('text="تفعيل وضع المهام"'))
	time.sleep(2)


def log_screen(name):
	"""Puts a picture of the screen in the CI log, so the layout can be looked at."""
	png = subprocess.run(['adb', 'exec-out', 'screencap', '-p'], check=True, capture_output=True).stdout
	text = base64.b64encode(png).decode()
	for start in range(0, len(text), 4000):
		print(f'SCREEN {name} {text[start : start + 4000]}', flush=True)


def enable_service():
	adb('shell', 'settings', 'put', 'secure', 'enabled_accessibility_services', 'com.nour.ai/com.nour.ai.NourService')
	adb('shell', 'settings', 'put', 'secure', 'accessibility_enabled', '1')


def press_allow():
	"""The first button of NOUR's overlay; only call while it is asking for approval."""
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
