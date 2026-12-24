# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A counselor's day on a phone: the cabin, a headcount, Report Missing, the swim levels, a decision and a report."""

import re
import time

import pytest
from playwright.sync_api import Page, expect
from test_camp_app import check_screen, watch_errors

COUNSELOR = "Camp Counselor"
ALL_TOLD = "The camp managers have been told."
# What a report tells, which must be nowhere on the phone after the send.
STORY = "Jonah slipped on the wet steps"


@pytest.fixture
def cabin(password, run_on_site):
	"""{first name: registration} of the ten boys in campit/tests/flow_cabin.py, new for each test."""
	yield run_on_site("campit.tests.flow_cabin.make")
	run_on_site("campit.tests.flow_cabin.remove")


@pytest.fixture
def phone(open_phone, cabin) -> Page:
	"""The phone of the counselor of the ten boys."""
	return open_phone(COUNSELOR)


def open_headcount(page: Page) -> None:
	page.goto("/camp/staff/cabin")
	page.get_by_role("link", name="Headcount").tap()
	expect(page.get_by_text("Tap each camper you see.")).to_be_visible()


@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
def test_each_screen_fits_and_is_accessible(open_phone, cabin, run_on_site, color_scheme, width):
	run_on_site("campit.tests.flow_cabin.send_two_away")
	page = open_phone(COUNSELOR, color_scheme, width)
	# So high that the main button covers no part of a row.
	page.set_viewport_size({"width": width, "height": 2400})
	errors = watch_errors(page)
	for path, words in {
		"cabin": "Ben Carter",
		f"camper/{cabin['Ben']}": "What you need to know",
		"headcount": "Not in the count",
		"swim-levels": "Not tested: 2",
		"report": "What happened?",
	}.items():
		page.goto(f"/camp/staff/{path}")
		expect(page.get_by_text(words).first).to_be_visible()
		check_screen(page)
	page.goto("/camp/staff/headcount")
	page.get_by_role("button", name="Report Missing").tap()
	expect(page.get_by_text("Who is missing?")).to_be_visible()
	check_screen(page)
	assert errors == []


def test_a_counselor_sees_at_a_glance_what_nobody_may_forget(phone, cabin, run_on_site):
	run_on_site("campit.tests.flow_cabin.give_photo", registration=cabin["Caleb"])
	run_on_site("campit.tests.flow_cabin.send_two_away")
	with phone.expect_response("**/campit.staff_app.get_camper_photo?*") as photo:
		phone.goto("/camp/staff/cabin")
	assert "no-store" in photo.value.headers["cache-control"]
	expect(phone.locator("main h1")).to_have_text("Eagle Cabin")
	for name, words in {
		"Ben Carter": ["Epinephrine", "Severe allergy", "Swimmer"],
		"Caleb Foster": ["Birthday today", "Beginner"],
		"Daniel Hughes": ["Not Tested"],
		"Noah Bennett": ["In the health center"],
		"Samuel Whitaker": ["Has left"],
	}.items():
		row = phone.get_by_role("link", name=name)
		for word in words:
			expect(row).to_contain_text(word)
	expect(phone.get_by_text("Headache")).to_have_count(0)
	expect(phone.locator("main img")).to_have_count(1)
	phone.wait_for_function("document.querySelector('main img').naturalWidth > 100")

	phone.get_by_role("link", name="Ben Carter").tap()
	expect(phone.locator("main h1")).to_have_text("Ben Carter")
	expect(phone.get_by_text("Needs an epinephrine injection")).to_be_visible()
	expect(phone.get_by_text("Peanuts and tree nuts")).to_be_visible()
	assert "Ben" not in phone.title()


def test_ten_campers_are_counted_in_less_than_20_seconds(phone):
	phone.goto("/camp/staff/cabin")
	expect(phone.get_by_text("Ben Carter")).to_be_visible()
	start = time.monotonic()
	phone.get_by_role("link", name="Headcount").tap()
	boxes = phone.get_by_role("checkbox")
	expect(boxes).to_have_count(10)
	expect(phone.get_by_role("button", name="Everyone Is Here")).to_have_count(0)
	for box in boxes.all():
		box.tap()
		# As long as a counselor needs to look at the next face.
		phone.wait_for_timeout(1000)
	phone.get_by_role("button", name="Everyone Is Here").tap()
	expect(phone.get_by_text("10 of 10")).to_be_visible()
	assert time.monotonic() - start < 20
	check_screen(phone)

	phone.get_by_role("button", name="Count Again").tap()
	expect(phone.get_by_text("0 of 10")).to_be_visible()


