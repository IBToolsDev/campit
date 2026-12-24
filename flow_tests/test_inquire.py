# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A youth pastor asks the camp for places on a phone, from the page of a camp week."""

import pytest
from playwright.sync_api import expect
from test_camp_app import check_screen, watch_errors

WEEK = "Flow Week Junior"
PLEASE_ANSWER = "Please answer this question."


@pytest.fixture(autouse=True)
def week(run_on_site):
	run_on_site("campit.tests.flow_inquiries.make")
	yield
	run_on_site("campit.tests.flow_inquiries.remove")


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_a_group_asks_for_places(open_phone, run_on_site, color_scheme):
	page = open_phone(None, color_scheme)
	errors = watch_errors(page)
	page.goto("/camp/sessions")
	page.get_by_role("link", name=WEEK).tap()
	page.get_by_role("link", name="Bringing a group? Ask us for places.").tap()
	expect(page.get_by_role("heading", level=1)).to_have_text("Bring a group")
	expect(page.get_by_label("Camp week").locator("option:checked")).to_contain_text(WEEK)
	check_screen(page)

	for label, text in {
		"Your name": "Sam Hill",
		"Email": "flow-group@example.com",
		"Church or group": "Hill Chapel",
		"Phone": "+1 555 010 0123",
		"How many campers, about?": "30",
	}.items():
		page.get_by_label(label).fill(text)
	expect(page.get_by_label("Name of the cook")).to_be_hidden()
	page.get_by_label("We bring our own cook").check()
	page.get_by_label("Name of the cook").fill("Ruth")
	page.get_by_role("button", name="Send the request").tap()
	expect(page.get_by_role("heading", level=1, name="Thank you")).to_be_focused()
	check_screen(page)
	assert errors == []

	response = run_on_site("campit.tests.flow_inquiries.get_response")
	assert response == {
		"week": WEEK,
		"organization": "Hill Chapel",
		"phone": "+1 555 010 0123",
		"group_size": "30",
		"has_cook": "Yes",
		"cook": "Ruth",
	}


def test_each_mistake_shows_at_its_question(open_phone):
	page = open_phone(None, width=320)
	page.goto("/camp/inquire")
	expect(page.get_by_label("Camp week")).to_have_value("")
	page.get_by_label("Your name").fill("Sam Hill")
	page.get_by_label("Email").fill("sam@example")
	send = page.get_by_role("button", name="Send the request")
	send.tap()
	expect(page.get_by_text("Enter an email address, such as anna@example.com.")).to_be_visible()
	expect(page.get_by_label("Email")).to_be_focused()

	page.get_by_label("Email").fill("flow-group@example.com")
	page.get_by_label("How many campers, about?").fill("many")
	send.tap()
	expect(page.get_by_text(PLEASE_ANSWER)).to_have_count(2)
	expect(page.get_by_text("Please enter a whole number.")).to_be_visible()
	expect(page.get_by_label("Church or group")).to_be_focused()
	check_screen(page)


def test_someone_who_is_signed_in_can_ask_too(open_phone):
	page = open_phone("Camp Family")
	page.goto("/camp/inquire")
	page.get_by_label("Your name").fill("Sam Hill")
	page.get_by_label("Email").fill("flow-group@example.com")
	page.get_by_role("button", name="Send the request").tap()
	expect(page.get_by_text(PLEASE_ANSWER)).to_have_count(3)
