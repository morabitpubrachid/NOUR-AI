"""The whole voice path with a real speech model: audio -> Chrome's microphone -> NOUR's page -> faster-whisper -> chat.

The audio is made by a speech synthesiser and fed to Chrome as its microphone, so this does not test a physical
microphone, room noise, an accent or Darija. Run on a throwaway machine (CI): python voice_real.py
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

SERVER = Path(__file__).resolve().parent / 'server.py'
# (page language, espeak voice, sentence, words that must be recognised, required)
CASES = [
	('en-US', 'en-us', 'Please open the calculator and create a new folder.', ['open', 'calculator', 'folder'], True),
	('fr-FR', 'fr', 'Bonjour, ouvre le dossier des documents.', ['bonjour', 'dossier', 'documents'], True),
	('ar-SA', 'ar', 'مرحبا، ما هي عاصمة المغرب؟', ['عاصمة', 'المغرب'], False),
]


def synthesise(voice, sentence, path):
	if sys.platform == 'win32':
		if voice != 'en-us':
			return False  # the runner has English system voices only
		script = (
			'Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; '
			'$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(48000, 16, 1); '
			f"$s.SetOutputToWaveFile('{path}', $f); $s.Speak('{sentence}'); $s.Dispose()"
		)
		subprocess.run(['powershell', '-NoProfile', '-Command', script], check=True)
	else:
		subprocess.run([shutil.which('espeak-ng'), '-v', voice, '-s', '130', '-w', str(path), sentence], check=True)
	return True


def pad(path):
	"""Silence after the sentence, because Chrome repeats the file while it records."""
	import wave

	with wave.open(str(path)) as source:
		parameters, frames = source.getparams(), source.readframes(source.getnframes())
	with wave.open(str(path), 'wb') as target:
		target.setparams(parameters)
		silence = bytes(parameters.framerate * parameters.sampwidth * parameters.nchannels)
		target.writeframes(silence + frames + silence * 20)
	return 1 + len(frames) / (parameters.framerate * parameters.sampwidth * parameters.nchannels)


def main():
	work = Path(tempfile.mkdtemp())
	# Fetch the model first, so a slow or failed download is reported as such and not as a recognition failure.
	from faster_whisper import WhisperModel

	started = time.time()
	WhisperModel(os.environ.get('NOUR_WHISPER', 'small'), device='cpu', compute_type='int8')
	print(f'speech model ready after {time.time() - started:.0f}s', flush=True)
	env = dict(os.environ, NOUR_HOME=str(work / 'home'), PYTHONUTF8='1', NOUR_LLM_URL='http://127.0.0.1:9', NOUR_LOCK='0')
	log = work / 'server.log'
	with open(log, 'w', encoding='utf-8') as out:
		server = subprocess.Popen([sys.executable, '-u', str(SERVER)], env=env, stdout=out, stderr=out)
	url = ''
	for _ in range(300):
		text = log.read_text(encoding='utf-8')
		if '#token=' in text:
			url = 'http://127.0.0.1:8787/#token=' + text.split('#token=')[1].split()[0]
			break
		time.sleep(0.1)
	assert url, log.read_text(encoding='utf-8')
	rows, failed = [], False
	try:
		with sync_playwright() as p:
			for language, voice, sentence, words, required in CASES:
				wav = work / f'{voice}.wav'
				if not synthesise(voice, sentence, wav):
					rows.append(f'| {language} | not run (no voice on this system) | |')
					continue
				seconds = pad(wav)
				browser = p.chromium.launch(
					channel='chrome',
					args=[
						'--use-fake-ui-for-media-stream',
						'--use-fake-device-for-media-stream',
						f'--use-file-for-fake-audio-capture={wav}',
					],
				)
				page = browser.new_page()
				page.on('console', lambda message: print('page:', message.text, flush=True))
				page.on(
					'response',
					lambda r: print('http', r.status, r.url.split('#')[0], flush=True) if '/agent/stt' in r.url else None,
				)
				page.goto(url)
				page.wait_for_function('localSpeech === true', timeout=30000)
				page.select_option('#lang', language)
				page.click('#mic')
				page.wait_for_timeout(int((seconds + 1) * 1000))
				page.click('#mic')
				# A recognised sentence becomes a user bubble; a failure adds a message about the voice or microphone.
				try:
					page.wait_for_function(
						"""() => document.querySelector('.bubble.user') ||
						[...document.querySelectorAll('.bubble')].some(b => /الصوت|الميكروفون|ما سمعت/.test(b.textContent))""",
						timeout=240000,
					)
				except Exception:
					print(page.inner_text('body')[-800:])
					print('mic pressed:', page.get_attribute('#mic', 'aria-pressed'))
					print(log.read_text(encoding='utf-8')[-3000:])
					raise
				said = page.query_selector('.bubble.user')
				heard = said.inner_text() if said else page.locator('.bubble').last.inner_text()
				browser.close()
				found = [w for w in words if w in heard.lower()]
				ok = len(found) == len(words)
				failed |= required and not ok
				rows.append(f'| {language} | {"pass" if ok else "FAIL"}: {len(found)}/{len(words)} words | {heard} |')
				print(rows[-1], flush=True)
	finally:
		server.terminate()
	table = f'### Voice on {sys.platform} (synthetic speech, real Whisper)\n| language | result | heard |\n|---|---|---|\n'
	table += '\n'.join(rows)
	print(table)
	if os.environ.get('GITHUB_STEP_SUMMARY'):
		Path(os.environ['GITHUB_STEP_SUMMARY']).write_text(table, encoding='utf-8')
	return 1 if failed else 0


if __name__ == '__main__':
	sys.stdout.reconfigure(encoding='utf-8')
	sys.exit(main())
