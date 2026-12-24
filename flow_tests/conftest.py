# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What every flow test starts from: the site, the flow users, a phone for each, and what must never happen.

The tests run outside the site, against its address. They make and remove their users with
campit/tests/flow_users.py through a bench command.
"""

import json
import os
import re
import secrets
import shlex
import subprocess
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import BrowserContext, Page, sync_playwright

PHONE = {"width": 390, "height": 844}
AXE = Path(__file__).parents[1] / "frontend/node_modules/axe-core/axe.min.js"
WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]
# A currency sign, or a word that only a camp with payments needs.
MONEY = re.compile(
	r"[$€£¥]|\b(?:prices?|pay|pays|paying|paid|unpaid|payments?|money|costs?|fees?|amounts?|balances?|deposits?"
	r"|discounts?|refund(?:s|ed)?|checkout|invoices?|receipts?)\b",
	re.IGNORECASE,
)
# Tells the test each text that a page shows, also one that is gone a moment later. The office pages have more
# words, and test_free_mode.py walks over them.
TELL_TEXT = """
let told;
new MutationObserver(() => {
	const text = document.body?.innerText;
	if (!text || text === told || window.location.pathname.startsWith("/desk")) return;
	told = text;
	window.tellText(text);
}).observe(document, { subtree: true, childList: true, characterData: true, attributes: true });
"""


def pytest_addoption(parser):
	parser.addoption(
		"--site-url",
		default=os.environ.get("CAMPIT_SITE_URL"),
		help="Address of the test site, such as http://campit-test.localhost:8000",
	)
	parser.addoption(
		"--site-command",
		default=os.environ.get("CAMPIT_SITE_COMMAND"),
		help='Command that runs a bench command on that site. Default: "bench --site <host of the address>"',
	)


@pytest.fixture(scope="session")
def site_url(request) -> str:
	url = request.config.getoption("--site-url")
	if not url:
		pytest.exit("Give the address of a test site with --site-url or CAMPIT_SITE_URL.", returncode=4)
	return url.rstrip("/")


@pytest.fixture(scope="session")
def run_on_site(request, site_url):
	"""Call a function on the site, and return its answer when that is a dictionary."""
	command = request.config.getoption("--site-command") or f"bench --site {urlsplit(site_url).hostname}"

	def run(method: str, **kwargs):
		arguments = ["execute", method, *(["--kwargs", repr(kwargs)] if kwargs else [])]
		done = subprocess.run([*shlex.split(command), *arguments], capture_output=True, text=True)
		if done.returncode:
			pytest.exit(f"{method} failed on the site:\n{done.stdout}{done.stderr}", returncode=4)
		answer = done.stdout.strip().rpartition("\n")[2]
		return json.loads(answer) if answer.startswith("{") else None

	return run


@pytest.fixture(scope="session")
def password(run_on_site):
	"""The flow users, for as long as the tests run."""
	password = secrets.token_urlsafe(24)
	run_on_site("campit.tests.flow_users.make", password=password)
	yield password
	run_on_site("campit.tests.flow_users.remove")


@pytest.fixture
def weeks(password, run_on_site):
	"""{title: name} of the camp weeks in campit/tests/flow_camp.py, new for each test."""
	yield run_on_site("campit.tests.flow_camp.make")
	run_on_site("campit.tests.flow_camp.remove")


@pytest.fixture
def season(password, run_on_site):
	"""{title: name} of the camp weeks and {code, group} of the church group in campit/tests/flow_season.py, new for
	each test. The test fails if it leaves a record of money.
	"""
	yield run_on_site("campit.tests.flow_season.make")
	money = run_on_site("campit.tests.flow_season.get_money")
	run_on_site("campit.tests.flow_season.remove")
	assert not money, f"A free camp has {money}"


@pytest.fixture(scope="session")
def browser():
	with sync_playwright() as playwright:
		browser = playwright.chromium.launch()
		yield browser
		browser.close()


@pytest.fixture(scope="session")
def sign_in(browser, site_url, password):
	"""The session of a flow user (a role or a role profile) and the page that Frappe sends them to."""
	sessions = {}

	def sign_in(name: str) -> tuple[dict, str]:
		if name not in sessions:
			context = browser.new_context(base_url=site_url)
			answer = context.request.post("/api/method/login", form={"usr": get_email(name), "pwd": password})
			assert answer.ok, f"{name} could not sign in: {answer.status} {answer.text()}"
			sessions[name] = (context.storage_state(), answer.json()["home_page"])
			context.close()
		return sessions[name]

	return sign_in


@pytest.fixture
def may_show_money() -> bool:
	"""False in a free camp. test_money.py says when its camp takes money."""
	return False


@pytest.fixture
def open_phone(browser, site_url, sign_in, may_show_money):
	"""A phone on which a flow user is signed in, or a guest with None. The test fails if a page asks another host
	for anything, or if a free camp shows money.
	"""
	contexts, elsewhere, money = [], [], []

	def block_other_hosts(route):
		if urlsplit(route.request.url).netloc == urlsplit(site_url).netloc:
			route.fallback()
		else:
			elsewhere.append(route.request.url)
			route.abort()

	def open_phone(name: str | None, color_scheme: str = "light", width: int = PHONE["width"]) -> Page:
		context = browser.new_context(
			base_url=site_url,
			storage_state=sign_in(name)[0] if name else None,
			viewport={**PHONE, "width": width},
			is_mobile=True,
			has_touch=True,
			color_scheme=color_scheme,
		)
		contexts.append(context)
		context.route("**/*", block_other_hosts)
		if not may_show_money:
			watch_money(context, money)
		return context.new_page()

	yield open_phone
	for context in contexts:
		context.close()
	assert not elsewhere, f"Pages asked other hosts for: {elsewhere}"
	assert not money, f"A free camp shows money: {set(money)}"


@pytest.fixture
def open_guest(open_phone):
	"""A phone on which nobody is signed in."""
	return partial(open_phone, None)


def watch_money(context: BrowserContext, found: list[str]):
	"""Add each word about money that a page of *context* shows to *found*, with the address of the page."""

	def read(source: dict, text: str):
		found.extend(f"{word} at {source['page'].url}" for word in find_money(text))

	context.expose_binding("tellText", read)
	context.add_init_script(TELL_TEXT)


def find_money(text: str) -> list[str]:
	return MONEY.findall(text)


def get_email(name: str) -> str:
	return f"flow-{name.lower().replace(' ', '-')}@example.com"


def fits_the_screen(page: Page) -> bool:
	return page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def get_accessibility_faults(page: Page, part: str = "html") -> list[str]:
	"""What axe finds on the page, or in the *part* of it that is ours, against WCAG 2.2 AA, one line for each rule."""
	if not AXE.exists():
		pytest.fail("axe-core is missing: run yarn install in the app.")
	# Colors are wrong while a page fades in.
	page.evaluate("() => Promise.all(document.getAnimations().map((a) => a.finished.catch(() => null)))")
	page.evaluate(AXE.read_text())
	violations = page.evaluate(
		"async ([part, tags]) => (await axe.run(part, {runOnly: {type: 'tag', values: tags}})).violations",
		[part, WCAG_TAGS],
	)
	return [f"{v['id']}: {v['help']} at {[n['target'] for n in v['nodes']]}" for v in violations]
