# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The Family screen on a phone: a parent, another adult in the house, and a parent who comes later."""

import re
from datetime import date

import pytest
from conftest import get_accessibility_faults
from playwright.sync_api import Page, expect
from test_camp_app import DOUBLE_THE_TEXT, assert_no_sideways_scroll, open_tab, watch_errors

PARENT, OTHER_ADULT, NEW_PARENT = "Camp Family", "Camp Counselor", "New Family"
FAMILY = "/camp/family"
# A red dot, which is enough of a photo.
PHOTO = bytes.fromhex(
	"89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c4944415408d763f8cfc000000301"
	"0100c9fe92ef0000000049454e44ae426082"
)


@pytest.fixture(autouse=True)
def household(password, run_on_site):
	"""The people in campit/tests/flow_household.py, new for each test."""
	run_on_site("campit.tests.flow_household.make")
	yield
	run_on_site("campit.tests.flow_household.remove")


def open_family(open_phone, name: str = PARENT, **kwargs) -> Page:
	page = open_phone(name, **kwargs)
	page.goto(FAMILY)
	expect(page.get_by_role("heading", name="Children")).to_be_visible()
	return page


def tap(page: Page, name: str, role: str = "button"):
	page.get_by_role(role, name=name, exact=True).tap()


def open_sheet(page: Page, button: str | re.Pattern):
	page.get_by_role("button", name=button).tap()
	expect(page.get_by_role("dialog")).to_be_visible()


def close_sheet(page: Page, button: str = "Go back"):
	tap(page, button)
	expect(page.get_by_role("dialog")).to_have_count(0)


@pytest.mark.parametrize("width", [390, 320])
@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_the_screen_and_its_sheets_are_accessible_and_fit(open_phone, color_scheme, width):
	page = open_family(open_phone, color_scheme=color_scheme, width=width)
	errors = watch_errors(page)

	assert get_accessibility_faults(page) == []
	assert_no_sideways_scroll(page)
	sheets = ("Edit", "Add a child", "Add an adult", "Add someone")
	for button in (*sheets, re.compile("^Grace"), re.compile("^Noah")):
		open_sheet(page, button)
		assert get_accessibility_faults(page) == [], button
		assert_no_sideways_scroll(page)
		close_sheet(page)
	assert errors == []


@pytest.mark.parametrize("width", [390, 320])
def test_the_screen_fits_with_text_at_200_percent(open_phone, width):
	page = open_family(open_phone, width=width)
	page.evaluate(DOUBLE_THE_TEXT)

	assert_no_sideways_scroll(page)


def test_a_parent_adds_a_child_with_a_photo(open_phone):
	page = open_phone(PARENT)
	errors = watch_errors(page)
	open_tab(page, "Home")
	tap(page, "Your menu")
	tap(page, "Family", "menuitem")

	open_sheet(page, "Add a child")
	tap(page, "Add")
	expect(page.get_by_label("First name")).to_be_focused()
	page.get_by_label("First name").fill("Ella")
	page.get_by_label("Birth date").fill(f"{date.today().year - 9}-01-15")
	page.get_by_label("Girl").check()
	grade = page.get_by_role("combobox", name="Grade")
	expect(grade).to_have_text(re.compile("Grade [34]"))
	close_sheet(page, "Add")

	row = page.get_by_role("button", name="Ella Flowhouse")
	expect(row).to_contain_text(re.compile(r"Grade [34], age \d"))
	row.tap()
	grade.tap()
	tap(page, "Grade 6", "option")
	page.get_by_label("Add a photo").set_input_files(
		{"name": "ella.png", "mimeType": "image/png", "buffer": PHOTO}
	)
	expect(page.get_by_text("Change photo")).to_be_visible()
	close_sheet(page, "Save")

	expect(row).to_contain_text("Grade 6")
	photo = row.locator("img")
	expect(photo).to_have_js_property("naturalWidth", 1)
	assert errors == []


def test_two_parents_change_the_address_at_once(open_phone):
	page, other = open_family(open_phone), open_family(open_phone)
	for one in (page, other):
		open_sheet(one, "Edit")
	page.get_by_label("City").fill("Pine Hollow")
	close_sheet(page, "Save")
	other.get_by_label("Street address").fill("14 Maple Lane")
	close_sheet(other, "Save")

	for line in ("14 Maple Lane", "Pine Hollow"):
		expect(other.get_by_text(line)).to_be_visible()


def test_a_parent_chooses_the_messages(open_phone):
	page = open_family(open_phone)
	promotions = page.get_by_role("switch", name="Email: Camp Promotions")
	texts = page.get_by_role("switch", name="Text me about camp")
	for switch in (promotions, texts):
		expect(switch).not_to_be_checked()
		with page.expect_response("**/campit.family.save_preferences") as answer:
			switch.tap()
		assert answer.value.ok
	page.reload()

	for switch in (promotions, texts):
		expect(switch).to_be_checked()
	expect(page.get_by_role("switch", name="Email: Camp Safety")).to_have_count(0)


