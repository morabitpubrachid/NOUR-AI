"""A visible browser the agent can read and operate (pip install playwright).

It keeps its own profile under the NOUR folder: sign in there yourself once and it stays signed in. Your normal
browser profile and saved passwords are not touched.
"""

import os
from urllib.parse import urlsplit

SELECTOR = 'a[href], button, input, textarea, select, [role=button], [role=link], [contenteditable=true]'
DESCRIBE = """e => {
	const box = e.getBoundingClientRect(), style = getComputedStyle(e);
	if (!box.width || !box.height || style.visibility === 'hidden' || e.type === 'password' || e.type === 'hidden') return null;
	const words = e.innerText || e.getAttribute('aria-label') || e.placeholder || e.value || e.name || e.title || '';
	return e.tagName.toLowerCase() + (e.type ? '[' + e.type + ']' : '') + ' "' + words.trim().replace(/\\s+/g, ' ').slice(0, 60) + '"';
}"""


class Browser:
	def __init__(self, profile, headless=False):
		from playwright.sync_api import sync_playwright

		self.playwright = sync_playwright().start()
		channels = [os.environ['NOUR_BROWSER_CHANNEL']] if os.environ.get('NOUR_BROWSER_CHANNEL') else ['chrome', 'msedge', None]
		error = None
		for channel in channels:
			try:
				self.context = self.playwright.chromium.launch_persistent_context(
					str(profile), channel=channel, headless=headless
				)
				break
			except Exception as failure:
				error = failure
		else:
			self.playwright.stop()
			raise error
		self.context.set_default_timeout(15000)
		self.controls = []

	@property
	def page(self):
		# Links often open a new tab; work in the newest one.
		return self.context.pages[-1] if self.context.pages else self.context.new_page()

	def open(self, url):
		parts = urlsplit(url)
		if parts.scheme not in ('http', 'https'):
			raise ValueError('only http and https links can be opened')
		# NOUR's own page must stay out of reach, or the model could approve its own actions.
		if parts.port == 8787:
			raise ValueError('the NOUR page cannot be opened by the agent')
		self.page.goto(url, wait_until='domcontentloaded')
		return self.read()

	def read(self):
		page = self.page
		self.controls, lines = [], []
		for element in page.query_selector_all(SELECTOR):
			label = element.evaluate(DESCRIBE)
			if label:
				self.controls.append((element, label))
				lines.append(f'{len(self.controls)}. {label}')
			if len(self.controls) >= 40:
				break
		text = page.inner_text('body')[:600]
		return f'Page: {page.title()} ({page.url[:150]})\n' + '\n'.join(lines)[:1200] + f'\nText: {text}'

	def describe(self, number):
		if not 1 <= number <= len(self.controls):
			raise ValueError('unknown element number; call browser_read first')
		return f'{self.controls[number - 1][1]} — {self.page.url[:100]}'

	def target(self, number):
		self.describe(number)
		element, label = self.controls[number - 1]
		if element.evaluate(DESCRIBE) != label:
			raise ValueError('the page changed; call browser_read again')
		return element

	def click(self, number):
		self.target(number).click()
		self.page.wait_for_load_state('domcontentloaded')
		return 'clicked'

	def type_text(self, number, text):
		self.target(number).fill(text)
		return f'typed {len(text)} characters'

	def screenshot(self):
		return self.page.screenshot(type='jpeg', quality=70)

	def close(self):
		self.context.close()
		self.playwright.stop()
