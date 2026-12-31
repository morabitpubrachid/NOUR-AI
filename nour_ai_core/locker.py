"""Encrypts whole folders (workspace, browser profile) while NOUR is not running.

`lock` turns <name>/ into <name>.locked and removes the folder only after the archive has been read back and compared.
`unlock` restores it and never overwrites a file that is already there. While NOUR runs the files are plain, so this
protects a switched-off or closed NOUR (stolen disk, backup, synced folder), not against programs running as you.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import struct
import sys
import tarfile
import tempfile
import time
from pathlib import Path

from .vault import Vault

FOLDERS = ('workspace', 'browser-profile')
CHUNK = 4 * 1024 * 1024
MAGIC = b'NOURLOCK1\n'


def _seal(source, target, vault: Vault) -> str:
	"""Encrypt in numbered chunks, so a cut, repeated or reordered file does not open."""
	digest, index = hashlib.sha256(), 0
	target.write(MAGIC)
	block = source.read(CHUNK)
	while True:
		following = source.read(CHUNK)
		digest.update(block)
		token = vault.encrypt(struct.pack('>QB', index, not following) + block)
		target.write(struct.pack('>I', len(token)) + token)
		if not following:
			return digest.hexdigest()
		block, index = following, index + 1


def _open(source, target, vault: Vault) -> str:
	digest, index = hashlib.sha256(), 0
	if source.read(len(MAGIC)) != MAGIC:
		raise ValueError('not a NOUR locked folder')
	while True:
		header = source.read(4)
		if len(header) != 4:
			raise ValueError('the locked file is incomplete')
		plain = vault.decrypt(source.read(struct.unpack('>I', header)[0]))
		number, last = struct.unpack('>QB', plain[:9])
		if number != index:
			raise ValueError('the locked file is damaged')
		digest.update(plain[9:])
		target.write(plain[9:])
		if last:
			return digest.hexdigest()
		index += 1


def _restore(locked: Path, folder: Path, vault: Vault) -> None:
	with tempfile.TemporaryDirectory(dir=folder.parent, prefix='.unlock-') as temporary:
		archive, out = Path(temporary) / 'plain.tar', Path(temporary) / 'out'
		with open(locked, 'rb') as source, open(archive, 'wb') as target:
			_open(source, target, vault)
		out.mkdir()
		with tarfile.open(archive) as tar:
			members = tar.getmembers()
			for member in members:
				path = (out / member.name).resolve()
				if not (member.isfile() or member.isdir()) or (path != out.resolve() and out.resolve() not in path.parents):
					raise ValueError(f'unsafe entry in the locked file: {member.name}')
			if hasattr(tarfile, 'data_filter'):
				tar.extractall(out, filter='data')
			else:
				tar.extractall(out)
		for item in sorted(out.rglob('*')):
			destination = folder / item.relative_to(out)
			if item.is_dir():
				destination.mkdir(parents=True, exist_ok=True)
			elif not destination.exists():
				destination.parent.mkdir(parents=True, exist_ok=True)
				os.replace(item, destination)


def unlock(home: Path, name: str, vault: Vault) -> bool:
	locked, folder = home / f'{name}.locked', home / name
	if not locked.exists():
		return False
	folder.mkdir(parents=True, exist_ok=True)
	_restore(locked, folder, vault)
	locked.unlink()
	return True


def lock(home: Path, name: str, vault: Vault) -> bool:
	locked, folder = home / f'{name}.locked', home / name
	if not folder.is_dir():
		return False
	# An older archive still here holds files the folder may not have; bring them back before replacing it.
	unlock(home, name, vault)
	with tempfile.TemporaryDirectory(dir=home, prefix='.lock-') as temporary:
		archive, sealed = Path(temporary) / 'plain.tar', Path(temporary) / 'sealed'
		with tarfile.open(archive, 'w') as tar:
			for item in sorted(folder.rglob('*')):
				# Sockets and lock links made by a browser are not data.
				if not item.is_symlink() and (item.is_file() or item.is_dir()):
					tar.add(item, item.relative_to(folder).as_posix(), recursive=False)
		with open(archive, 'rb') as source, open(sealed, 'wb') as target:
			written = _seal(source, target, vault)
		with open(sealed, 'rb') as source, open(os.devnull, 'wb') as sink:
			if _open(source, sink, vault) != written:
				raise OSError('the encrypted copy does not match; nothing was removed')
		os.replace(sealed, locked)
	for attempt in range(10):
		try:
			shutil.rmtree(folder)
			break
		except OSError:
			if attempt == 9:
				raise
			time.sleep(0.3)  # a closing browser may still hold a file
	return True


if __name__ == '__main__':
	# python -m nour_ai_core.locker unlock|lock ~/nour-ai   (only while NOUR is closed)
	action, root = sys.argv[1], Path(sys.argv[2]).expanduser()
	key = Vault(root)
	for folder_name in FOLDERS:
		if {'lock': lock, 'unlock': unlock}[action](root, folder_name, key):
			print(action, folder_name)
