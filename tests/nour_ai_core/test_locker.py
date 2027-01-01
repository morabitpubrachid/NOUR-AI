import os

import pytest

pytest.importorskip('cryptography')
from nour_ai_core import locker
from nour_ai_core.vault import Vault


def make(home):
	(home / 'workspace' / 'مجلد').mkdir(parents=True)
	(home / 'workspace' / 'مجلد' / 'سر.txt').write_text('secret-5821', encoding='utf-8')
	(home / 'workspace' / 'big.bin').write_bytes(os.urandom(locker.CHUNK + 100))
	return (home / 'workspace' / 'big.bin').read_bytes()


def test_lock_hides_everything_and_unlock_restores_it(tmp_path):
	vault, big = Vault(tmp_path), make(tmp_path)
	assert locker.lock(tmp_path, 'workspace', vault)
	assert not (tmp_path / 'workspace').exists()
	sealed = (tmp_path / 'workspace.locked').read_bytes()
	assert b'secret-5821' not in sealed and 'سر.txt'.encode() not in sealed
	assert sorted(p.name for p in tmp_path.iterdir()) == ['secret.key', 'workspace.locked']
	assert locker.unlock(tmp_path, 'workspace', vault)
	assert (tmp_path / 'workspace' / 'مجلد' / 'سر.txt').read_text(encoding='utf-8') == 'secret-5821'
	assert (tmp_path / 'workspace' / 'big.bin').read_bytes() == big


def test_a_damaged_archive_is_kept_and_nothing_is_overwritten(tmp_path):
	vault = Vault(tmp_path)
	make(tmp_path)
	locker.lock(tmp_path, 'workspace', vault)
	sealed = (tmp_path / 'workspace.locked').read_bytes()
	(tmp_path / 'workspace.locked').write_bytes(sealed[: len(sealed) // 2])
	with pytest.raises(Exception):
		locker.unlock(tmp_path, 'workspace', vault)
	assert (tmp_path / 'workspace.locked').exists()
	(tmp_path / 'workspace.locked').write_bytes(sealed)
	(tmp_path / 'workspace' / 'مجلد').mkdir(parents=True, exist_ok=True)
	(tmp_path / 'workspace' / 'مجلد' / 'سر.txt').write_text('newer', encoding='utf-8')
	assert locker.lock(tmp_path, 'workspace', vault)
	locker.unlock(tmp_path, 'workspace', vault)
	assert (tmp_path / 'workspace' / 'مجلد' / 'سر.txt').read_text(encoding='utf-8') == 'newer'
	assert (tmp_path / 'workspace' / 'big.bin').exists()


def test_another_key_cannot_open_it(tmp_path):
	make(tmp_path)
	locker.lock(tmp_path, 'workspace', Vault(tmp_path))
	with pytest.raises(Exception):
		locker.unlock(tmp_path, 'workspace', Vault(tmp_path / 'other'))
	assert (tmp_path / 'workspace.locked').exists()


def test_a_newer_file_does_not_make_the_locked_one_disappear(tmp_path):
	vault = Vault(tmp_path)
	make(tmp_path)
	locker.lock(tmp_path, 'workspace', vault)
	(tmp_path / 'workspace' / 'مجلد').mkdir(parents=True)
	(tmp_path / 'workspace' / 'مجلد' / 'سر.txt').write_text('newer', encoding='utf-8')
	locker.unlock(tmp_path, 'workspace', vault)
	assert (tmp_path / 'workspace' / 'مجلد' / 'سر.txt').read_text(encoding='utf-8') == 'newer'
	assert (tmp_path / 'workspace' / 'مجلد' / 'سر.restored.txt').read_text(encoding='utf-8') == 'secret-5821'


def test_plain_leftovers_of_a_killed_run_are_removed(tmp_path):
	(tmp_path / '.lock-abc').mkdir()
	(tmp_path / '.lock-abc' / 'plain.tar').write_bytes(b'secret-5821')
	locker.unlock(tmp_path, 'workspace', Vault(tmp_path))
	assert not (tmp_path / '.lock-abc').exists()
