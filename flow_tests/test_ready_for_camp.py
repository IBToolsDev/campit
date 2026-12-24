# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A family of three children gets ready for camp, from the reminder on: one of them is 18 and signs alone, and one has
two homes and someone who must not collect him. The nurse asks a question, a waiver comes on paper, and at each step the
office counts what the family sees.
"""

import re
from urllib.parse import urlsplit

import pytest
from conftest import find_money, get_email
from playwright.sync_api import Page, expect
from test_camp_app import check_screen, open_tab, watch_errors
from test_forms import get_card, sign, tap
from test_health_form import CONTACTS, DOCTOR, FOOD, HEALTH, SIGN, HealthForm

MOTHER, GRACE, RESTRICTED = "Camp Family", "New Family", "Camp Counselor"
CHILDREN = ("Grace", "Ben", "Lily")
ALL_DONE = {child: {} for child in CHILDREN}
HEALTH_FORM, CONSENT, SHIRT, WAIVER, PICKUP = (
	"Health form",
	"Flow Consent",
	"Flow Shirt",
	"Flow Release",
	"Pickup list",
)
LINK = re.compile(r"https?://\S+/camp/forms\b")
FOLLOW_UP, REVIEWED = "Needs Follow-Up", "Reviewed"


@pytest.fixture
def family(password, run_on_site):
	"""{first name: registration} of the children in campit/tests/flow_ready.py."""
	yield run_on_site("campit.tests.flow_ready.make")
	run_on_site("campit.tests.flow_ready.remove")


@pytest.fixture
def read_mail(family, run_on_site):
	"""{address: the new emails}, each time only those that came since the last time."""
	seen = {}

	def read_mail(method: str = "campit.tests.flow_season.get_emails") -> dict[str, list[str]]:
		mail = {}
		for address, emails in (run_on_site(method) or {}).items():
			texts = [f"{email['subject']}\n{email['text']}" for email in emails]
			if new := texts[len(seen.get(address, [])) :]:
				mail[address] = new
			seen[address] = texts
		assert find_money(str(mail)) == []
		return mail

	return read_mail


@pytest.fixture
def agree(run_on_site):
	"""Check that the office counts what the family sees: *shown* is {child: {item: state}} of what is not done."""

	def agree(shown: dict[str, dict[str, str]]):
		office = run_on_site("campit.tests.flow_ready.read_office")
		assert office["missing"] == shown
		assert office["not_done"] == sum(bool(items) for items in shown.values())
		for item, (needed, done) in office["forms"].items():
			assert needed - done == sum(item in items for items in shown.values()), item

	return agree


def read_forms(page: Page) -> dict[str, dict[str, str]]:
	"""{child: {item: state}} of what is not done on the screen Forms."""
	open_tab(page, "Forms")
	cards, found = page.locator("main section"), {}
	expect(cards.first).to_be_visible()
	for card in cards.all():
		rows = [row.inner_text().split("\n") for row in card.get_by_role("listitem").all()]
		found[card.get_by_role("heading").inner_text()] = {
			title: state for title, state, *_more in rows if state != "Done"
		}
	return found


def fill_in_health_form(page: Page, child: str, same_as: str | None = None):
	form = HealthForm(page, child)
	form.open()
	form.see(FOOD)
	if same_as:
		page.get_by_label(f"Same as {same_as}").check()
	form.answer(ALLERGIES="No", DIET="No")
	form.go_on()
	form.see(HEALTH)
	form.answer(CONDITIONS="No", LIMITS="No", MEDICINES="No")
	form.go_on()
	if not same_as:
		form.see(DOCTOR)
		form.go_on()
		form.see(CONTACTS)
		form.fill(Name_of_the_first_person="Rosa Diaz", Phone_of_the_first_person="+1 555 010 0142")
		form.go_on()
	form.see(SIGN)
	form.sign()
	expect(page.get_by_text(f"The health form of {child} is finished.")).to_be_visible()


def fill_in_shirt(page: Page, child: str):
	open_tab(page, "Forms")
	get_card(page, child).get_by_role("link", name=SHIRT).tap()
	page.get_by_label("Shirt size").fill("Youth Medium")
	tap(page, "Send")
	expect(page.get_by_text(f"Sent for {child}.")).to_be_visible()


def review(nurse: Page, profile: str, status: str, action: str, question: str | None = None):
	"""What the nurse does on the page of the health form *profile*."""
	nurse.goto(f"/desk/cmp-health-profile/{profile}")
	nurse.get_by_role("button", name=status, exact=True).click()
	dialog = nurse.locator(".modal.show")
	if question:
		dialog.locator('[data-fieldname="question"] textarea').fill(question)
	dialog.get_by_role("button", name=action, exact=True).click()
	expect(dialog).to_have_count(0)


def test_a_family_of_three_gets_ready_for_camp(open_phone, family, read_mail, agree, run_on_site):
	every = {HEALTH_FORM: "Missing", CONSENT: "Missing", SHIRT: "Missing", WAIVER: "Missing"}
	todo = {"Grace": {**every}, "Ben": {**every, PICKUP: "Missing"}, "Lily": {**every, PICKUP: "Missing"}}

	# The reminder goes to those who can do something, and says nothing about anyone.
	mail = read_mail("campit.tests.flow_ready.remind")
	assert sorted(mail) == sorted(get_email(name) for name in (MOTHER, GRACE))
	for [email] in mail.values():
		assert not [word for word in ("Ben", "Lily", *every, "health", "waiver") if word in email]

	page = open_phone(MOTHER)
	errors = watch_errors(page)
	[email] = mail[get_email(MOTHER)]
	assert "Grace" not in email
	page.goto(urlsplit(LINK.search(email)[0]).path)
	expect(page.locator("main h1")).to_have_text("Forms")
	assert read_forms(page) == todo
	agree(todo)
	check_screen(page)

	# Naomi reads how far Grace is, and opens nothing of hers.
	grace = get_card(page, "Grace")
	expect(grace).to_contain_text("Grace is an adult and signs for themselves.")
	expect(grace.get_by_role("link")).to_have_count(0)

	# One signature for Ben and Lily, whose waiver the camp gets on paper instead.
	get_card(page, "Ben").get_by_role("link", name=WAIVER).tap()
	expect(page.get_by_role("checkbox", name="Grace")).to_have_count(0)
	page.get_by_role("checkbox", name="Lily").uncheck()
	sign(page)
	expect(page.get_by_text("Signed for Ben.")).to_be_visible()
	fill_in_health_form(page, "Ben")
	fill_in_health_form(page, "Lily", same_as="Ben")
	for child in ("Ben", "Lily"):
		fill_in_shirt(page, child)
	open_tab(page, "Forms")
	get_card(page, "Ben").get_by_role("link", name=PICKUP).tap()
	tap(page, "These adults may collect my child.")
	expect(page.get_by_text("You confirmed this list")).to_be_visible()

	todo = {"Grace": every, "Ben": {}, "Lily": {WAIVER: "Missing"}}
	assert read_forms(page) == todo
	agree(todo)
	expect(get_card(page, "Ben")).to_contain_text("Ready for camp")

	receive_on_paper(open_phone("Camp Office", width=1300), family["Lily"])
	todo["Lily"] = {}
	assert read_forms(page) == todo
	agree(todo)

	# Grace on her own phone.
	hers = open_phone(GRACE)
	assert read_forms(hers) == {"Grace": every}
	open_tab(hers, "Forms")
	get_card(hers, "Grace").get_by_role("link", name=WAIVER).tap()
	sign(hers)
	fill_in_shirt(hers, "Grace")
	fill_in_health_form(hers, "Grace")
	expect(get_card(hers, "Grace")).to_contain_text("Ready for camp")
	assert read_forms(page) == ALL_DONE
	expect(page.get_by_text("Everything is done")).to_be_visible()
	agree(ALL_DONE)
	assert read_mail("campit.tests.flow_ready.remind") == {}

	# The nurse asks about Ben. Both his homes hear that she has a question, and nobody hears which one.
	nurse = open_phone("Camp Nurse", width=1300)
	profile = get_profile(run_on_site, "Ben")["name"]
	review(nurse, profile, FOLLOW_UP, "Ask the Family", "Does he carry an inhaler?")
	mail = read_mail()
	assert sorted(mail) == sorted(get_email(name) for name in (MOTHER, "Daniel"))
	assert "inhaler" not in str(mail).lower()

	# Naomi answers on the form, and the nurse reads it again.
	open_tab(page, "Forms")
	get_card(page, "Ben").get_by_role("link", name=HEALTH_FORM).tap()
	ben = HealthForm(page, "Ben")
	ben.see(FOOD)
	ben.go_on()
	ben.see(HEALTH)
	ben.answer(CONDITIONS="Yes")
	page.get_by_label("Which ones, and what helps?").fill("Asthma, no inhaler")
	ben.go_on()
	ben.see(SIGN)
	assert get_profile(run_on_site, "Ben")["review"] == "Not Reviewed"
	review(nurse, profile, REVIEWED, REVIEWED)
	assert get_profile(run_on_site, "Ben")["review"] == REVIEWED
	assert read_forms(page) == ALL_DONE
	agree(ALL_DONE)

	# Paul never hears of Ben.
	his = open_phone(RESTRICTED)
	for tab in ("Forms", "Home"):
		open_tab(his, tab)
		expect(his.get_by_text("Ben")).to_have_count(0)
	assert errors == []


def receive_on_paper(office: Page, registration: str):
	"""The office has the waiver of *registration* on paper."""
	office.goto(f"/desk/cmp-registration/{registration}")
	row = office.get_by_role("row").filter(has_text=WAIVER)
	expect(row).to_contain_text("Missing")
	row.get_by_role("button", name="Received on Paper").click()
	office.locator(".modal.show").get_by_role("button", name="Save", exact=True).click()
	expect(row).to_contain_text("Done")


def get_profile(run_on_site, child: str) -> dict[str, str]:
	return run_on_site("campit.tests.flow_ready.get_profile", person=child)
