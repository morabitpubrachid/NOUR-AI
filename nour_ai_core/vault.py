"""Encryption for what NOUR keeps on disk: tasks, memory and the activity log.

Uses Fernet (AES + HMAC) from the `cryptography` package. The key is wrapped with DPAPI on Windows, so only the same
Windows account can open it; elsewhere it is a file only the owner can read. This protects copies of the data
(backups, synced folders), not against programs already running as you.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PREFIX = 'enc:'


def _dpapi(data: bytes, protect: bool) -> bytes:
	import ctypes
	from ctypes import wintypes

	class Blob(ctypes.Structure):
		_fields_ = [('size', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_char))]

	buffer = ctypes.create_string_buffer(data, len(data))
	source, target = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), Blob()
	function = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
	if not function(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(target)):
		raise ctypes.WinError()
	try:
		return ctypes.string_at(target.data, target.size)
	finally:
		ctypes.windll.kernel32.LocalFree(target.data)


class Vault:
	def __init__(self, home: str | Path):
		from cryptography.fernet import Fernet

		home = Path(home)
		home.mkdir(parents=True, exist_ok=True)
		path = home / 'secret.key'
		if not path.exists():
			key = Fernet.generate_key()
			fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
			with os.fdopen(fd, 'wb') as f:
				f.write(_dpapi(key, True) if sys.platform == 'win32' else key)
		stored = path.read_bytes()
		self._fernet = Fernet(_dpapi(stored, False) if sys.platform == 'win32' else stored)

	def encrypt(self, data: bytes) -> bytes:
		return self._fernet.encrypt(data)

	def decrypt(self, token: bytes) -> bytes:
		return self._fernet.decrypt(token)

	def seal(self, text: str) -> str:
		return PREFIX + self._fernet.encrypt(text.encode('utf-8')).decode('ascii')

	def open(self, text: str) -> str:
		# Data written before encryption was added stays readable.
		if not text.startswith(PREFIX):
			return text
		return self._fernet.decrypt(text[len(PREFIX) :].encode('ascii')).decode('utf-8')


def load_vault(home: str | Path) -> Vault | None:
	try:
		return Vault(home)
	except ImportError:
		return None


if __name__ == '__main__':
	# python -m nour_ai_core.vault ~/nour-ai/activity.log
	target = Path(sys.argv[1])
	vault = Vault(target.parent)
	sys.stdout.reconfigure(encoding='utf-8')
	for line in target.read_text(encoding='utf-8').splitlines():
		print(vault.open(line))
