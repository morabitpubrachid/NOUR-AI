import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from windows_ui import Screen, escape_keys

# A real window with a text box and a button that saves what was typed.
FORM = """
Add-Type -AssemblyName System.Windows.Forms
$f = New-Object Windows.Forms.Form; $f.Text = 'Practice Form'
$t = New-Object Windows.Forms.TextBox; $t.Width = 250; $t.AccessibleName = 'name'
$b = New-Object Windows.Forms.Button; $b.Text = 'Save'; $b.Top = 40
$b.Add_Click({ [IO.File]::WriteAllText('%s', $t.Text) })
$f.Controls.AddRange(@($t, $b)); $f.TopMost = $true
[Windows.Forms.Application]::Run($f)
"""


def test_special_keys_are_typed_literally():
	assert escape_keys('a+(b)%') == 'a{+}{(}b{)}{%}'


@pytest.mark.skipif(sys.platform != 'win32', reason='needs Windows')
def test_types_arabic_and_clicks_in_a_real_window(tmp_path):
	out = tmp_path / 'out.txt'
	form = subprocess.Popen(['powershell', '-NoProfile', '-STA', '-Command', FORM % out])
	try:
		screen = Screen()
		for _ in range(60):
			if 'Practice Form' in screen.list_windows():
				break
			time.sleep(0.5)
		listing = screen.read('Practice Form')
		# The title bar has buttons too, so pick ours by its text.
		lines = listing.splitlines()[1:]
		edit = next(int(line.split('.')[0]) for line in lines if '. Edit ' in line)
		save = next(int(line.split('.')[0]) for line in lines if 'Button "Save"' in line)
		screen.type_text(edit, 'سلام (NOUR) 100%')
		screen.click(save)
		for _ in range(20):
			if out.exists():
				break
			time.sleep(0.25)
		assert out.exists(), listing
		assert out.read_text(encoding='utf-8-sig') == 'سلام (NOUR) 100%', json.dumps(listing)
	finally:
		form.kill()
