# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A family in its second season: Register Again in three screens, forms that say Nothing changed, and the health form
on one screen."""

import re

import pytest
from playwright.sync_api import expect
from test_camp_app import (
	DOUBLE_THE_TEXT,
	assert_no_sideways_scroll,
	check_screen,
	open_tab,
	watch_errors,
)
from test_forms import expect_nothing_kept, get_card, open_form, tap
from test_register import DONE, REVIEW, WEEKS, WHO, Family

FLOW_AGAIN = "campit.tests.flow_again"
WEEK, NAME = "Flow Camp 1", "Ruth Flowfamily"
WAIVER, SWIMMING, CONSENT = "Flow Release", "Flow Swimming", "Flow Consent"
INHALER, CETIRIZINE = "Flow Inhaler", "Flow Cetirizine"


@pytest.fixture
def may_show_money(request) -> bool:
	return "Pay at Camp" in request.node.name


@pytest.fixture
def make_family(password, run_on_site):
	"""Make the family of campit/tests/flow_again.py for a camp with a payment mode. Gives {first name: person}."""
	yield lambda mode="Free": run_on_site(f"{FLOW_AGAIN}.make", mode=mode)
	run_on_site(f"{FLOW_AGAIN}.remove")


@pytest.fixture
def children(make_family, run_on_site):
	"""{first name: person} of the children, who are registered for the camp week that comes."""
	children = make_family()
	run_on_site(f"{FLOW_AGAIN}.come_back")
	return children


@pytest.fixture
def read_responses(run_on_site):
	"""{first name: number of responses} to a form."""

	def read(title: str) -> dict[str, int]:
		found = run_on_site(f"{FLOW_AGAIN}.read_responses", title=title)
		return {name: len(rows) for name, rows in found.items()}

	return read


def begin_again(family: Family):
	open_tab(family.page, "Home")
	expect(family.page.get_by_text("Register Anna and Ethan.")).to_be_visible()
	family.tap("Register Again", "link")
	family.see(WEEKS)


def get_week(family: Family, child: str, title: str = WEEK):
	return family.page.get_by_role("group", name=child).get_by_role("checkbox", name=title)


@pytest.mark.parametrize("mode", ["Free", "Pay at Camp"])
@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
def test_a_family_with_two_children_is_back_in_three_screens(
	open_phone, make_family, mode, color_scheme, width
):
	make_family(mode)
	page = open_phone("Camp Family", color_scheme, width)
	family, errors = Family(page), watch_errors(page)
	open_tab(page, "Home")
	check_screen(page)
	begin_again(family)
	for child in ("Anna", "Ethan"):
		expect(get_week(family, child)).to_be_checked()
	expect(page.get_by_text("Last year Anna came with Flow Chapel.")).to_be_visible()
	expect(page.get_by_text("Last year Ethan")).to_have_count(0)
	check_screen(page)
	family.tap("Continue")

	family.see(REVIEW)
	for size in ("Youth Medium", "Youth Small"):
		expect(page.get_by_text(size)).to_be_visible()
	expect(page.get_by_text("From last time")).to_have_count(2)
	expect(page.get_by_text("Mobile phone")).to_be_visible()
	check_screen(page)
	family.tap("Register now" if mode == "Free" else "Register, pay at camp")
	family.see(DONE)
	assert family.screens == [WEEKS, REVIEW, DONE]

	open_tab(page, "Home")
	expect(page.get_by_role("heading", name="Ethan Flowfamily")).to_be_visible()
	expect(page.get_by_text("Camp is open again.")).to_have_count(0)
	assert errors == []


def test_one_open_question_adds_one_screen(open_phone, make_family, run_on_site):
	make_family()
	run_on_site(f"{FLOW_AGAIN}.change_sizes")
	page = open_phone("Camp Family")
	family = Family(page)
	begin_again(family)
	expect(page.get_by_text("Step 1 of 3")).to_be_visible()
	family.tap("Continue")
	family.see("Questions for Ethan")
	size = page.get_by_role("combobox", name="Shirt size")
	expect(size).not_to_contain_text("Youth")
	expect(page.get_by_text("You answered this last time. Please answer it again.")).to_be_visible()
	check_screen(page)
	size.tap()
	family.tap("Youth Large", "option")
	family.tap("Continue")
	family.see(REVIEW)
	expect(page.get_by_text("From last time")).to_have_count(1)
	family.tap("Register now")
	family.see(DONE)
	assert len(family.screens) == 4, family.screens


def test_what_the_family_changes_on_the_way(open_phone, make_family):
	"""The questions that were left out, who comes, the address, and a second start."""
	make_family()
	page = open_phone("Camp Family")
	family, errors = Family(page), watch_errors(page)
	begin_again(family)
	family.tap("Continue")
	family.see(REVIEW)
	page.get_by_role("link", name="Change the answers about Anna").tap()
	family.see("Questions for Anna")
	expect(page.get_by_text("From last time")).to_be_visible()
	check_screen(page)
	page.get_by_role("combobox", name="Shirt size").tap()
	family.tap("Youth Small", "option")
	expect(page.get_by_text("From last time")).to_have_count(0)
	family.tap("Continue")
	family.see(REVIEW)
	expect(page.get_by_text("Youth Small")).to_have_count(2)
	expect(page.get_by_text("From last time")).to_have_count(1)

	family.tap("Change: Address")
	page.get_by_label("Street address").fill("12 Lake Road")
	check_screen(page)
	family.tap("Save")
	expect(page.get_by_role("dialog")).to_have_count(0)
	expect(page.get_by_text("12 Lake Road")).to_be_visible()

	page.get_by_role("link", name="Change the camp weeks of Anna").tap()
	family.see(WEEKS)
	family.tap("Ethan is not coming")
	expect(page.get_by_role("group", name="Ethan")).to_have_count(0)
	family.tap("Is someone else coming too?", "link")
	family.see(WHO)
	expect(page.get_by_role("checkbox", name="Anna")).to_be_checked()
	expect(page.get_by_role("checkbox", name="Ethan")).not_to_be_checked()

	# What it has begun stays, whichever way it comes back.
	begin_again(family)
	expect(get_week(family, "Anna")).to_be_checked()
	expect(page.get_by_role("group", name="Ethan")).to_have_count(0)
	family.tap("Continue")
	family.see("Questions for Anna")
	expect(page.get_by_role("combobox", name="Shirt size")).to_contain_text("Youth Small")
	assert errors == []


def test_an_address_that_the_camp_hides_is_not_called_missing(open_phone, make_family, run_on_site):
	make_family()
	run_on_site(f"{FLOW_AGAIN}.keep_ruth_away")
	page = open_phone("Camp Family")
	family = Family(page)
	page.goto("/camp/register/sessions?again=1")
	family.see(WEEKS)
	expect(page.get_by_role("group", name="Anna")).to_have_count(0)
	family.tap("Continue")
	family.see(REVIEW)
	expect(page.get_by_text("Mobile phone")).to_be_visible()
	expect(page.get_by_text("Address", exact=True)).to_have_count(0)

	page.goto("/camp/family")
	expect(page.get_by_role("heading", name="Flowfamily", exact=True)).to_be_visible()
	expect(page.get_by_text("The camp has no address of you yet.")).to_have_count(0)


def test_a_cart_that_was_begun_the_usual_way_stays(open_phone, make_family):
	make_family()
	page = open_phone("Camp Family")
	family = Family(page)
	open_tab(page, "Register")
	family.see(WHO)
	family.pick("Ethan")
	begin_again(family)
	expect(page.get_by_role("group", name="Anna")).to_have_count(0)
	expect(get_week(family, "Ethan")).not_to_be_checked()
	expect(page.get_by_text("Step 2 of 4")).to_be_visible()


def test_the_link_in_an_email_leads_there_past_the_sign_in(open_phone, make_family, password):
	make_family()
	page = open_phone(None)
	family = Family(page)
	page.goto("/camp/register/sessions?again=1")
	family.see("Sign in")
	family.sign_in("Camp Family", password)
	family.see(WEEKS)
	for child in ("Anna", "Ethan"):
		expect(get_week(family, child)).to_be_checked()


def test_a_guardian_of_nobody_who_was_there_comes_to_who(open_phone, make_family):
	make_family()
	page = open_phone("Camp Counselor")
	family = Family(page)
	open_tab(page, "Home")
	expect(page.get_by_text("Register Again")).to_have_count(0)
	page.goto("/camp/register/sessions?again=1")
	family.see(WHO)
	expect(page.get_by_text("Anna")).to_have_count(0)


@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
def test_a_form_of_last_time(open_phone, children, read_responses, color_scheme, width):
	page = open_phone("Camp Family", color_scheme, width)
	errors = watch_errors(page)
	open_form(page, "Anna", SWIMMING)
	expect(page.get_by_text("The dark")).to_be_visible()
	expect(page.get_by_text("From last time")).to_have_count(2)
	check_screen(page)
	tap(page, "Nothing changed")
	expect(page.get_by_text("Sent for Anna.")).to_be_visible()
	expect(get_card(page, "Anna").get_by_role("link", name=SWIMMING)).to_contain_text("Done")

	open_form(page, "Ethan", SWIMMING)
	tap(page, "Change something")
	afraid = page.get_by_label("Afraid of")
	expect(afraid).to_have_value("The dark")
	check_screen(page)
	afraid.fill("Spiders")
	tap(page, "Send")
	expect(page.get_by_text("Sent for Ethan.")).to_be_visible()
	expect_nothing_kept(page, "The dark", "Spiders")
	assert read_responses(SWIMMING) == {"Anna": 2, "Ethan": 2}

	# A signature is given anew each time.
	open_form(page, "Anna", WAIVER)
	expect(page.get_by_role("button", name="Nothing changed")).to_have_count(0)
	expect(page.get_by_label("I agree")).not_to_be_checked()
	expect(page.get_by_label("Your full name")).to_have_value("")
	assert errors == []


@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
def test_the_health_form_of_a_new_season(
	open_phone, children, run_on_site, read_responses, color_scheme, width
):
	page = open_phone("Camp Family", color_scheme, width)
	errors = watch_errors(page)
	open_tab(page, "Forms")
	health = get_card(page, "Anna").get_by_role("link", name="Health form")
	health.tap()
	expect(page.locator("main h1")).to_have_text("Anna: health form")
	expect(page).to_have_url(re.compile("/again$"))
	expect(page.get_by_text("Aunt Carol")).to_be_visible()
	check_screen(page)
	tap(page, "Nothing changed")
	expect(page.get_by_text("Please say whether this is still taken.")).to_have_count(2)
	check_screen(page)

	inhaler, cetirizine = (page.get_by_role("group", name=name) for name in (INHALER, CETIRIZINE))
	inhaler.get_by_role("button", name="Still takes it").tap()
	cetirizine.get_by_role("button", name="No longer").tap()
	expect(cetirizine).to_have_count(0)
	page.get_by_role("link", name="Change: Emergency contacts").tap()
	page.get_by_label("Name of the first person").fill("Uncle Joe")
	tap(page, "Save")
	expect(page.locator("main h1")).to_have_text("Anna: health form")
	expect(page.get_by_text("Uncle Joe")).to_be_visible()

	page.get_by_label("I agree").check()
	page.get_by_label("Your full name").fill(NAME)
	check_screen(page)
	tap(page, "Sign and finish")
	expect(page.get_by_text("The health form of Anna is finished.")).to_be_visible()
	expect(health).not_to_contain_text("Expired")
	expect_nothing_kept(page, INHALER, "Uncle Joe")
	person = children["Anna"]
	assert run_on_site(f"{FLOW_AGAIN}.read_medicines", person=person) == {"names": [INHALER]}
	assert read_responses(CONSENT) == {"Anna": 2, "Ethan": 1}
	assert errors == []


@pytest.mark.parametrize("width", [390, 320])
def test_the_new_screens_fit_with_text_at_200_percent(open_phone, make_family, run_on_site, width):
	person = make_family()["Anna"]
	page = open_phone("Camp Family", width=width)
	family = Family(page)

	def double():
		page.evaluate(DOUBLE_THE_TEXT)
		assert_no_sideways_scroll(page)

	open_tab(page, "Home")
	double()
	begin_again(family)
	double()
	page.goto("/camp/register/review")
	family.see(REVIEW)
	double()
	run_on_site(f"{FLOW_AGAIN}.come_back")
	open_form(page, "Anna", SWIMMING)
	double()
	page.goto(f"/camp/health-form/{person}/again")
	expect(page.get_by_text(INHALER)).to_be_visible()
	double()
