# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The nurse on a phone: thirty doses at one pass, what somebody wrote down wrong, a dose as needed, a visit, and the
medicines that come to camp and go home."""

import re

import pytest
from playwright.sync_api import Locator, Page, expect
from test_camp_app import check_screen, watch_errors
from test_forms import expect_nothing_kept, lose_first_answer

NURSE = "Camp Nurse"
SIZES = pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
# No name of a medicine may stay on a phone.
MEDICINES = (
	"Cetirizine",
	"Methylphenidate",
	"Fluticasone",
	"Amoxicillin",
	"Salbutamol",
	"Vitamin D",
	"Headache",
)


@pytest.fixture
def make_camp(password, run_on_site):
	"""Make the campers in campit/tests/flow_nurse.py, new for each test. Returns when Clara's late dose was due."""
	yield lambda count=3: run_on_site("campit.tests.flow_nurse.make", count=count)["late_on"]
	run_on_site("campit.tests.flow_nurse.remove")


@pytest.fixture
def count_doses(run_on_site):
	"""{status: how many} of the doses that count, of everyone or of one camper."""

	def count(name: str | None = None) -> dict[str, int]:
		return run_on_site("campit.tests.flow_nurse.get_doses", name=name)

	return count


@pytest.fixture
def open_nurse(open_phone):
	"""A tab of the nurse on her phone. Nothing about a medicine may stay on it."""
	pages = []

	def open_nurse(screen: str, color_scheme: str = "light", width: int = 390) -> Page:
		page = open_phone(NURSE, color_scheme, width)
		pages.append(page)
		page.goto(f"/camp/staff/{screen}")
		expect(page.locator("main h1")).to_be_visible()
		return page

	yield open_nurse
	for page in pages:
		expect_nothing_kept(page, *MEDICINES)


def get_card(page: Page, name: str, section: str | None = None) -> Locator:
	area = page.get_by_role("region", name=section) if section else page
	return area.get_by_role("article", name=f"{name} Flownurse")


def tap(area: Page | Locator, name: str):
	area.get_by_role("button", name=name, exact=True).tap()


def tap_menu(page: Page, card: Locator, medicine: str, item: str):
	tap(card, f"More for {medicine}")
	page.get_by_role("menuitem", name=item, exact=True).tap()


def get_sheet(page: Page) -> Locator:
	"""The sheet on top. The one of the form can stand behind it."""
	return page.get_by_role("dialog").last


def close_visit(page: Page, outcome: str):
	page.get_by_role("radio", name=outcome).check()
	tap(page, "Save and Close")


def test_thirty_doses_with_thirty_taps(open_nurse, make_camp, count_doses):
	"""And one question, because the camp has none left of Ben's medicine. The nurse says when Clara got the late one."""
	late_on = make_camp(count=30)
	page = open_nurse("med-pass")
	errors = watch_errors(page)
	given = page.get_by_role("button", name="Given", exact=True)
	# Clara has one that is late too.
	expect(given).to_have_count(31)
	tap(get_card(page, "Ben"), "Given")
	page.get_by_label("Count before this dose").fill("5")
	tap(page, "Save")
	expect(given).to_have_count(30)
	tap(get_card(page, "Clara", "Late"), "Something Else")
	page.get_by_role("radio", name="Given").check()
	page.get_by_label("When?").fill(late_on)
	tap(page, "Save")
	for left in range(29, -1, -1):
		expect(given).to_have_count(left)
		if left:
			given.first.tap()
	expect(page.get_by_role("button", pressed=True)).to_contain_text("Done")
	assert count_doses() == {"Given": 31}
	assert [error for error in errors if "417" not in error] == []


def test_two_quick_taps_give_one_dose(open_nurse, make_camp, count_doses):
	make_camp()
	page = open_nurse("med-pass")
	card = get_card(page, "Anna")
	button = card.get_by_role("button", name="Given", exact=True)
	button.scroll_into_view_if_needed()
	box = button.bounding_box()
	for _tap in range(2):
		page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
	expect(card.get_by_text("Left: 9")).to_be_visible()
	assert count_doses() == {"Given": 1}