def test_a_parent_keeps_the_pickup_list(open_phone):
	page = open_phone(PARENT)
	errors = watch_errors(page)
	page.goto(f"{FAMILY}#pickup")
	section = page.get_by_role("region", name="Pickup list")
	expect(section.get_by_role("heading", name="Pickup list")).to_be_in_viewport()
	expect(section.get_by_text("Grace Flowhouse may always collect your child.")).to_be_visible()
	expect(section.get_by_text("who must not collect your child? Call the camp office.")).to_be_visible()

	open_sheet(page, "Add someone")
	tap(page, "Add")
	name = page.get_by_label("First and last name")
	expect(name).to_be_focused()
	name.fill("Rosa Diaz")
	page.get_by_label("How do they know your child?").select_option("Aunt")
	page.get_by_label("Mobile phone").fill("+1 555 010 0142")
	page.get_by_label("Add a photo").set_input_files(
		{"name": "rosa.png", "mimeType": "image/png", "buffer": PHOTO}
	)
	close_sheet(page, "Add")
	rosa = section.get_by_role("button", name=re.compile("^Rosa Diaz"))
	expect(rosa).to_contain_text(re.compile("Aunt.*555 010 0142"))
	expect(rosa.locator("img")).to_have_js_property("naturalWidth", 1)

	tap(page, "These adults may collect my child.")
	expect(section.get_by_text("You confirmed this list")).to_be_visible()
	assert get_accessibility_faults(page) == []
	page.reload()
	expect(section.get_by_text("You confirmed this list")).to_be_visible()

	rosa.tap()
	tap(page, "Take off the list")
	close_sheet(page, "Yes, take them off the list")
	expect(rosa).to_have_count(0)
	expect(page.get_by_role("button", name="These adults may collect my child.")).to_be_visible()
	assert errors == []


def test_a_parent_answers_the_photo_question(open_phone):
	page = open_family(open_phone)
	question = page.get_by_role("group", name="May the camp use photos of Noah?")
	expect(question.get_by_role("radio", checked=True)).to_have_count(0)
	with page.expect_response("**/campit.family.save_person") as answer:
		question.get_by_label("No", exact=True).check()
	assert answer.value.ok
	page.reload()

	expect(question.get_by_label("No", exact=True)).to_be_checked()


def test_another_adult_changes_only_themselves(open_phone):
	page = open_family(open_phone, OTHER_ADULT)

	expect(page.get_by_text("Noah Flowhouse")).to_be_visible()
	for button in ("Edit", "Add a child", "Add an adult", re.compile("^Noah"), re.compile("^Grace")):
		expect(page.get_by_role("button", name=button)).to_have_count(0)
	for section in ("Pickup list", "Photos from camp"):
		expect(page.get_by_role("region", name=section)).to_have_count(0)
	open_sheet(page, re.compile("^Peter"))
	page.get_by_label("Mobile phone").fill("not a number")
	tap(page, "Save")
	expect(page.get_by_label("Mobile phone")).to_be_focused()
	page.get_by_label("Mobile phone").fill("+1 555 010 0111")
	close_sheet(page, "Save")
	expect(page.get_by_role("button", name=re.compile("^Peter"))).to_contain_text("555 010 0111")


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_a_child_with_a_login_reads_who_changes_their_age(open_phone, run_on_site, color_scheme):
	run_on_site("campit.tests.flow_household.give_noah_a_login")
	page = open_family(open_phone, NEW_PARENT, color_scheme=color_scheme)

	expect(page.get_by_role("region", name="Photos from camp")).to_have_count(0)
	open_sheet(page, re.compile("^Noah"))
	expect(page.get_by_text("A parent or guardian changes your birth date and your grade.")).to_be_visible()
	for field in ("Birth date", "Grade"):
		expect(page.get_by_label(field)).to_have_count(0)
	assert get_accessibility_faults(page) == []
	page.get_by_label("Nickname").fill("Noey")
	close_sheet(page, "Save")
	open_sheet(page, re.compile("^Noah"))
	expect(page.get_by_label("Nickname")).to_have_value("Noey")


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_a_second_parent_is_asked_before_they_join(open_phone, color_scheme):
	page = open_family(open_phone)
	open_sheet(page, "Add an adult")
	page.get_by_label("First name").fill("Daniel")
	page.get_by_label("Email", exact=True).fill("flow-new-family@example.com")
	close_sheet(page, "Add")
	expect(page.get_by_text("Daniel can make an account with this email address now.")).to_be_visible()

	page = open_phone(NEW_PARENT, color_scheme)
	errors = watch_errors(page)
	page.goto(FAMILY)
	expect(page.get_by_role("heading", name="Is this your family?", level=1)).to_be_visible()
	expect(page.get_by_text("with Grace Flowhouse and Peter Flowhouse")).to_be_visible()
	assert get_accessibility_faults(page) == []
	assert_no_sideways_scroll(page)

	tap(page, "Yes, this is my family")
	expect(page.get_by_role("button", name=re.compile("^Noah"))).to_be_visible()
	expect(page.get_by_text("Daniel Flowhouse (you)")).to_be_visible()
	assert errors == []
