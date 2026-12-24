# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The season of a free camp from end to end: what a family or the office does in the browser, what the other
side then sees, and which emails wait to be sent, to whom and to nobody else.

The screens on their own have their tests in the other files.
"""

import re

import pytest
from conftest import find_money, get_email
from playwright.sync_api import Page, expect
from test_messages import get_field
from test_register import DONE, REVIEW, WEEKS, WHO, Family

FAMILY, NEIGHBOR, LEADER = (get_email(name) for name in ("Camp Family", "New Family", "Camp User"))
WEEK, OTHER_WEEK, FULL_WEEK = "Flow Camp 1", "Flow Camp 2", "Flow Camp Mini"
GROUP_WEEK = "Flow Camp Together"


@pytest.fixture
def register(season, run_on_site):
	"""Register a child without the screens. Returns the name of the registration."""

	def register(child: str, week: str) -> str:
		return run_on_site("campit.tests.flow_season.register", first_name=child, week=week)["name"]

	return register


@pytest.fixture
def read_mail(season, run_on_site):
	def read_mail() -> dict[str, list[str]]:
		"""{address: its emails}, of all emails that wait to be sent."""
		mail = {
			address: [f"{email['subject']}\n{email['text']}" for email in emails]
			for address, emails in (run_on_site("campit.tests.flow_season.get_emails") or {}).items()
		}
		assert find_money(str(mail)) == []
		return mail

	return read_mail


@pytest.fixture
def office(open_phone) -> Page:
	return open_phone("Camp Office", width=1300)


def press(office: Page, name: str):
	"""A button of the form, or else of the dialog in front of it."""
	place = office.locator(".modal.show")
	(place if place.count() else office).get_by_role("button", name=name, exact=True).click()


def expect_status(office: Page, status: str):
	expect(get_field(office, "status")).to_contain_text(status)


def open_dialog(office: Page, button: str):
	press(office, button)
	# Until then the dialog takes the focus away from whoever types.
	expect(office.locator(".modal.show input:visible").first).to_be_focused()


def choose(office: Page, field: str, text: str):
	"""Type *text* into the link field *field* of the dialog, and take what it offers."""
	place = office.locator(f'.modal.show [data-fieldname="{field}"]')
	place.locator("input").fill(text)
	place.get_by_role("option", name=text).first.click()


def expect_cards(page: Page, *cards: tuple[str, str, str]):
	"""Home shows these (child, camp week, status) and no other."""
	page.goto("/camp")
	articles = page.get_by_role("article")
	expect(articles).to_have_count(len(cards))
	for child, week, status in cards:
		expect(articles.filter(has_text=child).filter(has_text=week)).to_contain_text(status)


def cancel(page: Page, child: str, week: str):
	page.goto("/camp")
	page.get_by_role("button", name=f"Cancel registration of {child} Flowfamily for {week}").tap()
	page.get_by_role("radio", name="Our plans changed").tap()
	page.get_by_role("button", name="Cancel registration", exact=True).tap()
	expect(page.get_by_role("dialog")).to_have_count(0)


def test_two_children_in_two_camp_weeks_are_one_order_and_one_email(open_phone, season, read_mail):
	page = open_phone("Camp Family")
	family = Family(page)
	page.goto(f"/camp/register?session={season[WEEK]}")
	family.see(WHO)
	for child in ("Anna", "Ethan"):
		family.pick(child)
	family.tap("Continue")
	family.see(WEEKS)
	for child in ("Anna", "Ethan"):
		family.pick(OTHER_WEEK, child)
	family.tap("Continue")
	for child in ("Anna", "Ethan"):
		family.answer(child)
		family.tap("Continue")
	family.see(REVIEW)
	family.tap("Register now")
	family.see(DONE)

	mini = ("Anna", FULL_WEEK, "Confirmed")
	expect_cards(
		page,
		*((child, week, "Confirmed") for child in ("Anna", "Ethan") for week in (WEEK, OTHER_WEEK)),
		mini,
	)
	mail = read_mail()
	assert list(mail) == [FAMILY]
	[email] = mail[FAMILY]
	assert email.startswith("Your registration at")
	assert [email.count(text) for text in (WEEK, OTHER_WEEK, "Anna", "Ethan", "Confirmed")] == [1, 1, 2, 2, 4]


def test_a_place_that_a_family_gives_back_goes_to_who_waits_the_longest(open_phone, season, read_mail):
	page = open_phone("New Family")
	neighbor = Family(page)
	page.goto(f"/camp/register?session={season[FULL_WEEK]}")
	neighbor.see(WHO)
	neighbor.pick("Levi")
	neighbor.tap("Continue")
	neighbor.see(WEEKS)
	neighbor.tap("Continue")
	neighbor.see("Questions for Levi")
	neighbor.tap("Continue")
	neighbor.see(REVIEW)
	expect(page.get_by_text("Goes on the waitlist")).to_be_visible()
	neighbor.tap("Register now")
	neighbor.see("You are on the waitlist")
	[email] = read_mail()[NEIGHBOR]
	assert email.startswith("Levi Flowfamily: on the waitlist")

	cancel(open_phone("Camp Family"), "Anna", FULL_WEEK)
	expect_cards(page, ("Clara", FULL_WEEK, "Confirmed"), ("Levi", FULL_WEEK, "On the waitlist"))
	mail = read_mail()
	assert sorted(mail) == [FAMILY, NEIGHBOR]
	[email] = mail[FAMILY]
	assert f"The registration of Anna Flowfamily for {FULL_WEEK} is cancelled." in email
	[_, email] = mail[NEIGHBOR]
	assert f"there is a place for Clara Flowfamily in {FULL_WEEK}" in email
	assert "Levi" not in email


def test_the_office_approves_a_registration(open_phone, season, read_mail, run_on_site, office):
	week = {"doctype": "Cmp Session", "name": season[WEEK]}
	run_on_site("frappe.client.set_value", **week, fieldname="sign_up_requires_approval", value=1)
	page = open_phone("Camp Family")
	family = Family(page)
	page.goto(f"/camp/register?session={season[WEEK]}")
	family.get_to_review("Ethan")
	expect(page.get_by_text("The camp looks at it first")).to_be_visible()
	family.tap("Register now")
	family.see("The camp has your registration")
	[email] = read_mail()[FAMILY]
	assert "Pending: the camp looks at this first" in email

	office.goto(f"/desk/cmp-registration?status=Pending&event={season[WEEK]}")
	office.get_by_role("link", name="Ethan Flowfamily").first.click()
	press(office, "Approve")
	expect_status(office, "Confirmed")

	expect_cards(page, ("Ethan", WEEK, "Confirmed"), ("Anna", FULL_WEEK, "Confirmed"))
	mail = read_mail()
	assert list(mail) == [FAMILY]
	[_, email] = mail[FAMILY]
	assert "Confirmed" in email and "Pending" not in email


def test_the_office_takes_a_cancelled_registration_back(open_phone, register, read_mail, office):
	registration = register("Ethan", WEEK)
	page = open_phone("Camp Family")
	cancel(page, "Ethan", WEEK)
	expect_cards(page, ("Ethan", WEEK, "Cancelled"), ("Anna", FULL_WEEK, "Confirmed"))
	[email] = read_mail()[FAMILY]
	assert f"The registration of Ethan Flowfamily for {WEEK} is cancelled." in email

	office.goto(f"/desk/cmp-registration/{registration}")
	expect(get_field(office, "cancel_reason")).to_contain_text("Our plans changed")
	press(office, "Reinstate")
	expect_status(office, "Confirmed")

	expect_cards(page, ("Ethan", WEEK, "Confirmed"), ("Anna", FULL_WEEK, "Confirmed"))
	mail = read_mail()
	assert list(mail) == [FAMILY]
	[_, email] = mail[FAMILY]
	assert f"Ethan Flowfamily is registered for {WEEK} again." in email


def test_the_office_moves_a_camper_and_the_next_one_gets_the_place(open_phone, season, read_mail, office):
	office.goto(f"/desk/cmp-registration?status=Confirmed&event={season[FULL_WEEK]}")
	office.get_by_role("link", name="Anna Flowfamily").first.click()
	open_dialog(office, "Move to Another Camp Week")
	choose(office, "session", OTHER_WEEK)
	press(office, "Move")
	expect(office.get_by_text(f"Moved from {FULL_WEEK} to {OTHER_WEEK}.").first).to_be_visible()

	expect_cards(open_phone("Camp Family"), ("Anna", OTHER_WEEK, "Confirmed"))
	expect_cards(open_phone("New Family"), ("Clara", FULL_WEEK, "Confirmed"))
	mail = read_mail()
	assert sorted(mail) == [FAMILY, NEIGHBOR]
	[email] = mail[FAMILY]
	assert f"Anna Flowfamily is in another camp week now: {OTHER_WEEK}." in email
	[email] = mail[NEIGHBOR]
	assert f"there is a place for Clara Flowfamily in {FULL_WEEK}" in email


def test_a_family_joins_a_group_by_its_code(open_phone, season, read_mail):
	page = open_phone("Camp Family")
	family = Family(page)
	page.goto("/camp/register")
	family.see(WHO)
	family.tap("I have a group code")
	page.get_by_role("textbox", name="Group code").fill(season["code"])
	family.tap("Use this code")
	expect(page.get_by_role("dialog")).to_have_count(0)
	family.pick("Ethan")
	family.tap("Continue")
	family.see(WEEKS)
	family.pick(GROUP_WEEK, "Ethan")
	family.tap("Continue")
	family.see("Questions for Ethan")
	family.tap("Continue")
	family.see(REVIEW)
	expect(page.get_by_text("With Flow Chapel")).to_be_visible()
	family.tap("Register now")
	family.see(DONE)

	leader = open_phone("Camp User")
	leader.goto("/camp/group")
	comes = leader.get_by_role("region", name="Who comes")
	expect(comes.get_by_role("listitem")).to_have_count(1)
	expect(comes).to_contain_text(re.compile("Ethan Flowfamily.*Confirmed", re.DOTALL))
	mail = read_mail()
	assert list(mail) == [FAMILY]
	[email] = mail[FAMILY]
	assert GROUP_WEEK in email and "Ethan" in email


def test_the_office_registers_a_camper_from_a_phone_call(open_phone, season, read_mail, office):
	office.goto(f"/desk/cmp-session/{season[WEEK]}")
	open_dialog(office, "Register a Camper")
	choose(office, "household", "Flowfamily Next Door")
	choose(office, "attendee", "Levi Flowfamily")
	press(office, "Register")
	expect(office).to_have_url(re.compile("/cmp-registration/CREG-"))
	expect_status(office, "Confirmed")

	expect_cards(
		open_phone("New Family"), ("Levi", WEEK, "Confirmed"), ("Clara", FULL_WEEK, "On the waitlist")
	)
	mail = read_mail()
	assert list(mail) == [NEIGHBOR]
	[email] = mail[NEIGHBOR]
	assert "Hello Naomi" in email and WEEK in email and "Levi Flowfamily" in email


def test_a_message_reaches_the_families_of_its_camp_week_and_nobody_else(season, register, read_mail, office):
	for child in ("Anna", "Ethan"):
		register(child, WEEK)
	register("Levi", OTHER_WEEK)

	office.goto(f"/desk/cmp-message/new?send_to=Session&event={season[WEEK]}")
	get_field(office, "subject").locator("input").fill("Bring boots")
	get_field(office, "message").locator("[contenteditable=true]").fill("Hello, it rains a lot.")
	# The editor hands its text to the form a moment after the last key.
	office.wait_for_function("cur_frm.doc.message")
	press(office, "Save")
	expect(get_field(office, "who_gets_it")).to_contain_text("Gets it: 1 person")
	expect(get_field(office, "who_gets_it")).to_contain_text("Ruth Flowfamily")
	press(office, "Send")
	press(office, "Yes")
	expect_status(office, "Sending")

	mail = read_mail()
	assert list(mail) == [FAMILY]
	[email] = mail[FAMILY]
	assert email.startswith("Bring boots") and "it rains a lot" in email
	office.reload()
	expect_status(office, "Sent")