def test_an_answer_that_is_lost_on_the_way(open_nurse, make_camp, count_doses):
	make_camp()
	page = open_nurse("med-pass")
	lose_first_answer(page, "**/campit.cmp_health.med_pass.record_dose")
	card = get_card(page, "Anna")
	tap(card, "Given")
	expect(card.get_by_role("alert")).to_be_visible()
	tap(card, "Given")
	expect(card.get_by_role("status")).to_contain_text("Given")
	expect(card.get_by_text("Left: 9")).to_be_visible()
	assert count_doses("Anna") == {"Given": 1}


@SIZES
def test_a_round_with_everything_that_can_happen(open_nurse, make_camp, count_doses, color_scheme, width):
	late_on = make_camp()
	page = open_nurse("med-pass", color_scheme, width)
	expect(page.locator("main h2").nth(1)).to_have_text("Late")
	check_screen(page)

	late = get_card(page, "Clara", "Late")
	expect(late.get_by_text("Amoxicillin, 5 ml")).to_be_visible()
	tap(late, "Something Else")
	page.get_by_role("radio", name="Refused").check()
	tap(page, "Save")
	expect(page.get_by_text("Write down why.")).to_be_visible()
	check_screen(page)
	page.get_by_label("Why?").fill("She spat it out")
	tap(page, "Save")
	expect(late.get_by_role("status")).to_contain_text("She spat it out")

	tap(late, "Correct")
	page.get_by_role("radio", name="Given").check()
	page.get_by_label("When?").fill(late_on)
	page.get_by_label("Why do you correct it?").fill("She took it after all")
	tap(page, "Save")
	expect(late.get_by_role("status")).to_contain_text("Given")
	assert count_doses("Clara") == {"Given": 1}

	ben = get_card(page, "Ben")
	expect(ben.get_by_text("None left")).to_be_visible()
	tap(ben, "Given")
	page.get_by_label("Count before this dose").fill("6")
	check_screen(page)
	tap(page, "Save")
	expect(ben.get_by_text("Left: 5")).to_be_visible()

	anna = get_card(page, "Anna")
	expect(anna.get_by_text("Peanuts (Severe)")).to_be_visible()
	expect(anna.get_by_text("Needs epinephrine")).to_be_visible()
	tap_menu(page, anna, "Cetirizine", "Count Again")
	page.get_by_label("How many are there now?").fill("8")
	tap(page, "Save")
	page.get_by_label("Why?").fill("Two fell down")
	tap(page, "Save")
	expect(anna.get_by_text("Left: 8")).to_be_visible()
	check_screen(page)


@SIZES
def test_a_dose_from_before_the_arrival(open_nurse, make_camp, run_on_site, count_doses, color_scheme, width):
	"""Nobody waits for it, and the nurse can say that she gave it at camp."""
	make_camp()
	due_on = run_on_site("campit.tests.flow_nurse.come_late")["due_on"]
	page = open_nurse("med-pass", color_scheme, width)
	errors = watch_errors(page)
	expect(page.get_by_role("button", pressed=True)).to_contain_text("2 to give")
	card = get_card(page, "Anna", "Before they came")
	expect(card).to_contain_text("At camp since")
	check_screen(page)

	tap(card, "Given")
	expect(get_sheet(page)).to_contain_text("Did you give this dose at camp?")
	check_screen(page)
	tap(page, "Yes, Given")
	expect(get_sheet(page)).to_contain_text("When did the camper get it?")
	get_sheet(page).get_by_label("When?").fill(due_on)
	tap(get_sheet(page), "Save")
	expect(card.get_by_role("status")).to_contain_text("Given")
	assert count_doses("Anna") == {"Given": 1}
	page.reload()
	expect(get_card(page, "Anna", "Flow Oak").get_by_role("status")).to_contain_text("Given")
	expect(page.get_by_role("region", name="Before they came")).to_have_count(0)
	assert [error for error in errors if "417" not in error] == []


def test_the_second_of_two_phones_reads_what_the_first_wrote(open_nurse, make_camp, count_doses):
	make_camp()
	first, second = open_nurse("med-pass"), open_nurse("med-pass")
	tap(get_card(first, "Anna"), "Given")
	expect(get_card(first, "Anna").get_by_role("status")).to_contain_text("Given")

	card = get_card(second, "Anna")
	tap(card, "Something Else")
	second.get_by_role("radio", name="Held").check()
	second.get_by_label("Why?").fill("Fever")
	tap(second, "Save")
	expect(get_sheet(second).get_by_role("alert")).to_contain_text("recorded this at")
	expect(second.get_by_role("heading", name="Correct")).to_be_visible()
	tap(get_sheet(second), "Go back")
	expect(card.get_by_role("status")).to_contain_text("Given")
	assert count_doses("Anna") == {"Given": 1}


