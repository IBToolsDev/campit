# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The link at the end of a message on a phone: it asks first, and one tap stops the emails."""

import pytest
from conftest import fits_the_screen, get_accessibility_faults
from playwright.sync_api import expect

QUESTION = "Stop emails about Camp Updates?"
ANSWER = "These emails have stopped"


@pytest.fixture
def link(run_on_site):
	yield run_on_site("campit.tests.flow_unsubscribe.make")["link"]
	run_on_site("campit.tests.flow_unsubscribe.remove")


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_one_tap_stops_the_emails(open_guest, link, color_scheme):
	page = open_guest(color_scheme)
	for _look in range(2):
		# Opening it, as a mail scanner does, changes nothing.
		page.goto(link)
		expect(page.get_by_role("heading", level=1, name=QUESTION)).to_be_visible()
	assert get_accessibility_faults(page) == []
	assert fits_the_screen(page)

	page.get_by_role("button", name="Stop these emails").click()
	expect(page.get_by_role("heading", level=1, name=ANSWER)).to_be_focused()
	assert get_accessibility_faults(page) == []
	assert fits_the_screen(page)

	page.reload()
	expect(page.get_by_role("heading", level=1, name=ANSWER)).to_be_visible()
	expect(page.get_by_role("button", name="Stop these emails")).to_be_hidden()


def test_a_parent_who_is_signed_in_can_use_it_too(open_phone, link):
	page = open_phone("Camp Family")
	page.goto(link)
	page.get_by_role("button", name="Stop these emails").click()
	expect(page.get_by_role("heading", level=1, name=ANSWER)).to_be_visible()


def test_a_changed_link_shows_that_there_is_nothing(open_guest, link):
	page = open_guest()
	response = page.goto(link.replace("Updates", "Promotions"))
	assert response.status == 404
	expect(page.get_by_role("heading", level=1, name="This page is not here")).to_be_visible()


def test_a_phone_without_internet_says_so(open_guest, link):
	page = open_guest()
	page.goto(link)
	page.context.set_offline(True)
	page.get_by_role("button", name="Stop these emails").click()
	expect(page.get_by_role("alert")).to_have_text("There is no internet connection.")
