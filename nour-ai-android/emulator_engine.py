"""The model inside the app, on an Android emulator: load it, ask a question in the chat, read the answer."""

import re
import sys
import time

from emu import adb, center, fail, log_screen, root

APP = '/data/data/com.nour.ai'


def screen():
	adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml')
	return adb('shell', 'cat', '/sdcard/ui.xml')


def wait_for(what, found, seconds):
	deadline = time.time() + seconds
	ui = ''
	while time.time() < deadline:
		ui = screen()
		value = found(ui)
		if value:
			return value
		time.sleep(5)
	log_screen('failed')
	print(adb('logcat', '-d', '-t', '200', '*:E'))
	print(re.findall(r'text="([^"]+)"', ui))
	fail(f'timed out waiting for {what}')


def main():
	root()
	adb('install', '-r', sys.argv[1])
	# Put the model where the app keeps its download; the app still checks its size before loading it.
	adb('push', sys.argv[2], '/data/local/tmp/model.gguf')
	target = f'{APP}/files/qwen2.5-0.5b-instruct-q4_k_m.gguf'
	adb('shell', f'mkdir -p {APP}/files && mv /data/local/tmp/model.gguf {target}')
	owner = adb('shell', 'stat', '-c', '%u', APP).strip()
	adb('shell', f'chown -R {owner}:{owner} {APP}/files && restorecon -R {APP}/files')
	adb('shell', 'am', 'start', '-W', '-n', 'com.nour.ai/.MainActivity')
	wait_for('the model to load', lambda ui: 'Qwen داخل الهاتف' in ui, 420)
	print('model loaded inside the app', flush=True)
	adb('shell', 'input', 'tap', *center('class="android.widget.EditText"'))
	adb('shell', 'input', 'text', 'What%sis%sthe%scapital%sof%sFrance')
	adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')
	time.sleep(2)
	adb('shell', 'input', 'tap', *center('content-desc="إرسال"'))

	def answer(ui):
		if 'NOUR كيجاوبك' in ui:
			return None
		replies = [n for n in re.findall(r'<node [^>]*>', ui) if 'content-desc="رد NOUR"' in n]
		return re.search(r'text="([^"]*)"', replies[-1]).group(1) if replies else None

	reply = wait_for('an answer', answer, 420)
	log_screen('engine')
	if 'Paris' not in reply:
		fail(f'unexpected answer: {reply}')
	print(f'PASSED: the in-app model answered inside Android: {reply}')


if __name__ == '__main__':
	main()
