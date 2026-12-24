# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The forms of a family on a phone: one signature for three children, answers with a photo, a correction, and who
sees nothing."""

import pytest
from playwright.sync_api import Browser, Locator, Page, expect
from test_camp_app import DOUBLE_THE_TEXT, assert_no_sideways_scroll, check_screen, open_tab, watch_errors

PARENT = "Camp Family"
CHILDREN = ("Anna", "Ethan", "Ella")
WAIVER, SWIMMING = "Flow Release", "Flow Swimming"
NAME = "Naomi Flowforms"
SUBMIT = "**/campit.form_page.submit_form"
# Everywhere that a browser can keep something for later.
READ_STORES = """async () => {
	const found = [...Object.entries(localStorage), ...Object.entries(sessionStorage)];
	for (const { name } of await indexedDB.databases()) found.push(name);
	for (const name of await caches.keys())
		for (const { url } of await (await caches.open(name)).keys()) if (url.includes("/api/")) found.push(url);
	return JSON.stringify([...found, location.href, document.title]);
}"""


@pytest.fixture
def forms(password, run_on_site):
	"""{first name or title of a form: record} in campit/tests/flow_forms.py, new for each test."""
	yield run_on_site("campit.tests.flow_forms.make")
	run_on_site("campit.tests.flow_forms.remove")


@pytest.fixture
def read_sent(forms, run_on_site):
	"""What the camp has of a form: {first name: [[the typed name, the size of each photo]]}."""
	return lambda title: run_on_site("campit.tests.flow_forms.read_responses", form=forms[title]) or {}


def get_card(page: Page, child: str) -> Locator:
	return page.get_by_role("region", name=child, exact=True)


def open_form(page: Page, child: str, title: str):
	open_tab(page, "Forms")
	get_card(page, child).get_by_role("link", name=title).tap()
	expect(page.locator("main h1")).to_have_text(title)


def tap(page: Page, name: str):
	page.get_by_role("button", name=name, exact=True).tap()


def sign(page: Page):
	page.get_by_label("Your full name").fill(NAME)
	page.get_by_label("I agree").check()
	tap(page, "Sign")


def lose_first_answer(page: Page, address: str):
	"""The server gets the first request to *address*, and its answer does not come back."""

	def lose(route):
		route.fetch()
		route.abort()

	page.route(address, lose, times=1)


def make_photo(browser: Browser, width: int, height: int) -> dict:
	"""A picture as large as those of a phone."""
	page = browser.new_page(viewport={"width": width, "height": height})
	photo = page.screenshot(type="jpeg")
	page.close()
	return {"name": "card.jpg", "mimeType": "image/jpeg", "buffer": photo}


def expect_nothing_kept(page: Page, *words: str):
	kept = page.evaluate(READ_STORES)
	assert not [word for word in ("/api/", *words) if word in kept], kept


@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
def test_a_parent_signs_once_for_three_children(open_phone, read_sent, color_scheme, width):
	page = open_phone(PARENT, color_scheme, width)
	errors = watch_errors(page)
	open_tab(page, "Home")
	page.get_by_role("link", name="Forms to do: 2 for Anna Flowforms").tap()
	expect(page.locator("main h1")).to_have_text("Forms")
	check_screen(page)

	get_card(page, "Anna").get_by_role("link", name=WAIVER).tap()
	expect(page.locator("main h1")).to_be_focused()
	for child in CHILDREN:
		expect(page.get_by_role("checkbox", name=child)).to_be_checked()
	check_screen(page)
	tap(page, "Sign")
	expect(page.get_by_label("Your full name")).to_be_focused()
	expect(page.get_by_text("Please type your full name.")).to_be_visible()
	check_screen(page)
	assert read_sent(WAIVER) == {}

	sign(page)
	expect(page.get_by_text("Signed for Anna, Ella, and Ethan.")).to_be_visible()
	for child in CHILDREN:
		expect(get_card(page, child).get_by_role("link", name=WAIVER)).to_contain_text("Done")
		expect(get_card(page, child)).to_contain_text("1 to do")
	assert read_sent(WAIVER) == {child: [[NAME]] for child in CHILDREN}
	assert errors == []


def test_a_parent_signs_for_one_child_only(open_phone, read_sent):
	page = open_phone(PARENT)
	open_form(page, "Anna", WAIVER)
	for child in CHILDREN:
		page.get_by_role("checkbox", name=child).uncheck()
	sign(page)
	expect(page.get_by_text("Tick at least one name.")).to_be_visible()
	expect(page.get_by_role("checkbox", name="Anna")).to_be_focused()

	page.get_by_role("checkbox", name="Ethan").check()
	tap(page, "Sign")
	expect(page.get_by_text("Signed for Ethan.")).to_be_visible()
	assert read_sent(WAIVER) == {"Ethan": [[NAME]]}


def test_a_lost_connection_signs_nothing_twice(open_phone, read_sent):
	page = open_phone(PARENT)
	open_form(page, "Anna", WAIVER)
	lose_first_answer(page, SUBMIT)
	sign(page)
	expect(page.get_by_role("alert")).to_have_text(
		"The connection was lost. Tap Sign again: nothing is sent twice."
	)
	expect(page.get_by_label("Your full name")).to_have_value(NAME)
	expect_nothing_kept(page, NAME)

	tap(page, "Sign")
	expect(page.locator("main h1")).to_have_text("Forms")
	assert read_sent(WAIVER) == {child: [[NAME]] for child in CHILDREN}


@pytest.mark.parametrize("color_scheme, width", [("light", 320), ("dark", 390)])
def test_an_answer_with_a_photo_and_its_correction(
	open_phone, forms, read_sent, run_on_site, browser, color_scheme, width
):
	page = open_phone(PARENT, color_scheme, width)
	errors = watch_errors(page)
	open_form(page, "Anna", SWIMMING)
	expect(page.get_by_text("For Anna, Flow Forms Week")).to_be_visible()
	tap(page, "Send")
	expect(page.locator("main .problems")).to_be_focused()
	check_screen(page)

	page.get_by_role("combobox", name="Can swim").tap()
	page.get_by_role("option", name="Yes").tap()
	card = page.get_by_role("group", name="Swim card")
	card.get_by_label("Choose a photo or PDF").set_input_files(make_photo(browser, 2400, 1800))
	expect(card.get_by_role("button", name="Remove")).to_be_visible()
	expect(page.get_by_text("Please answer this question.")).to_have_count(0)
	tap(page, "Send")
	expect(page.get_by_text("Sent for Anna.")).to_be_visible()
	expect(get_card(page, "Anna").get_by_role("link", name=SWIMMING)).to_contain_text("Done")
	expect(get_card(page, "Ethan").get_by_role("link", name=SWIMMING)).to_contain_text("Missing")

	note = "Please add the phone number."
	run_on_site("campit.tests.flow_forms.send_back", form=forms[SWIMMING], person=forms["Anna"], note=note)
	open_tab(page, "Forms")
	item = get_card(page, "Anna").get_by_role("link", name=SWIMMING)
	expect(item).to_contain_text("Needs Correction")
	expect(item).to_contain_text(note)
	check_screen(page)
	item.tap()
	expect(page.get_by_text(note)).to_be_visible()
	expect(page.get_by_role("combobox", name="Can swim")).to_have_text("Yes")
	expect(card.get_by_role("button", name="Remove")).to_be_visible()
	check_screen(page)
	page.get_by_label("Phone of the swim teacher").fill("+1 555 010 0142")
	tap(page, "Send")
	expect(item).to_contain_text("Done")

	assert read_sent(SWIMMING) == {"Anna": [[None, [1600, 1200]]] * 2}
	assert errors == []


@pytest.mark.parametrize("width", [390, 320])
def test_the_screens_fit_with_text_at_200_percent(open_phone, forms, width):
	page = open_phone(PARENT, width=width)
	open_tab(page, "Forms")
	page.evaluate(DOUBLE_THE_TEXT)
	assert_no_sideways_scroll(page)
	for title in (WAIVER, SWIMMING):
		open_form(page, "Anna", title)
		page.evaluate(DOUBLE_THE_TEXT)
		assert_no_sideways_scroll(page)


def test_who_must_not_collect_a_child_sees_nothing_of_it(open_phone, forms, read_sent, run_on_site):
	page = open_phone(PARENT)
	open_form(page, "Anna", WAIVER)
	address = page.url
	run_on_site("campit.tests.flow_forms.restrict", person=forms["Anna"])

	sign(page)
	expect(page.get_by_role("alert")).to_be_visible()
	assert read_sent(WAIVER) == {}

	page.goto(address)
	expect(page.get_by_role("alert")).to_be_visible()
	expect(page.get_by_text("Anna")).to_have_count(0)
	open_form(page, "Ella", WAIVER)
	expect(page.get_by_role("checkbox", name="Ethan")).to_be_checked()
	expect(page.get_by_text("Anna")).to_have_count(0)
	for tab in ("Forms", "Home"):
		open_tab(page, tab)
		expect(page.get_by_text("Ella").first).to_be_visible()
		expect(page.get_by_text("Anna")).to_have_count(0)
