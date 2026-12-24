# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What every flow test starts from: the site, the flow users, a phone for each, and what must never happen.

The tests run outside the site, against its address. They make and remove their users with
campit/tests/flow_users.py through a bench command.
"""

import json
import os
import secrets
import shlex
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Page, sync_playwright

PHONE = {"width": 390, "height": 844}
AXE = Path(__file__).parents[1] / "frontend/node_modules/axe-core/axe.min.js"
WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]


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
def open_phone(browser, site_url, sign_in):
	"""A phone on which a flow user is signed in, or a guest with None. The test fails if a page asks another host
	for anything.
	"""
	contexts, elsewhere = [], []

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
		return context.new_page()

	yield open_phone
	for context in contexts:
		context.close()
	assert not elsewhere, f"Pages asked other hosts for: {elsewhere}"


def get_email(name: str) -> str:
	return f"flow-{name.lower().replace(' ', '-')}@example.com"


@pytest.fixture
def open_guest(browser, site_url):
	"""A phone on which nobody is signed in."""
	contexts = []

	def open_guest(color_scheme: str = "light", width: int = PHONE["width"]) -> Page:
		context = browser.new_context(
			base_url=site_url,
			viewport={**PHONE, "width": width},
			is_mobile=True,
			has_touch=True,
			color_scheme=color_scheme,
		)
		contexts.append(context)
		return context.new_page()

	yield open_guest
	for context in contexts:
		context.close()


def fits_the_screen(page: Page) -> bool:
	return page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def get_accessibility_faults(page: Page) -> list[str]:
	"""What axe finds on the page against WCAG 2.2 AA, one line for each rule."""
	if not AXE.exists():
		pytest.fail("axe-core is missing: run yarn install in the app.")
	# Colors are wrong while a page fades in.
	page.evaluate("() => Promise.all(document.getAnimations().map((a) => a.finished.catch(() => null)))")
	page.evaluate(AXE.read_text())
	violations = page.evaluate(
		"async (tags) => (await axe.run(document, {runOnly: {type: 'tag', values: tags}})).violations",
		WCAG_TAGS,
	)
	return [f"{v['id']}: {v['help']} at {[n['target'] for n in v['nodes']]}" for v in violations]
