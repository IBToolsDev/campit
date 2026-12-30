# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""After the last camp week: the office closes what is open, says thank you and invites the families again, and a parent
says no to the invitation."""

import re

import pytest
from conftest import fits_the_screen, get_accessibility_faults
from playwright.sync_api import Page, expect
from test_cabins import NO_SOCKET
from test_camp_app import watch_errors

REPORT = "/desk/query-report/Camp%20Season%20Close"
OFFICE = "Camp Office"


@pytest.fixture
def last_season(password, run_on_site):
	"""{incident} of the season in campit/tests/flow_season_close.py, new for each test."""
	yield run_on_site("campit.tests.flow_season_close.make")
	run_on_site("campit.tests.flow_season_close.remove")


def get_field(page: Page, name: str):
	return page.locator(f'.form-layout:visible .frappe-control[data-fieldname="{name}"]')


def tap_thank_you(page: Page):
	button = page.get_by_role("button", name="Write the Thank You")
	if not button.is_visible():
		# On a narrow screen Frappe puts the buttons of a report into its menu.
		page.locator(".page-head:visible .menu-btn-group > button").click()
		button = page.get_by_role("menuitem", name="Write the Thank You")
	button.click()


@pytest.mark.parametrize("width", [1280, 390])
def test_the_office_closes_the_season_and_says_thank_you(open_phone, last_season, width):
	page = open_phone(OFFICE, width=width)
	errors = watch_errors(page)
	page.goto(REPORT, wait_until="domcontentloaded")
	link = page.get_by_role("link", name="Review the Incident")
	expect(link).to_be_visible(timeout=30_000)
	expect(link).to_have_attribute("href", f"/desk/cmp-incident/{last_season['incident']}")
	assert fits_the_screen(page)

	tap_thank_you(page)
	expect(page).to_have_url(re.compile("/cmp-message/CMSG-"))
	message = page.url.rpartition("/")[2]
	who = get_field(page, "who_gets_it")
	expect(who).to_contain_text(re.compile(r"Everyone This Season \(20\d\d\)"))
	expect(who).to_contain_text("Lydia Flowclose")
	expect(get_field(page, "message")).to_contain_text("we thank God for it")

	# A second tap opens the same one, also in a report that is still open.
	page.go_back()
	expect(link).to_be_visible()
	tap_thank_you(page)
	expect(page).to_have_url(re.compile(f"/cmp-message/{message}$"))
	assert [error for error in errors if not NO_SOCKET.search(error)] == []


def test_a_new_season_leads_to_what_is_still_open_in_the_one_before(open_phone, last_season, run_on_site):
	run_on_site("campit.tests.flow_season_close.begin_next_season")
	page = open_phone(OFFICE, width=390)
	page.goto(REPORT, wait_until="domcontentloaded")
	link = page.get_by_role("link", name=re.compile("Still open in 20"))
	expect(link).to_be_visible(timeout=30_000)
	expect(page.get_by_role("link", name="Review the Incident")).to_have_count(0)
	assert fits_the_screen(page)
	link.click()
	expect(page.get_by_role("link", name="Review the Incident")).to_be_visible(timeout=30_000)
	expect(link).to_have_count(0)


def test_the_office_invites_the_families_of_last_season(open_phone, last_season):
	page = open_phone(OFFICE, width=1280)
	page.goto("/desk/cmp-message/new", wait_until="domcontentloaded")
	send_to = get_field(page, "send_to").locator("select")
	expect(send_to).to_be_visible(timeout=30_000)
	send_to.select_option("Returning Families")
	expect(get_field(page, "purpose")).to_contain_text("Camp Promotions")
	expect(get_field(page, "purpose").locator("input")).to_be_hidden()
	# The one that was there before comes back.
	send_to.select_option("Everyone This Season")
	expect(get_field(page, "purpose").locator("input")).to_have_value("Camp Updates")
	send_to.select_option("Returning Families")
	# The first words are there, and somebody makes them their own.
	subject = get_field(page, "subject").locator("input")
	expect(subject).to_have_value("{{ camp_name }} is open again")
	expect(get_field(page, "message").get_by_role("link", name="Register again")).to_be_visible()
	subject.fill("Flowclose: camp is open")
	# Frappe loses a click on Save that comes in the same instant as the change of a field.
	get_field(page, "message").locator(".ql-editor[contenteditable=true]").focus()
	page.get_by_role("button", name="Save", exact=True).click()

	who = get_field(page, "who_gets_it")
	expect(who).to_contain_text("Returning Families (")
	expect(who).to_contain_text("Families who were here last season, unless they said no.")
	expect(who).to_contain_text("Lydia Flowclose")
	too_early = re.compile("No camp week of .* is open for registration yet")
	expect(page.locator(".form-message")).to_contain_text(too_early)

	page.get_by_role("button", name="Send", exact=True).click()
	question = page.get_by_role("dialog").filter(has_text="Email this to")
	question.get_by_role("button", name="Yes").click()
	again = page.get_by_role("dialog").filter(has_text=too_early)
	expect(again).to_contain_text("Do you want to send this message now?")
	expect(again.get_by_role("button", name="Send Anyway")).to_be_visible()
	again.get_by_role("button", name="No", exact=True).click()
	expect(page.get_by_role("button", name="Send", exact=True)).to_be_visible()


def test_a_parent_says_no_to_the_invitation(open_phone):
	page = open_phone("Camp Family")
	page.goto("/camp/family")
	button = page.get_by_role("button", name="Don't Invite Me")
	expect(button).to_be_visible()
	assert get_accessibility_faults(page) == []
	button.tap()
	expect(page.get_by_text("The camp will not invite you.")).to_be_visible()
	expect(button).to_have_count(0)

	page.reload()
	offers = page.get_by_role("switch", name="Email: Camp Promotions")
	expect(offers).not_to_be_checked()
	expect(button).to_have_count(0)

	# The invitation goes by the last answer, also by one about the news.
	news = page.get_by_role("switch", name="Email: Camp Updates")
	news.tap()
	expect(news).not_to_be_checked()
	news.tap()
	expect(button).to_be_visible()
	news.tap()
	expect(button).to_have_count(0)

	# What did not save goes back.
	page.route("**/campit.family.save_preferences", lambda route: route.abort())
	offers.tap()
	expect(page.get_by_text("This did not work.")).to_be_visible()
	expect(offers).not_to_be_checked()
