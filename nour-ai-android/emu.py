"""adb helpers shared by the two emulator tests."""

import re
import subprocess
import time


def adb(*args):
	return subprocess.run(['adb', *args], check=True, capture_output=True, text=True, encoding='utf-8', errors='replace').stdout


def center(label):
	"""Position of a control. uiautomator suspends accessibility services, so call this before enabling NOUR's."""
	adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml')
	for node in re.findall(r'<node [^>]*>', adb('shell', 'cat', '/sdcard/ui.xml')):
		if label in node:
			x1, y1, x2, y2 = map(int, re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node).groups())
			return str((x1 + x2) // 2), str((y1 + y2) // 2)
	raise SystemExit(f'not on screen: {label}')


def ensure_task_mode():
	"""Turn on the explicit task-mode checkbox only when it is currently off."""
	adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml')
	nodes = re.findall(r'<node [^>]*>', adb('shell', 'cat', '/sdcard/ui.xml'))
	node = next((x for x in nodes if 'وضع المهام' in x), None)
	if node is None:
		fail('the task-mode checkbox is not visible')
	if 'checked="false"' in node:
		adb('shell', 'input', 'tap', *center('وضع المهام'))
		time.sleep(1)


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
