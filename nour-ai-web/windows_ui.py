"""Read and operate Windows apps through UI Automation (pip install pywinauto).

Controls are numbered so a text model can use them without seeing pixels.
"""

import sys

KINDS = {
	'Button',
	'Edit',
	'Document',
	'MenuItem',
	'ListItem',
	'Hyperlink',
	'CheckBox',
	'RadioButton',
	'ComboBox',
	'TabItem',
	'TreeItem',
	'Text',
}
KEYS = {
	'enter': '{ENTER}',
	'tab': '{TAB}',
	'escape': '{ESC}',
	'backspace': '{BACKSPACE}',
	'up': '{UP}',
	'down': '{DOWN}',
	'left': '{LEFT}',
	'right': '{RIGHT}',
	'pageup': '{PGUP}',
	'pagedown': '{PGDN}',
	'save': '^s',
}


def escape_keys(text):
	return ''.join('{%s}' % c if c in '+^%~(){}[]' else c for c in text)


class Screen:
	def __init__(self, desktop=None, keyboard=None):
		if desktop is None:
			if sys.platform != 'win32':
				raise OSError('screen control works on Windows only')
			from pywinauto import Desktop, keyboard

			desktop = Desktop(backend='uia')
		self.desktop, self.keyboard = desktop, keyboard
		self.window, self.controls = None, []

	def windows(self):
		# NOUR's own page is excluded so the model cannot press its own approval button.
		return [w for w in self.desktop.windows() if w.window_text() and 'NOUR AI' not in w.window_text()]

	def list_windows(self):
		return '\n'.join(w.window_text() for w in self.windows())[:1800] or 'no windows'

	def read(self, title):
		matches = [w for w in self.windows() if title and title.lower() in w.window_text().lower()]
		if not matches:
			raise ValueError('no window with that title; use list_windows')
		self.window, self.controls, lines, size = matches[0], [], [], 0
		for control in self.window.descendants():
			info = control.element_info
			if info.control_type not in KINDS or not control.is_visible() or self.is_password(control):
				continue
			line = f'{len(self.controls) + 1}. {self.label(control)}'
			size += len(line) + 1
			if size > 1800:
				lines.append('(more controls not shown)')
				break
			self.controls.append((control, self.label(control)))
			lines.append(line)
		return f'Window: {self.window.window_text()}\n' + '\n'.join(lines)

	@staticmethod
	def is_password(control):
		element = getattr(control.element_info, 'element', None)
		return bool(element is not None and element.CurrentIsPassword)

	@staticmethod
	def label(control):
		return f'{control.element_info.control_type} "{control.window_text()[:60]}"'

	def describe(self, number):
		if not 1 <= number <= len(self.controls):
			raise ValueError('unknown control number; call read_screen first')
		return f'{self.controls[number - 1][1]} في {self.window.window_text()}'

	def target(self, number):
		self.describe(number)
		control, label = self.controls[number - 1]
		# Text fields change their label as they fill, so only other controls are compared.
		if control.element_info.control_type not in ('Edit', 'Document') and self.label(control) != label:
			raise ValueError('the screen changed; call read_screen again')
		self.window.set_focus()
		return control

	def click(self, number):
		self.target(number).click_input()
		return 'clicked'

	def type_text(self, number, text):
		self.target(number).click_input()
		self.keyboard.send_keys(escape_keys(text), with_spaces=True, with_newlines=True, with_tabs=True, pause=0.01)
		return f'typed {len(text)} characters'

	def press_key(self, key):
		if key.lower() not in KEYS:
			raise ValueError('allowed keys: ' + ', '.join(KEYS))
		if self.window is None:
			raise ValueError('call read_screen first')
		self.window.set_focus()
		self.keyboard.send_keys(KEYS[key.lower()])
		return 'pressed'
