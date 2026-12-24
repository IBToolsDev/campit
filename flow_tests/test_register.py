# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A family registers on a phone: two children for two camp weeks, and what can go wrong on the way."""

import re

import pytest
from conftest import get_email
from playwright.sync_api import Page, expect
from test_camp_app import check_screen, watch_errors

WHO, WEEKS, REVIEW, DONE = (
	"Who is going to camp?",
	"Choose the camp weeks",
	"Is everything right?",
	"You are registered",
)
PLACE_ORDER = "**/campit.orders.place_order"


class Family:
	"""A family on its phone, and the screens that it has seen."""

	def __init__(self, page: Page):
		self.page = page
		self.screens = []

	def see(self, title: str):
		expect(self.page.get_by_role("heading", level=1)).to_have_text(title)
		self.screens.append(title)

	def tap(self, name: str, role: str = "button"):
		self.page.get_by_role(role, name=name, exact=True).tap()

	def sign_in(self, name: str, password: str):
		# A site that sends email has two more, hidden, for a new login and a new password.
		self.page.get_by_role("textbox", name="Email", exact=True).fill(get_email(name))
		self.page.get_by_label("Password", exact=True).fill(password)
		self.tap("Sign in")

	def add_child(self, name: str, birth_date: str, gender: str):
		self.tap("Add a child")
		self.page.get_by_label("First name").fill(name)
		self.page.get_by_label("Birth date").fill(birth_date)
		self.tap(gender, "radio")

	def pick(self, name: str, group: str | None = None):
		"""Tick the row *name*, in the group of that name such as the camp weeks of a child."""
		place = self.page.get_by_role("group", name=group) if group else self.page
		place.get_by_role("checkbox", name=name).check()

	def answer(self, child: str, extra: str = "Before Care"):
		self.see(f"Questions for {child}")
		self.page.get_by_role("combobox", name="Shirt size").tap()
		self.tap("Youth Medium", "option")
		self.pick(extra, "Extras for Flow Camp 1")

	def get_to_review(self, *children: str, extra: str = "Before Care"):
		"""From Who to Review, for the camp week that the link names."""
		self.see(WHO)
		for child in children:
			self.pick(child)
		self.tap("Continue")
		self.see(WEEKS)
		self.tap("Continue")
		for child in children:
			self.answer(child, extra)
			self.tap("Continue")
		self.see(REVIEW)


@pytest.fixture
def week_page(weeks) -> str:
	"""Where a family comes from: the page of a camp week that anyone can read."""
	return f"/camp/sessions/{weeks['Flow Camp 1']}"


@pytest.fixture
def link(weeks) -> str:
	"""What the page of a camp week links to."""
	return f"/camp/register?session={weeks['Flow Camp 1']}"


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_a_new_family_registers_two_children_for_two_weeks(open_phone, week_page, password, color_scheme):
	page = open_phone(None, color_scheme)
	family, errors = Family(page), watch_errors(page)
	page.goto(week_page)
	family.see("Flow Camp 1")
	family.tap("Register", "link")
	family.see("Sign in")
	family.sign_in("New Family", password)

	family.see("About you")
	page.get_by_label("Last name").fill("Flowfamily")
	page.get_by_label("Mobile phone").fill("+1 555 010 0199")
	family.tap("Continue")

	family.see(WHO)
	check_screen(page)
	for name, age, gender in (("Mia", 9, "Girl"), ("Noah", 11, "Boy")):
		family.add_child(name, get_birthday(page, age), gender)
		expect(page.get_by_label("Last name")).to_have_value("Flowfamily")
		expect(page.get_by_role("combobox", name="Grade")).to_contain_text("Grade")
		check_screen(page)
		family.tap("Add")
		expect(page.get_by_role("checkbox", name=name)).to_be_checked()
	family.tap("Continue")

	family.see(WEEKS)
	for name in ("Mia", "Noah"):
		expect(
			page.get_by_role("group", name=name).get_by_role("checkbox", name="Flow Camp 1")
		).to_be_checked()
		family.pick("Flow Camp 2", name)
	check_screen(page)
	family.tap("Continue")
	for name in ("Mia", "Noah"):
		family.answer(name)
		page.get_by_label("Cabin").fill("Hannah Lee")
		check_screen(page)
		family.tap("Continue")

	family.see(REVIEW)
	expect(page.get_by_text("Confirmed at once")).to_have_count(4)
	check_screen(page)
	family.tap("Register now")
	family.see(DONE)
	expect(page.get_by_text("Confirmed", exact=True)).to_have_count(4)
	check_screen(page)
	# "Create an account" on the sign-in page is one more.
	assert len(family.screens) + 1 <= 10, family.screens
	assert errors == []

	family.tap("Go to Home", "link")
	expect(page.get_by_role("heading", name="Mia Flowfamily")).to_have_count(2)
	expect(page.get_by_role("heading", name="Noah Flowfamily")).to_have_count(2)


def get_birthday(page: Page, age: int) -> str:
	return page.evaluate("(age) => `${new Date().getFullYear() - age}-01-02`", age)


