# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Someone applies to serve on a phone, a referee answers without an account, and the Staff screen follows it until
the first camp week.
"""

import re
from urllib.parse import urlsplit

import pytest
from conftest import find_money
from playwright.sync_api import Page, expect
from test_camp_app import DOUBLE_THE_TEXT, assert_no_sideways_scroll, check_screen, watch_errors
from test_forms import sign, tap

REFEREE = "flow-referee@example.com"
LINK = re.compile(r"https?://\S+/camp/reference/[0-9a-f]+")
CHECK, AGREEMENT, WEEK = "Flow Check", "Flow Agreement", "Flow Camp Staff"
REFUSED = "Please call the camp."


@pytest.fixture
def staff(password, run_on_site):
	"""Call a function of campit/tests/flow_staff.py, whose forms and camp week are new for each test."""

	def call(method: str, **kwargs):
		return run_on_site(f"campit.tests.flow_staff.{method}", **kwargs)

	call("make")
	yield call
	call("remove")


def apply(page: Page):
	page.goto("/camp/apply")
	page.get_by_role("link", name="Apply to serve").tap()
	page.get_by_label("Birth date").fill("2000-05-04")
	check_screen(page)
	tap(page, "Continue")

	question = page.get_by_label("What did you do at a camp?")
	expect(question).to_be_visible()
	check_screen(page)
	tap(page, "Continue")
	expect(page.locator("main .problems")).to_be_focused()
	question.fill("I washed the dishes for two summers.")
	tap(page, "Continue")

	page.get_by_label("Full name").fill("Paul Whitfield")
	page.get_by_label("Email address").fill(REFEREE)
	page.get_by_label("How do you know each other?").fill("He is my pastor")
	check_screen(page)
	tap(page, "Send application")
	expect(page.get_by_role("heading", name="We have your application")).to_be_visible()


def answer(page: Page, email: str):
	"""What the referee does with the link in *email*."""
	page.goto(urlsplit(LINK.search(email)[0]).path)
	expect(page.get_by_role("heading", level=1, name="A reference for Micah Flowstaff")).to_be_visible()
	check_screen(page)
	page.get_by_label("How long have you known them?").fill("Ten years")
	page.get_by_label("Would you let them look after your child?").select_option("Yes")
	tap(page, "Send the answers")
	expect(page.get_by_role("heading", level=1, name="Thank you.")).to_be_focused()
	check_screen(page)


def get_item(page: Page, label: str):
	return page.get_by_role("region", name="Before camp").get_by_role("listitem").filter(has_text=label)


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_from_the_application_to_the_first_camp_week(open_phone, staff, run_on_site, color_scheme):
	page = open_phone("New Family", color_scheme)
	errors = watch_errors(page)
	apply(page)
	expect(page.get_by_role("navigation").get_by_text("Staff", exact=True)).to_be_visible()
	expect(page.get_by_role("listitem").filter(has_text="Paul Whitfield")).to_contain_text("Waiting")
	check_screen(page)

	[email] = run_on_site("campit.tests.flow_season.get_emails")[REFEREE]
	assert "Micah Flowstaff" in email["text"]
	assert "dishes" not in email["text"]
	assert find_money(str(email)) == []
	answer(open_phone(None, color_scheme), email["text"])
	assert staff("read_reference") == {
		"How long have you known them?": "Ten years",
		"Would you let them look after your child?": "Yes",
	}
	page.reload()
	expect(page.get_by_role("listitem").filter(has_text="Paul Whitfield")).to_contain_text("Answered")
	expect(page.get_by_text("Ten years")).to_have_count(0)

	staff("hire")
	page.reload()
	expect(page.get_by_role("heading", name="You are on the staff")).to_be_visible()
	weeks = page.get_by_role("region", name="Your camp weeks")
	expect(weeks).to_contain_text(WEEK)
	expect(weeks).to_contain_text("Counselor")
	expect(get_item(page, CHECK)).to_contain_text("Needed")
	expect(get_item(page, CHECK).get_by_role("link")).to_have_count(0)
	check_screen(page)

	page.goto("/camp/family")
	page.get_by_role("button", name=re.compile("^Micah")).tap()
	expect(page.get_by_text("To change this birth date, please call the camp.")).to_be_visible()
	expect(page.get_by_label("Birth date")).to_have_count(0)
	check_screen(page)
	page.goto("/camp/serve")

	get_item(page, AGREEMENT).get_by_role("link").tap()
	sign(page)
	expect(page.get_by_text("Signed for Micah.")).to_be_visible()
	staff("record_checks", status="Requested")
	page.goto("/camp/serve")
	expect(get_item(page, CHECK)).to_contain_text("The camp is working on it")
	expect(get_item(page, AGREEMENT)).to_have_count(0)

	staff("record_checks", status="Cleared")
	page.reload()
	expect(page.get_by_text("Everything is done")).to_be_visible()
	check_screen(page)

	staff("place_in_a_later_season")
	for address in ("/camp/serve", "/camp/forms"):
		page.goto(address)
		item = page.get_by_role("listitem").filter(has_text="Health form").filter(has_text="Opens on")
		expect(item).to_be_visible()
		expect(item.get_by_role("link")).to_have_count(0)
		expect(page.get_by_text("Everything is done")).to_have_count(0)
		expect(page.get_by_text("Ready for camp")).to_have_count(0)
		check_screen(page)
	assert errors == []


@pytest.mark.parametrize("width", [390, 320])
def test_someone_who_is_not_cleared_reads_that_they_should_call(open_phone, staff, width):
	page = open_phone("New Family", width=width)
	apply(page)
	staff("hire")
	staff("record_checks", status="Cleared")
	staff("record_checks", status="Not Cleared")
	for address, place in (("/camp/serve", "Before camp"), ("/camp/forms", "Micah")):
		page.goto(address)
		item = page.get_by_role("region", name=place).get_by_role("listitem").filter(has_text=CHECK)
		expect(item).to_contain_text(REFUSED)
		expect(page.get_by_text("Everything is done")).to_have_count(0)
		expect(page.get_by_text("Ready for camp")).to_have_count(0)
		expect(page.get_by_text("Not Cleared")).to_have_count(0)
		check_screen(page)
		page.evaluate(DOUBLE_THE_TEXT)
		assert_no_sideways_scroll(page)


def test_a_reference_link_that_is_wrong_tells_nothing(open_phone, staff):
	page = open_phone(None)
	page.goto(f"/camp/reference/{'0' * 40}")
	expect(page.get_by_role("heading", level=1, name="This link has ended.")).to_be_visible()
	check_screen(page)
