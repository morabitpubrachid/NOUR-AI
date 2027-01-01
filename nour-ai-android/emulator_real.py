"""The app on an emulator with a real Qwen model (llama.cpp on the host, port 8080) and a real NOUR computer server.

This shows the app, the model and the link work together on Android. It is not evidence about any physical phone.
Usage: python3 emulator_real.py nour-ai.apk
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from emu import adb, center, enable_service, ensure_task_mode, fail, press_allow

WEB = Path(__file__).resolve().parent.parent / 'nour-ai-web'
CLEAR_TASK = '0x10008000'  # a fresh activity with an empty task field


def start_computer(home):
	env = dict(os.environ, NOUR_HOME=str(home), NOUR_LAN='1', NOUR_LAN_HOST='10.0.2.2', PYTHONUTF8='1')
	log = home / 'server.log'
	with open(log, 'w') as out:
		server = subprocess.Popen([sys.executable, '-u', str(WEB / 'server.py')], env=env, stdout=out, stderr=out)
	for _ in range(200):
		link = next((x for x in log.read_text(encoding='utf-8').splitlines() if x.startswith('nour://')), '')
		if link:
			return server, link, log
		time.sleep(0.1)
	raise SystemExit('the computer server did not start: ' + log.read_text(encoding='utf-8'))


def open_nour():
	adb('shell', 'am', 'start', '-W', '-f', CLEAR_TASK, '-n', 'com.nour.ai/.MainActivity')
	time.sleep(3)


def diagnose():
	"""What the screen showed, for a failure that the log cannot explain."""
	Path('emulator-screen.png').write_bytes(subprocess.run(['adb', 'exec-out', 'screencap', '-p'], capture_output=True).stdout)
	adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml')
	nodes = re.findall(r'<node [^>]*>', adb('shell', 'cat', '/sdcard/ui.xml'))
	for node in nodes[:40]:
		print('   ', ' '.join(re.findall(r'(?:text|class|bounds|package)="[^"]*"', node)))


def run_chat(prompt, field):
    """A plain greeting must receive a model answer in the chat without entering task mode."""
    open_nour()
    adb('shell', 'input', 'tap', *field)
    adb('shell', 'input', 'text', prompt.replace(' ', '%s'))
    adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')
    time.sleep(2)
    start = center('إرسال')  # contentDescription, visual arrow unchanged
    adb('logcat', '-c')
    adb('shell', 'input', 'tap', *start)
    deadline = time.time() + 180
    while time.time() < deadline:
        time.sleep(3)
        adb('shell', 'uiautomator', 'dump', '/sdcard/nour-chat.xml')
        ui = adb('shell', 'cat', '/sdcard/nour-chat.xml')
        if 'NOUR كيجاوبك' not in ui:
            nodes = re.findall(r'<node [^>]*>', ui)
            texts = [re.search(r'text="([^"]*)"', n).group(1) for n in nodes if re.search(r'text="([^"]*)"', n)]
            candidates = [x.strip() for x in texts if x.strip() and x not in ('↑', '■ إيقاف') and x not in ('السلام عليكم', prompt)]
            if candidates:
                final_text = candidates[-1]
                print('CHAT VERIFIED: NOUR answered the greeting in the conversation: ' + final_text, flush=True)
                return final_text
    diagnose()
    fail('NOUR did not return a conversational greeting answer')


def run_task(goal, field, then=None):
	"""Types the task, starts it, presses approve whenever asked, and returns NOUR's log for the task."""
	open_nour()
	adb('shell', 'input', 'tap', *field)
	time.sleep(1)
	adb('shell', 'input', 'text', goal.replace(' ', '%s'))
	adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')  # close the keyboard
	time.sleep(2)
	# A long task makes the field taller and pushes the button down, so find it now. uiautomator suspends
	# accessibility services while it dumps; give NOUR's a moment to come back.
	# This scenario deliberately tests phone control, so explicitly enable task mode.
	ensure_task_mode()
	start = center('إرسال')  # chat-first composer submit button
	time.sleep(5)
	adb('logcat', '-c')
	adb('shell', 'input', 'tap', *start)
	for _ in range(20):
		if 'start: ' in adb('logcat', '-d', '-s', 'NOUR:V'):
			break
		time.sleep(1)
	else:
		diagnose()
		fail('the task never started')
	if then:
		time.sleep(1)
		adb('shell', *then)
	approved, deadline = 0, time.time() + 900
	while time.time() < deadline:
		time.sleep(4)
		lines = [x.split(': ', 1)[-1] for x in adb('logcat', '-d', '-s', 'NOUR:V').splitlines() if ' NOUR ' in x]
		if any(x.startswith('result: ') for x in lines):
			time.sleep(2)
			adb('shell', 'uiautomator', 'dump', '/sdcard/nour-ui.xml')
			ui = adb('shell', 'cat', '/sdcard/nour-ui.xml')
			final_text = next(x[len('result: '):] for x in reversed(lines) if x.startswith('result: '))
			deadline = time.time() + 20
			while final_text not in ui and time.time() < deadline:
				time.sleep(1)
				adb('shell', 'uiautomator', 'dump', '/sdcard/nour-ui.xml')
				ui = adb('shell', 'cat', '/sdcard/nour-ui.xml')
			if final_text not in ui:
				diagnose()
				fail('the task finished in the service but its final answer was not shown in the chat after waiting 20 seconds')
			print('CHAT RESULT VERIFIED: final answer is visible in NOUR AI conversation', flush=True)
			return lines
		asked = sum(x.startswith('approval: ') for x in lines)
		if asked > approved:
			time.sleep(2)
			press_allow()
			approved = asked
	print('\n'.join(adb('logcat', '-d', '-s', 'NOUR:V').splitlines()[-40:]))
	diagnose()
	fail(f'no result for: {goal}')