def test_a_known_family_registers_on_a_narrow_phone(open_phone, week_page, password):
	page = open_phone(None, width=320)
	family = Family(page)
	page.goto(week_page)
	family.see("Flow Camp 1")
	family.tap("Register", "link")
	family.see("Sign in")
	family.sign_in("Camp Family", password)

	family.see(WHO)
	for name in ("Anna", "Ethan"):
		family.pick(name)
	check_screen(page)
	family.tap("Continue")
	family.see(WEEKS)
	family.pick("Flow Camp 2", "Anna")
	# Anna has the only place of this week, so her brother waits.
	family.pick("Flow Camp Mini", "Ethan")
	expect(
		page.get_by_role("group", name="Ethan").get_by_role("checkbox", name="Flow Camp Mini")
	).to_have_accessible_name(re.compile("Join Waitlist"))
	check_screen(page)
	family.tap("Continue")
	for name in ("Anna", "Ethan"):
		family.answer(name)
		check_screen(page)
		family.tap("Continue")
	family.see(REVIEW)
	expect(page.get_by_text("Goes on the waitlist")).to_have_count(1)
	check_screen(page)
	family.tap("Register now")

	family.see(DONE)
	expect(page.get_by_text("Confirmed", exact=True)).to_have_count(3)
	expect(page.get_by_text("On the waitlist", exact=True).first).to_be_visible()
	check_screen(page)
	assert len(family.screens) <= 9, family.screens


def test_a_lost_connection_registers_nobody_twice(open_phone, link):
	page = open_phone("Camp Family")
	family, orders = Family(page), []
	page.goto(link)
	family.get_to_review("Anna", "Ethan")

	def lose_the_answer(route):
		orders.append(route.fetch().json()["data"])
		route.abort()

	page.route(PLACE_ORDER, lose_the_answer, times=1)
	family.tap("Register now")
	expect(page.get_by_role("alert")).to_contain_text("nobody is registered twice")
	check_screen(page)
	with page.expect_response(PLACE_ORDER) as answer:
		family.tap("Register now")

	family.see(DONE)
	assert answer.value.json()["data"] == orders[0]
	assert len(orders[0]["registrations"]) == 2


def test_what_the_camp_refuses_leads_to_the_screen_that_mends_it(open_phone, link, weeks, run_on_site):
	page = open_phone("Camp Family")
	family = Family(page)
	page.goto(link)
	# The boat has one place.
	family.get_to_review("Anna", "Ethan", extra="Boat Trip")
	family.tap("Register now")
	expect(page.get_by_role("alert")).to_contain_text("There is no more room for Boat Trip")
	check_screen(page)
	family.tap("Fix it")

	family.see("Questions for Ethan")
	expect(page.get_by_role("alert")).to_contain_text("Boat Trip")
	page.get_by_role("checkbox", name="Boat Trip").uncheck()
	family.tap("Continue")
	family.see(REVIEW)

	closed = {"doctype": "Cmp Session", "name": weeks["Flow Camp 1"], "fieldname": "allow_sign_ups"}
	run_on_site("frappe.client.set_value", **closed, value=0)
	family.tap("Register now")
	expect(page.get_by_text("This camp week is not open for registration.")).to_have_count(2)
	page.get_by_role("button", name="Fix it").first.tap()
	family.see(WEEKS)
	expect(page.get_by_role("checkbox", name="Flow Camp 1")).to_have_count(0)
	family.pick("Flow Camp 2", "Anna")
	expect(page.get_by_role("group", name="Ethan")).to_contain_text("is not open for registration")


def test_nothing_that_was_typed_is_lost_before_the_family_signs_out(open_phone, link, password):
	page = open_phone(None)
	family = Family(page)
	page.goto(link)
	family.sign_in("Camp Family", password)
	family.see(WHO)
	expect(page).to_have_url(re.compile("/camp/register$"))
	family.pick("Anna")
	family.tap("Continue")
	family.see(WEEKS)
	family.tap("Continue")
	family.answer("Anna")
	friend = page.get_by_label("Cabin")
	friend.fill("Hannah Lee")

	page.go_back()
	family.see(WEEKS)
	family.tap("Continue")
	expect(friend).to_have_value("Hannah Lee")
	page.reload()
	expect(friend).to_have_value("Hannah Lee")
	expect(page.get_by_role("combobox", name="Shirt size")).to_contain_text("Youth Medium")
	assert "Hannah Lee" in page.evaluate("JSON.stringify(sessionStorage)")

	page.get_by_role("button", name="Your menu").tap()
	page.get_by_role("menuitem", name="Sign out").tap()
	family.see("Sign in")
	assert "Hannah Lee" not in page.evaluate("JSON.stringify(sessionStorage)")


def test_a_parent_registers_with_the_keyboard_alone(open_phone, link):
	page = open_phone("Camp Family", width=1280)
	family = Family(page)

	def press(key: str, role: str, name: str):
		"""Go on with Tab to the control *name*, and press *key* there."""
		control = page.get_by_role(role, name=name)
		expect(control).to_be_visible()
		for _step in range(40):
			if control.evaluate("(element) => element === document.activeElement"):
				return page.keyboard.press(key)
			page.keyboard.press("Tab")
		pytest.fail(f"Tab does not reach {name}")

	page.goto(link)
	family.see(WHO)
	press("Space", "checkbox", "Anna Flowfamily")
	press("Enter", "button", "Continue")
	family.see(WEEKS)
	press("Enter", "button", "Continue")
	family.see("Questions for Anna")
	press("Enter", "button", "Continue")
	# The list of what is missing leads to each question.
	press("Enter", "button", "Shirt size")
	expect(page.get_by_role("combobox", name="Shirt size")).to_be_focused()
	page.keyboard.press("Enter")
	expect(page.get_by_role("option", name="Youth Small")).to_be_visible()
	page.keyboard.press("ArrowDown")
	page.keyboard.press("Enter")
	press("Enter", "button", "Continue")
	family.see(REVIEW)
	press("Enter", "button", "Register now")
	family.see(DONE)
