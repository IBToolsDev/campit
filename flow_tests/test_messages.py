# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A message in the office: once it is on its way nobody changes it, and until then the office can take it back."""

import pytest
from playwright.sync_api import Page, expect


@pytest.fixture
def messages(password, run_on_site):
	yield run_on_site("campit.tests.flow_messages.make")
	run_on_site("campit.tests.flow_messages.remove")


def open_message(open_phone, name: str) -> Page:
	page = open_phone("Camp Office", width=1300)
	page.goto(f"/desk/cmp-message/{name}")
	# The form asks for this after it is drawn.
	expect(get_field(page, "who_gets_it")).to_contain_text("Lydia Flowmessage")
	return page


def get_field(page: Page, name: str):
	return page.locator(f'.form-layout:visible [data-fieldname="{name}"]')


def test_the_office_takes_a_message_back_and_changes_it(open_phone, messages):
	page = open_message(open_phone, messages["Scheduled"])
	expect(get_field(page, "subject").locator("input")).to_be_hidden()
	expect(page.get_by_role("button", name="Save", exact=True)).to_be_hidden()

	page.get_by_role("button", name="Back to Draft").click()
	get_field(page, "subject").locator("input").fill("Another day")
	expect(page.get_by_role("button", name="Save", exact=True)).to_be_visible()
	expect(page.get_by_role("button", name="Send", exact=True)).to_be_visible()


def test_a_sent_message_goes_to_those_who_came_later(open_phone, messages):
	page = open_message(open_phone, messages["Sent"])
	expect(get_field(page, "subject").locator("input")).to_be_hidden()
	expect(page.get_by_role("button", name="Save", exact=True)).to_be_hidden()
	expect(page.get_by_role("button", name="Send to the Others")).to_be_visible()