def test_report_missing_tells_the_camp_and_shows_its_phone(phone, run_on_site):
	open_headcount(phone)
	for box in phone.get_by_role("checkbox").all()[:-1]:
		box.tap()
	phone.get_by_role("button", name="Report Missing").tap()
	expect(phone.get_by_role("checkbox", name="Samuel Whitaker")).to_be_checked()
	phone.get_by_role("button", name="Tell the Camp Managers").tap()
	expect(phone.get_by_text(ALL_TOLD)).to_be_visible()
	expect(phone.get_by_role("link", name="+1 555 010 0100")).to_have_attribute("href", "tel:+1 555 010 0100")
	check_screen(phone)
	incident = run_on_site("campit.tests.flow_cabin.get_incident")
	assert (incident["incident_type"], incident["severity"]) == ("Safety", "Urgent")
	assert incident["narrative"] == "Missing at the headcount of Eagle Cabin."
	assert incident["people"] == ["Samuel"]


def test_without_a_network_the_phone_of_the_camp_is_there(phone, run_on_site):
	open_headcount(phone)
	phone.get_by_role("button", name="Report Missing").tap()
	phone.get_by_role("button", name="Tell the Camp Managers").tap()
	expect(phone.get_by_text("Choose who is missing.")).to_be_visible()
	expect(phone.get_by_text("Call the camp now:")).to_have_count(0)

	phone.get_by_role("checkbox", name="Levi Sullivan").tap()
	phone.context.set_offline(True)
	phone.get_by_role("button", name="Tell the Camp Managers").tap()
	expect(phone.get_by_text("Call the camp now:")).to_be_visible()
	expect(phone.get_by_role("link", name="+1 555 010 0100")).to_be_visible()
	phone.context.set_offline(False)
	phone.get_by_role("button", name="Try again").tap()
	expect(phone.get_by_text(ALL_TOLD)).to_be_visible()
	assert run_on_site("campit.tests.flow_cabin.get_incident")["people"] == ["Levi"]


def test_an_answer_that_gets_lost_makes_no_second_report(phone, run_on_site):
	open_headcount(phone)
	phone.get_by_role("button", name="Report Missing").tap()
	phone.get_by_role("checkbox", name="Levi Sullivan").tap()

	def lose_the_answer(route):
		route.fetch()
		route.abort()

	phone.route("**/campit.cabin_life.report_missing", lose_the_answer, times=1)
	phone.get_by_role("button", name="Tell the Camp Managers").tap()
	phone.get_by_role("button", name="Try again").tap()
	expect(phone.get_by_text(ALL_TOLD)).to_be_visible()
	assert run_on_site("campit.tests.flow_cabin.get_incident")["people"] == ["Levi"]


def test_the_lifeguard_finds_a_camper_and_taps_a_level(phone, cabin, run_on_site):
	run_on_site("campit.tests.flow_cabin.set_cabin", cabin=None)
	phone.goto("/camp/staff/cabin")
	expect(phone.get_by_text("Ask the office to give you a cabin")).to_be_visible()
	check_screen(phone)
	phone.get_by_role("link", name="Swim Levels").tap()
	rows = phone.locator("main li")
	expect(rows).to_have_count(10)
	expect(rows.first).to_contain_text("Daniel Hughes")

	phone.get_by_label("Find a camper").fill("lévi")
	expect(rows).to_have_count(1)
	rows.first.tap()
	phone.get_by_role("radio", name="Beginner").tap()
	expect(phone.get_by_role("radio")).to_have_count(0)
	expect(rows.first).to_contain_text("Beginner")
	phone.get_by_label("Find a camper").fill("")
	expect(phone.get_by_text("Not tested: 1")).to_be_visible()
	assert run_on_site("campit.tests.flow_cabin.get_swim_level", registration=cabin["Levi"]) == {
		"swim_level": "Beginner"
	}


def test_a_level_that_does_not_reach_the_camp_goes_back(phone, cabin):
	phone.goto(f"/camp/staff/camper/{cabin['Ben']}")
	expect(phone.get_by_role("radio", name="Swimmer", exact=True)).to_be_checked()
	phone.context.set_offline(True)
	phone.get_by_role("radio", name="Beginner").tap()
	expect(phone.get_by_text("This did not work.")).to_be_visible()
	expect(phone.get_by_role("radio", name="Swimmer", exact=True)).to_be_checked()
	phone.context.set_offline(False)
	phone.get_by_role("radio", name="Beginner").tap()
	expect(phone.get_by_role("radio", name="Beginner")).to_be_checked()
	expect(phone.get_by_text("This did not work.")).to_have_count(0)