@SIZES
def test_a_medicine_of_the_camp_needs_a_call_and_has_a_maximum(
	open_nurse, make_camp, count_doses, color_scheme, width
):
	make_camp()
	page = open_nurse("med-pass", color_scheme, width)
	page.get_by_role("link", name="Give Something as Needed").tap()
	expect(page.locator("main h1")).to_have_text("As Needed")
	expect(page.get_by_role("button", name="Anna Flownurse")).to_contain_text("Salbutamol")
	check_screen(page)

	def open_ben():
		page.get_by_label("Find a camper").fill("ben")
		page.get_by_role("button", name="Ben Flownurse").tap()
		page.get_by_role("radio", name="Flow Ibuprofen").check()
		page.get_by_label("What does the camper need it for?").fill("Headache")

	open_ben()
	tap(page, "Given")
	expect(page.get_by_text("Call a parent first, and write down what they said.").first).to_be_visible()
	check_screen(page)
	page.get_by_label("I called a parent").check()
	page.get_by_label("What did they say?").fill("Lydia agrees")
	tap(page, "Given")
	expect(page.get_by_text("The dose is written down.")).to_be_visible()

	open_ben()
	expect(get_sheet(page).get_by_role("listitem").filter(has_text="Flow Ibuprofen")).to_be_visible()
	page.get_by_label("I called a parent").check()
	page.get_by_label("What did they say?").fill("Lydia agrees")
	tap(page, "Given")
	expect(page.get_by_text("Doses of this medicine in the last 24 hours: 1.")).to_be_visible()
	page.get_by_label("Why?", exact=True).fill("The doctor said so")
	tap(page, "Save")
	expect(page.get_by_role("dialog")).to_have_count(0)
	assert count_doses("Ben") == {"Given": 2}


@SIZES
def test_a_visit_with_a_medicine_until_the_camper_goes_home(
	open_nurse, make_camp, count_doses, color_scheme, width
):
	make_camp()
	page = open_nurse("visits", color_scheme, width)
	tap(page, "New Visit")
	check_screen(page)
	page.get_by_label("Find a camper").fill("ann")
	page.get_by_role("button", name="Anna Flownurse").tap()
	expect(page.locator("main h1")).to_have_text("Visit")
	expect(page.get_by_role("link", name="+15550100000")).to_have_attribute("href", "tel:+15550100000")
	tap(page, "Save")
	expect(page.get_by_text("Write down what is wrong.")).to_be_visible()
	check_screen(page)

	page.get_by_label("What is wrong?").fill("Fell off the swing")
	tap(page, "Give a Medicine")
	page.get_by_role("radio", name="Flow Ibuprofen").check()
	page.get_by_label("What does the camper need it for?").fill("Pain in the knee")
	tap(page, "Given")
	expect(page.get_by_role("dialog")).to_have_count(0)
	expect(page.get_by_text(re.compile("^Flow Ibuprofen"))).to_be_visible()
	tap(page, "Save")

	row = page.get_by_role("button", name="Anna Flownurse")
	expect(row).to_contain_text("Fell off the swing")
	check_screen(page)
	row.tap()
	close_visit(page, "Sent Home")
	expect(page.get_by_text("Write down what you told the parent, or that nobody answered.")).to_be_visible()
	page.get_by_label("What did they say, or did nobody answer?").fill("Lydia comes at five")
	tap(page, "Save and Close")

	expect(page.get_by_text("Nobody is in the health center")).to_be_visible()
	page.locator("summary").filter(has_text="Anna Flownurse").tap()
	expect(page.get_by_text("Lydia comes at five")).to_be_visible()
	check_screen(page)
	assert count_doses("Anna") == {"Given": 1}


