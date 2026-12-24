# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""From one season to the next, on the screens: the office closes the season, says thank you, copies the camp week and
invites the family, and the family comes back from the link in the email and does the forms again."""

import re

import pytest
from conftest import find_money, get_email
from playwright.sync_api import Page, expect
from test_cabins import NO_SOCKET
from test_camp_app import open_tab, watch_errors
from test_copy_season import copy, open_dialog, open_list
from test_forms import get_card, open_form, sign, tap
from test_register import DONE, REVIEW, WEEKS, Family
from test_register_again import INHALER, SWIMMING, WAIVER, get_week
from test_season_close import REPORT, get_field, tap_thank_you

FLOW_NEXT = "campit.tests.flow_next_season"
OFFICE, NAME = "Camp Office", "Ruth Flowfamily"
NOTHING_LEFT = "Nothing is left for you to close."


@pytest.fixture
def may_show_money(request) -> bool:
	return "Pay at Camp" in request.node.name


@pytest.fixture
def make_camp(password, run_on_site):
	"""Make the camp of campit/tests/flow_next_season.py with a payment mode. Gives {anna, volunteer, incident}."""
	yield lambda mode: run_on_site(f"{FLOW_NEXT}.make", mode=mode)
	run_on_site(f"{FLOW_NEXT}.remove")


@pytest.fixture
def get_email_with(run_on_site):
	"""The email to the family with some words in its subject, as {subject, text}. It is there only once."""

	def get_email_with(words: str) -> dict[str, str]:
		emails = run_on_site("campit.tests.flow_season.get_emails")[get_email("Camp Family")]
		[email] = [email for email in emails if words in email["subject"]]
		assert not re.search("Anna|Ethan", email["text"]), email
		assert find_money(email["text"]) == []
		return email

	return get_email_with


def save(page: Page):
	page.get_by_role("button", name="Save", exact=True).click()
	expect(page.locator(".page-head:visible .indicator-pill", has_text="Not Saved")).to_have_count(0)


def close_the_season(page: Page, camp: dict[str, str], mode: str, run_on_site):
	"""Follow each link of Season Close, until the page is empty."""
	page.goto(REPORT, wait_until="domcontentloaded")
	page.get_by_role("link", name="Review the Incident").click()
	expect(page).to_have_url(re.compile(camp["incident"]))
	get_field(page, "status").locator("select").select_option("Reviewed")
	save(page)

	page.goto(REPORT, wait_until="domcontentloaded")
	page.get_by_role("link", name="Take the Gate Away").click()
	expect(page).to_have_url(re.compile(camp["volunteer"]))
	page.get_by_role("button", name="Take the Gate Away").click()
	page.get_by_role("dialog").get_by_role("button", name="Yes").click()
	expect(page.get_by_role("button", name="Let Them Work at the Gate")).to_be_visible()

	page.goto(REPORT, wait_until="domcontentloaded")
	if mode != "Free":
		expect(page.get_by_text("2 registrations are not paid in full")).to_be_visible()
		run_on_site(f"{FLOW_NEXT}.pay")
		page.reload(wait_until="domcontentloaded")
	expect_nothing_left(page)


def expect_nothing_left(page: Page):
	# Frappe hides a second note above the empty report.
	expect(page.get_by_text(NOTHING_LEFT).filter(visible=True)).to_have_count(1)


def send_message(page: Page):
	page.get_by_role("button", name="Send", exact=True).click()
	question = page.get_by_role("dialog").filter(has_text="Email this to 1 person now?")
	question.get_by_role("button", name="Yes").click()
	expect(page.locator(".form-message:visible")).to_contain_text(re.compile("on its way|was sent"))


def copy_and_publish(page: Page):
	open_list(page, "Flow Camp")
	dialog = open_dialog(page)
	expect(dialog.get_by_role("checkbox")).to_have_count(1)
	copy(dialog)
	page.locator(".result .list-row").get_by_role("link", name="Flow Camp").first.click()
	publish = get_field(page, "publish").get_by_role("checkbox")
	expect(publish).not_to_be_checked()
	publish.check()
	save(page)
	expect(page.locator(".page-head:visible")).to_contain_text("Open")


def write_invitation(page: Page):
	page.goto("/desk/cmp-message/new", wait_until="domcontentloaded")
	get_field(page, "send_to").locator("select").select_option("Returning Families")
	expect(get_field(page, "subject").locator("input")).to_have_value("{{ camp_name }} is open again")
	expect(get_field(page, "message").get_by_role("link", name="Register again")).to_be_visible()
	save(page)
	expect(get_field(page, "who_gets_it")).to_contain_text(f"Gets it: 1 person{NAME}")
	send_message(page)


def register_again(family: Family, link: str, mode: str, password: str):
	"""From the email to the end, with nothing to type but the password."""
	page = family.page
	page.goto(link)
	family.see("Sign in")
	family.sign_in("Camp Family", password)
	family.see(WEEKS)
	for child in ("Anna", "Ethan"):
		expect(get_week(family, child, "Flow Camp 20")).to_be_checked()
	family.tap("Continue")
	family.see(REVIEW)
	expect(page.get_by_text("From last time")).to_have_count(2)
	family.tap("Register now" if mode == "Free" else "Register, pay at camp")
	family.see(DONE)


def do_the_forms_of_anna(page: Page, person: str):
	open_form(page, "Anna", SWIMMING)
	expect(page.get_by_text("The dark")).to_be_visible()
	tap(page, "Nothing changed")
	expect(page.get_by_text("Sent for Anna.")).to_be_visible()
	open_form(page, "Anna", WAIVER)
	page.get_by_role("checkbox", name="Ethan").uncheck()
	sign(page)
	expect(page.get_by_text("Signed for Anna.")).to_be_visible()

	get_card(page, "Anna").get_by_role("link", name="Health form").tap()
	expect(page).to_have_url(re.compile(f"/health-form/{person}/again$"))
	expect(page.get_by_text(INHALER)).to_be_visible()
	for button in page.get_by_role("button", name="Still takes it").all():
		button.tap()
	page.get_by_label("I agree").check()
	page.get_by_label("Your full name").fill(NAME)
	tap(page, "Nothing changed")
	expect(page.get_by_text("The health form of Anna is finished.")).to_be_visible()


@pytest.mark.parametrize("mode", ["Free", "Pay at Camp"])
def test_a_camp_ends_its_season_and_a_family_comes_back(
	open_phone, make_camp, run_on_site, get_email_with, password, mode
):
	camp = make_camp(mode)
	office = open_phone(OFFICE, width=1280)
	errors = watch_errors(office)
	close_the_season(office, camp, mode, run_on_site)
	tap_thank_you(office)
	expect(get_field(office, "who_gets_it")).to_contain_text(NAME)
	send_message(office)
	get_email_with("Thank you")
	copy_and_publish(office)
	write_invitation(office)
	email = get_email_with("open again")
	[link] = re.findall(r"https?://[^/]+(/camp/register/[^\s)]+)", email["text"])

	page = open_phone(None)
	errors_of_the_family = watch_errors(page)
	register_again(Family(page), link, mode, password)
	do_the_forms_of_anna(page, camp["anna"])
	open_tab(page, "Home")
	expect(page.get_by_text("Register Again")).to_have_count(0)

	office.goto(REPORT, wait_until="domcontentloaded")
	expect_nothing_left(office)
	assert [error for error in errors + errors_of_the_family if not NO_SOCKET.search(error)] == []