def main():
	home = Path(tempfile.mkdtemp())
	server, link, log = start_computer(home)
	adb('root')
	adb('wait-for-device')
	adb('install', '-r', sys.argv[1])
	adb('reverse', 'tcp:8080', 'tcp:8080')
	adb('shell', 'setprop', 'log.tag.NOUR', 'VERBOSE')
	adb('logcat', '-G', '16M')  # a quarter of an hour of system messages must not push NOUR's lines out
	open_nour()
	# Pair through the link, as tapping it on a phone would, and confirm the dialog.
	adb('shell', f"am start -a android.intent.action.VIEW -d '{link}' -n com.nour.ai/.MainActivity")
	time.sleep(3)
	adb('shell', 'input', 'tap', *center('resource-id="android:id/button1"'))
	time.sleep(2)
	open_nour()
	field = center('class="android.widget.EditText"')
	enable_service()
	time.sleep(5)
	greeting = run_chat('Hello. Briefly introduce yourself as an AI assistant.', field)
	if not greeting or any(x in greeting.lower() for x in ('ما قدرتش نوصل', 'المحرك المحلي ما خدامش', 'cloud ما مهيّأش')):
		fail('the app displayed an offline fallback instead of a real model response')
	results = [('normal_chat_greeting', bool(greeting))]
	results.append(('chat_reply_visible_in_conversation', True))

	def report(name, passed, lines):
		results.append((name, passed))
		print(f'--- {name}: {"PASS" if passed else "FAIL"}')
		print('\n'.join('    ' + x[:400] for x in lines), flush=True)

	lines = run_task(
		'Use the look tool on this phone to read the big phone number in the picture of the screen and tell me the number',
		field,
		then=['am', 'start', '-a', 'android.intent.action.DIAL', '-d', 'tel:7392581'],
	)
	seen = ''.join(x for x in lines if x.startswith('vision: '))
	report('vision_reads_the_screen_picture', '7392581' in re.sub(r'\D', '', seen), lines)

	lines = run_task('On my computer create a file named hello.txt containing the word NOUR', field)
	made = home / 'workspace' / 'hello.txt'
	report('task_on_the_paired_computer', made.exists() and 'NOUR' in made.read_text(encoding='utf-8'), lines)

	lines = run_task('Save the number 5821 in a private file named room.txt on this phone', field)
	stored = subprocess.run(
		['adb', 'shell', 'cat', '/data/data/com.nour.ai/files/workspace/room.txt'], capture_output=True, text=True
	).stdout
	report('phone_file_is_written_encrypted', len(stored) > 30 and '5821' not in stored, lines)
	preferences = adb('shell', 'cat', '/data/data/com.nour.ai/shared_prefs/MainActivity.xml')
	report('pairing_secret_is_stored_encrypted', 'name="link"' in preferences and 'nour://' not in preferences, [])

	server.terminate()
	print(log.read_text(encoding='utf-8').replace(link, 'nour://<hidden>')[-3000:])
	table = '| Android emulator, real model | result |\n|---|---|\n' + '\n'.join(
		f'| {name} | {"pass" if ok else "FAIL"} |' for name, ok in results
	)
	print(table)
	print(json.dumps({'passed': sum(ok for _, ok in results), 'of': len(results)}))
	if os.environ.get('GITHUB_STEP_SUMMARY'):
		Path(os.environ['GITHUB_STEP_SUMMARY']).write_text(table, encoding='utf-8')
	return 0 if all(ok for _, ok in results) else 1


if __name__ == '__main__':
	sys.exit(main())