@SIZES
def test_the_table_on_the_day_of_arrival(open_nurse, make_camp, color_scheme, width):
	make_camp()
	page = open_nurse("arrivals", color_scheme, width)
	ben = get_card(page, "Ben", "Waiting for you")
	expect(ben.get_by_text("Vitamin D, 1 drop")).to_be_visible()
	check_screen(page)
	tap(ben, "Accept")
	page.get_by_label("How many are there?").fill("20")
	check_screen(page)
	tap(get_sheet(page), "Accept")
	expect(page.get_by_role("region", name="Waiting for you")).to_have_count(0)
	ben = get_card(page, "Ben")
	expect(ben.get_by_text("Left: 20")).to_be_visible()

	# In the bag of someone, and on no list.
	page.get_by_label("Find a camper").fill("clara")
	clara = get_card(page, "Clara")
	tap(clara, "Add a Medicine")
	page.get_by_label("Name of the medicine").fill("Melatonin")
	page.get_by_label("At bedtime").check()
	tap(page, "Add")
	expect(page.get_by_text("Enter how much of it.")).to_be_visible()
	page.get_by_label("How much?").fill("1 mg")
	tap(page, "Add")
	tap(get_sheet(page), "Accept")
	expect(page.get_by_role("heading", name="First dose at camp")).to_be_visible()
	check_screen(page)
	tap(page, "Save")
	expect(clara.get_by_text("Melatonin")).to_be_visible()
	expect(clara.get_by_text(re.compile("^First dose:")).last).to_be_visible()

	tap_menu(page, clara, "Melatonin", "Stop")
	page.get_by_label("Why?").fill("The parent forgot it")
	tap(get_sheet(page), "Stop")
	expect(clara.get_by_text("Stopped")).to_be_visible()
	tap_menu(page, clara, "Melatonin", "Returned")
	tap(get_sheet(page), "Returned")
	expect(clara.get_by_text("Returned")).to_be_visible()
	check_screen(page)


def test_the_camp_refuses_a_medicine_and_takes_it_after_all(open_nurse, make_camp):
	make_camp()
	page = open_nurse("arrivals")
	tap(get_card(page, "Ben", "Waiting for you"), "Refuse")
	page.get_by_label("Why does the camp not take it?").fill("No label on the bottle")
	tap(get_sheet(page), "Refuse")
	page.get_by_label("Find a camper").fill("ben")
	ben = get_card(page, "Ben")
	expect(ben.get_by_text("No label on the bottle")).to_be_visible()
	tap(ben, "Accept After All")
	tap(get_sheet(page), "Accept")
	expect(ben.get_by_text("Accepted")).to_have_count(2)
	expect(ben.get_by_text("Refused")).to_have_count(0)


def test_a_camper_stays_for_the_next_camp_week(open_nurse, make_camp, count_doses, run_on_site):
	make_camp()
	run_on_site("campit.tests.flow_nurse.stay_on")
	page = open_nurse("arrivals")
	anna = get_card(page, "Anna", "Waiting for you")
	expect(anna.get_by_text("Cetirizine, 1 tablet; Salbutamol, 1 puff")).to_be_visible()
	check_screen(page)
	tap(anna, "Take Over")
	expect(get_card(page, "Anna").get_by_text("Accepted")).to_have_count(2)
	page.get_by_role("navigation").get_by_text("Med Pass", exact=True).tap()
	tap(get_card(page, "Anna"), "Given")
	expect(get_card(page, "Anna").get_by_text("Left: 9")).to_be_visible()


@SIZES
def test_what_is_still_open_after_the_camp_week(open_nurse, make_camp, run_on_site, color_scheme, width):
	make_camp()
	page = open_nurse("visits", color_scheme, width)
	tap(page, "New Visit")
	page.get_by_role("button", name="Anna Flownurse").tap()
	page.get_by_label("What is wrong?").fill("Headache")
	tap(page, "Save")
	expect(page.get_by_role("button", name="Anna Flownurse")).to_be_visible()
	run_on_site("campit.tests.flow_nurse.end_week")

	page.goto("/camp/staff")
	expect(page.locator("main h1")).to_have_text("You have no work here right now")
	card = page.get_by_role("region", name="Still open")
	expect(card).not_to_contain_text("Flownurse")
	tap(card, "Show Them")
	rows = card.get_by_role("listitem")
	expect(rows).to_have_count(6)
	check_screen(page)

	tap(card, "Close the Visit")
	page.get_by_role("radio", name="Returned to Activity").check()
	tap(page, "Save")
	expect(rows).to_have_count(5)
	for medicine, left in (
		("Cetirizine", 4),
		("Salbutamol", 3),
		("Methylphenidate", 2),
		("Fluticasone", 1),
		("Amoxicillin", 0),
	):
		tap_menu(page, card, medicine, "Returned")
		tap(get_sheet(page), "Returned")
		expect(rows).to_have_count(left)
	expect(card).to_have_count(0)