def test_a_decision_is_written_down_only_while_the_camp_wants_it(phone, cabin, run_on_site):
	phone.goto(f"/camp/staff/camper/{cabin['Jonah']}")
	phone.get_by_role("button", name="Record a Decision").tap()
	phone.get_by_role("button", name="Save").tap()
	expect(phone.get_by_text("Choose one.")).to_be_visible()
	phone.get_by_role("radio", name="Salvation").tap()
	phone.get_by_label("Notes").fill("After the campfire")
	check_screen(phone)
	phone.get_by_role("button", name="Save").tap()
	expect(phone.locator("main").get_by_text("After the campfire")).to_be_visible()

	run_on_site("campit.tests.flow_cabin.forbid_decisions")
	phone.reload()
	expect(phone.get_by_text("Swim level")).to_be_visible()
	expect(phone.get_by_text("Decision")).to_have_count(0)


def write_report(page: Page) -> None:
	page.get_by_role("radio", name="Injury").tap()
	page.get_by_role("radio", name=re.compile("^Minor")).tap()
	page.get_by_label("What happened?").fill(STORY)


def test_a_counselor_reports_and_nothing_of_it_stays_on_the_phone(phone, run_on_site):
	phone.goto("/camp/staff/report")
	expect(phone.get_by_text("Is someone in danger now? Call the emergency number first.")).to_be_visible()
	phone.get_by_role("button", name="Send Report").tap()
	expect(phone.get_by_text("Tell the camp what happened.")).to_be_visible()
	write_report(phone)
	for name in ("Jonah Reed", None):
		phone.get_by_role("button", name="Add Someone").tap()
		if name:
			phone.get_by_role("button", name=name).tap()
		else:
			phone.get_by_label("Someone else").fill("Peter Lane")
			phone.get_by_role("button", name="Add", exact=True).tap()
	phone.get_by_role("radio", name="Peter Lane: Saw it").tap()
	check_screen(phone)
	phone.get_by_role("button", name="Send Report").tap()
	expect(phone.get_by_text("Thank you. The camp has your report.")).to_be_visible()
	check_screen(phone)

	incident = run_on_site("campit.tests.flow_cabin.get_incident")
	assert incident["narrative"] == STORY
	assert incident["people"] == ["Jonah", "Peter Lane"]
	kept = phone.evaluate(
		"() => document.documentElement.outerHTML + JSON.stringify({...localStorage, ...sessionStorage})"
	)
	assert STORY not in kept
	phone.go_back()
	phone.go_forward()
	expect(phone.get_by_label("What happened?")).to_have_value("")


def test_whoever_leaves_a_report_is_asked_first(phone):
	phone.goto("/camp/staff/report")
	write_report(phone)
	asked = []
	phone.on("dialog", lambda dialog: (asked.append(dialog.message), dialog.dismiss()))
	phone.get_by_role("navigation").get_by_text("Me", exact=True).tap()
	expect(phone.get_by_label("What happened?")).to_have_value(STORY)
	assert len(asked) == 1


def test_a_gate_volunteer_reports_from_me(open_phone, cabin, run_on_site):
	page = open_phone("Camp Gate Volunteer")
	page.goto("/camp/staff/me")
	page.get_by_role("link", name="Report an Incident").tap()
	write_report(page)
	page.get_by_role("button", name="Add Someone").tap()
	expect(page.get_by_text("Ben Carter")).to_have_count(0)
	page.get_by_label("First and last name").fill("Ben Carter")
	page.get_by_role("button", name="Add", exact=True).tap()
	page.get_by_role("checkbox", name="Confidential").tap()
	page.get_by_role("button", name="Send Report").tap()
	expect(page.get_by_text("Thank you. The camp has your report.")).to_be_visible()
	incident = run_on_site("campit.tests.flow_cabin.get_incident")
	assert (incident["is_confidential"], incident["people"]) == (1, ["Ben Carter"])


def test_whoever_types_a_confidential_report_in_the_office_reads_it_no_more(open_phone, cabin):
	office = open_phone("Camp Office", width=1280)
	office.goto("/desk/cmp-incident/new")
	office.wait_for_function("window.cur_frm?.doctype === 'Cmp Incident' && !!cur_frm.fields_dict.narrative")
	office.evaluate(
		"story => cur_frm.set_value({incident_type: 'Behavior', severity: 'Serious', narrative: story,"
		" is_confidential: 1, occurred_on: frappe.datetime.now_datetime()})",
		STORY,
	)
	office.get_by_role("button", name="Save", exact=True).click()
	expect(office.get_by_text("Camp Safeguarding has the report.")).to_be_visible()
	office.wait_for_url(re.compile("/cmp-incident$"))
	expect(office.get_by_text("Not permitted")).to_have_count(0)
	expect(office.locator(".list-row")).to_have_count(0)
