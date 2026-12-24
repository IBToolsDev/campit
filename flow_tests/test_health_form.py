# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The health form of a family on a phone: a new child in five screens and a sibling in three, a child who needs more,
two parents at once, and who sees nothing."""

import pytest
from playwright.sync_api import Page, expect
from test_camp_app import DOUBLE_THE_TEXT, assert_no_sideways_scroll, check_screen, open_tab, watch_errors
from test_forms import expect_nothing_kept, get_card, lose_first_answer, make_photo, tap

MOTHER, FATHER = "Camp Family", "New Family"
NAME = "Naomi Flowforms"
FOOD, HEALTH, DOCTOR, CONTACTS, SIGN = (
	"{}: allergies and food",
	"{}: health and medicines",
	"{}: doctor and insurance",
	"{}: emergency contacts",
	"{}: your permission",
)
ALLERGIES, DIET = "Any allergies?", "A special diet?"
CONDITIONS, LIMITS, MEDICINES = (
	"Any medical conditions?",
	"Any activities to avoid?",
	"Any medicines at camp?",
)
PERMISSION = "May the nurse give a medicine"


@pytest.fixture
def family(password, run_on_site):
	"""{first name or title of a form: record} in campit/tests/flow_forms.py, new for each test."""
	yield run_on_site("campit.tests.flow_forms.make", health=True)
	run_on_site("campit.tests.flow_forms.remove")


@pytest.fixture
def read_health(family, run_on_site):
	"""What the camp knows about a child."""
	return lambda child: run_on_site("campit.tests.flow_forms.read_health", person=family[child])


class HealthForm:
	"""The health form of *child* on the phone of a parent, and how many screens it took."""

	def __init__(self, page: Page, child: str):
		self.page, self.child, self.screens = page, child, 0

	def open(self):
		open_tab(self.page, "Forms")
		get_card(self.page, self.child).get_by_role("link", name="Health form").tap()

	def see(self, title: str):
		expect(self.page.locator("main h1")).to_have_text(title.format(self.child))
		self.screens += 1

	def answer(self, **answers: str):
		"""Answer the questions of this screen, by the constants above."""
		for question, answer in answers.items():
			group = self.page.get_by_role("group", name=globals()[question])
			group.get_by_role("radio", name=answer, exact=True).check()

	def go_on(self):
		tap(self.page, "Continue")

	def fill(self, **values: str):
		for label, value in values.items():
			self.page.get_by_label(label.replace("_", " ")).fill(value)

	def sign(self):
		self.answer(PERMISSION="Call me first")
		self.fill(Your_full_name=NAME)
		self.page.get_by_label("I agree").check()
		tap(self.page, "Sign and finish")

	def expect_finished(self):
		expect(self.page.get_by_text(f"The health form of {self.child} is finished.")).to_be_visible()
		expect(get_card(self.page, self.child)).to_contain_text("Ready for camp")


@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
def test_a_new_child_takes_five_screens_and_a_sibling_three(open_phone, read_health, color_scheme, width):
	page = open_phone(MOTHER, color_scheme, width)
	errors = watch_errors(page)
	anna = HealthForm(page, "Anna")
	anna.open()
	anna.see(FOOD)
	expect(page.get_by_text("Step 1 of 5")).to_be_visible()
	expect(page.locator("main h1")).to_be_focused()
	check_screen(page)
	anna.go_on()
	expect(page.locator("main .problems")).to_be_focused()
	check_screen(page)
	anna.answer(ALLERGIES="No", DIET="No")
	anna.go_on()
	anna.see(HEALTH)
	expect(page.locator("main h1")).to_be_focused()
	check_screen(page)
	anna.answer(CONDITIONS="No", LIMITS="No", MEDICINES="No")
	anna.go_on()
	anna.see(DOCTOR)
	check_screen(page)
	anna.fill(Name_of_the_doctor="Dr. Flow")
	anna.go_on()
	anna.see(CONTACTS)
	check_screen(page)
	anna.fill(Name_of_the_first_person="Rosa Diaz", Phone_of_the_first_person="+1 555 010 0142")
	anna.go_on()
	anna.see(SIGN)
	check_screen(page)
	anna.answer(PERMISSION="No")
	tap(page, "Sign and finish")
	expect(page.get_by_label("I agree")).to_be_focused()
	check_screen(page)
	anna.sign()
	anna.expect_finished()
	assert anna.screens == 5

	ella = HealthForm(page, "Ella")
	ella.open()
	ella.see(FOOD)
	page.get_by_label("Same as Anna").check()
	ella.answer(ALLERGIES="No", DIET="No")
	check_screen(page)
	ella.go_on()
	ella.see(HEALTH)
	expect(page.get_by_text("Step 2 of 3")).to_be_visible()
	check_screen(page)
	ella.answer(CONDITIONS="No", LIMITS="No", MEDICINES="No")
	ella.go_on()
	ella.see(SIGN)
	check_screen(page)
	ella.sign()
	ella.expect_finished()
	assert ella.screens == 3

	known = read_health("Ella")
	assert known["is_finished"]
	assert known == read_health("Anna")
	assert (known["physician_name"], known["emergency_contact_name"]) == ("Dr. Flow", "Rosa Diaz")
	assert errors == []


def test_a_child_who_needs_more_and_a_parent_who_stops_halfway(open_phone, read_health, browser):
	page = open_phone(MOTHER)
	errors = watch_errors(page)
	anna = HealthForm(page, "Anna")
	anna.open()
	anna.see(FOOD)
	anna.answer(ALLERGIES="Yes", DIET="No")
	anna.fill(Food_allergies="Peanuts")
	page.get_by_label("Severe").check()
	page.get_by_role("group", name="Is an EpiPen needed?").get_by_label("Yes").check()
	anna.go_on()
	anna.see(HEALTH)
	expect_nothing_kept(page, "Peanuts", "Severe")

	anna.open()
	anna.see(HEALTH)
	anna.answer(CONDITIONS="No", LIMITS="No", MEDICINES="Yes")
	anna.go_on()
	expect(page.get_by_text("Add each medicine, or answer No.")).to_be_visible()
	tap(page, "Add a medicine")
	check_screen(page)
	tap(page, "Add")
	expect(page.get_by_label("Name of the medicine")).to_be_focused()
	check_screen(page)
	anna.fill(Name_of_the_medicine="Flow Inhaler", How_much="2 puffs")
	page.get_by_label("At bedtime").check()
	tap(page, "Add")
	expect(page.get_by_role("dialog")).to_have_count(0)
	expect(page.get_by_role("button", name="Flow Inhaler, 2 puffs")).to_contain_text("At bedtime")
	anna.go_on()
	anna.see(DOCTOR)
	card = page.get_by_role("group", name="Insurance card")
	card.get_by_label("Choose a photo or PDF").set_input_files(make_photo(browser, 1800, 2400))
	expect(card.get_by_text("Added:")).to_be_visible()
	page.reload()
	anna.see(DOCTOR)
	expect(card.get_by_text("Added:")).to_be_visible()

	known = read_health("Anna")
	assert known["insurance_card"] == [1200, 1600]
	assert (known["food_allergies"], known["allergy_severity"]) == ("Peanuts", "Severe")
	assert (known["medicines"], known["is_finished"]) == (["Flow Inhaler"], False)
	assert errors == []


def test_a_wrong_number_and_a_lost_connection(open_phone, family, read_health, run_on_site):
	page = open_phone(MOTHER)
	anna = HealthForm(page, "Anna")
	anna.open()
	anna.see(FOOD)
	anna.answer(ALLERGIES="No", DIET="No")
	lose_first_answer(page, "**/campit.health_form.save_health_form")
	anna.go_on()
	lost = page.get_by_text("The connection was lost.")
	expect(lost).to_be_visible()
	anna.go_on()
	anna.see(HEALTH)
	anna.answer(CONDITIONS="No", LIMITS="No", MEDICINES="No")
	anna.go_on()
	anna.see(DOCTOR)
	anna.go_on()
	anna.see(CONTACTS)
	anna.fill(Name_of_the_first_person="Rosa Diaz", Phone_of_the_first_person="see above")
	anna.go_on()
	expect(
		page.get_by_text("Enter a phone number with at least 7 digits, such as +1 555 010 0199.")
	).to_be_visible()
	anna.fill(Phone_of_the_first_person="+1 555 010 0142")
	anna.go_on()
	anna.see(SIGN)
	lose_first_answer(page, "**/campit.health_form.confirm_health_form")
	anna.sign()
	expect(lost).to_be_visible()
	tap(page, "Sign and finish")
	anna.expect_finished()

	assert read_health("Anna")["is_finished"]
	signed = run_on_site("campit.tests.flow_forms.read_responses", form=family["Flow Consent"])
	assert signed == {"Anna": [[NAME]]}


def test_two_parents_fill_in_the_form_at_once(open_phone, family, read_health, run_on_site):
	mother, father = (HealthForm(open_phone(name), "Anna") for name in (MOTHER, FATHER))
	for one in (mother, father):
		one.open()
		one.see(FOOD)
	father.answer(ALLERGIES="Yes", DIET="No")
	father.fill(Food_allergies="Peanuts")
	father.page.get_by_label("Mild").check()
	father.page.get_by_role("group", name="Is an EpiPen needed?").get_by_label("No").check()
	father.go_on()
	father.see(HEALTH)

	mother.answer(ALLERGIES="No", DIET="Yes")
	mother.fill(What_should_the_kitchen_know="No milk")
	mother.go_on()
	news = mother.page.get_by_role("alert")
	expect(news).to_be_focused()
	for line in ("Someone changed this form in the meantime.", "Any allergies?", "Peanuts", "Mild"):
		expect(news).to_contain_text(line)
	expect(mother.page.get_by_label("Food allergies")).to_have_value("Peanuts")
	check_screen(mother.page)
	mother.answer(DIET="Yes")
	mother.fill(What_should_the_kitchen_know="No milk")
	mother.go_on()
	mother.see(HEALTH)
	known = read_health("Anna")
	assert (known["food_allergies"], known["diet"]) == ("Peanuts", "No milk")

	father.answer(CONDITIONS="No", LIMITS="No", MEDICINES="No")
	father.go_on()
	expect(father.page.get_by_role("alert")).to_contain_text("No milk")
	# What he typed is still there.
	father.go_on()
	father.see(DOCTOR)
	mother.answer(CONDITIONS="No", LIMITS="Yes", MEDICINES="No")
	mother.page.get_by_label("Which ones, and why?").fill("No diving")
	mother.go_on()
	expect(news).to_contain_text("Any activities to avoid?")
	# She takes what he wrote.
	mother.go_on()
	mother.see(DOCTOR)
	expect(news).to_have_count(0)

	# The nurse reads the form meanwhile, and the family has nothing to look at.
	run_on_site("campit.tests.flow_forms.review", person=family["Anna"])
	mother.fill(Name_of_the_doctor="Dr. Flow")
	mother.go_on()
	mother.see(CONTACTS)


def test_a_dose_that_the_nurse_corrected_meanwhile_stays(open_phone, family, run_on_site):
	page = open_phone(MOTHER)
	anna = HealthForm(page, "Anna")
	anna.open()
	anna.see(FOOD)
	anna.answer(ALLERGIES="No", DIET="No")
	anna.go_on()
	anna.see(HEALTH)
	anna.answer(MEDICINES="Yes")
	tap(page, "Add a medicine")
	anna.fill(Name_of_the_medicine="Flow Inhaler", How_much="2 puffs")
	page.get_by_label("At bedtime").check()
	tap(page, "Add")
	page.get_by_role("button", name="Flow Inhaler, 2 puffs").tap()
	run_on_site("campit.tests.flow_forms.correct_dose", person=family["Anna"], dose="1 puff")

	page.get_by_label("At lunch").check()
	tap(page, "Save")
	sheet = page.get_by_role("dialog")
	expect(sheet.get_by_role("alert")).to_contain_text("Someone changed this form in the meantime.")
	expect(sheet.get_by_label("How much?")).to_have_value("1 puff")
	page.get_by_label("At lunch").check()
	tap(page, "Save")
	expect(sheet).to_have_count(0)
	expect(page.get_by_role("button", name="Flow Inhaler, 1 puff")).to_contain_text("At lunch")


@pytest.mark.parametrize("width", [390, 320])
def test_the_steps_fit_with_text_at_200_percent(open_phone, family, width):
	page = open_phone(MOTHER, width=width)
	for step, title in {
		"food": FOOD,
		"health": HEALTH,
		"doctor": DOCTOR,
		"contacts": CONTACTS,
		"sign": SIGN,
	}.items():
		page.goto(f"/camp/health-form/{family['Anna']}/{step}")
		HealthForm(page, "Anna").see(title)
		page.evaluate(DOUBLE_THE_TEXT)
		assert_no_sideways_scroll(page)


def test_who_must_not_collect_a_child_reads_nothing_of_the_form(open_phone, family, run_on_site):
	page = open_phone(MOTHER)
	anna = HealthForm(page, "Anna")
	anna.open()
	anna.see(FOOD)
	anna.answer(ALLERGIES="No", DIET="No")
	anna.go_on()
	anna.see(HEALTH)
	run_on_site("campit.tests.flow_forms.restrict", person=family["Anna"])

	page.reload()
	expect(page.get_by_role("alert")).to_be_visible()
	expect(page.get_by_text("Anna")).to_have_count(0)
	open_tab(page, "Forms")
	expect(get_card(page, "Ella")).to_be_visible()
	expect(page.get_by_text("Anna")).to_have_count(0)
	HealthForm(page, "Ella").open()
	expect(page.locator("main h1")).to_have_text(FOOD.format("Ella"))
	expect(page.get_by_text("Anna")).to_have_count(0)
