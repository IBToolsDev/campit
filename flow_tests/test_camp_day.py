# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Whole camp days on the phones of everyone who works there: what one of them taps, the next one reads."""

import re

import pytest
from playwright.sync_api import Page, expect
from test_camp_app import check_screen, watch_errors
from test_forms import expect_nothing_kept
from test_gate import GATE, MANAGER, PARENT, open_gate
from test_nurse import NURSE, close_visit, get_sheet, tap

COUNSELOR = "Camp Counselor"
MEDICINE, STORY, NOTE = "Cetirizine", "Sam fell on the wet steps", "Their father, in a blue car"


@pytest.fixture
def camp(password, run_on_site):
	"""{title or first name: name} of the camp weeks and registrations in campit/tests/flow_camp_day.py, and the label
	of the next pass, new for each test.
	"""
	yield run_on_site("campit.tests.flow_camp_day.make")
	run_on_site("campit.tests.flow_camp_day.remove")


@pytest.fixture
def open_staff(open_phone):
	"""The phone of someone who works at camp. At the end none of them keeps anything, and none had an error."""
	phones = []

	def open_staff(name: str, color_scheme: str = "light", width: int = 390) -> Page:
		page = open_phone(name, color_scheme, width)
		phones.append((page, watch_errors(page)))
		return page

	yield open_staff
	for page, errors in phones:
		expect_nothing_kept(page, MEDICINE, STORY, NOTE)
		assert errors == []


def accept_medicine(nurse: Page, name: str) -> None:
	"""The nurse counts ten tablets of the only medicine of the camper *name*."""
	nurse.goto("/camp/staff/arrivals")
	card = nurse.get_by_role("region", name="Waiting for you").get_by_role("article", name=name)
	tap(card, "Accept")
	nurse.get_by_label("How many are there?").fill("10")
	tap(get_sheet(nurse), "Accept")
	expect(nurse.get_by_role("article", name=name).get_by_text("Left: 10")).to_be_visible()


def give_medicine(nurse: Page, name: str) -> None:
	nurse.goto("/camp/staff/med-pass")
	card = nurse.get_by_role("article", name=name)
	tap(card, "Given")
	expect(card.get_by_text("Left: 9")).to_be_visible()


def test_a_camp_week_from_its_first_hour_to_its_last(open_staff, camp, run_on_site):
	counselor, nurse = open_staff(COUNSELOR), open_staff(NURSE)
	gate, manager = (open_gate(open_staff(name), "arrive") for name in (GATE, MANAGER))

	def open_headcount(count: str) -> None:
		counselor.goto("/camp/staff/headcount")
		expect(counselor.get_by_text(count, exact=True)).to_be_visible()

	open_headcount("0 of 2")
	expect(counselor.get_by_text("Nobody of this camp week is checked in")).to_be_visible()
	check_screen(counselor)

	gate.search("flowriver")
	expect(gate.person("Sam Flowriver")).to_contain_text("Cabin: Eagle Cabin")
	expect(gate.person("Sam Flowriver")).to_contain_text("Please go to the nurse with 1 medicine")
	gate.tap("Check In All (2)")
	expect(gate.person("Sam Flowriver")).to_contain_text("Here since")
	accept_medicine(nurse, "Sam Flowriver")

	open_headcount("0 of 1")
	expect(counselor.get_by_text("Nobody of this camp week is checked in")).to_have_count(0)
	expect(counselor.get_by_role("region", name="Not in the count")).to_contain_text("Ben")
	counselor.get_by_role("checkbox", name="Sam").tap()
	tap(counselor, "Everyone Is Here")
	expect(counselor.get_by_text("1 of 1")).to_be_visible()

	run_on_site("campit.tests.flow_camp_day.begin_pass", label=camp["label"])
	give_medicine(nurse, "Sam Flowriver")
	counselor.goto(f"/camp/staff/camper/{camp['Sam']}")
	expect(counselor.get_by_role("region", name="What you need to know")).to_be_visible()
	expect(counselor.get_by_text(MEDICINE)).to_have_count(0)

	report_a_fall(counselor)
	incident = run_on_site("campit.tests.flow_cabin.get_incident")
	assert (incident["narrative"], incident["people"]) == (STORY, ["Sam"])
	nurse.goto("/camp/staff/visits")
	tap(nurse, "New Visit")
	get_sheet(nurse).get_by_role("button", name="Sam Flowriver").tap()
	nurse.get_by_label("What is wrong?").fill("A scraped knee")
	tap(nurse, "Save")
	expect(nurse.get_by_role("heading", name="In the health center")).to_be_visible()
	counselor.goto("/camp/staff/headcount")
	expect(counselor.get_by_text("None of your campers is at camp now.")).to_be_visible()
	expect(counselor.get_by_role("region", name="Not in the count")).to_contain_text("In the health center")
	expect(counselor.get_by_text("A scraped knee")).to_have_count(0)
	nurse.get_by_role("button", name="Sam Flowriver").tap()
	close_visit(nurse, "Returned to Activity")
	expect(nurse.get_by_text("Nobody is in the health center")).to_be_visible()
	open_headcount("0 of 1")

	run_on_site("campit.tests.flow_camp_day.begin_last_day")
	gate.open("depart")
	gate.search("flowriver")
	expect(gate.person("Sam Flowriver")).to_contain_text("Please get 1 medicine from the nurse")
	expect(gate.page.get_by_text(NOTE).first).to_be_visible()
	expect(gate.page.get_by_role("radio", name="Eva Flowriver")).to_be_visible()
	expect(gate.page.get_by_role("radio", name="Tom Flowriver")).to_have_count(0)
	expect(gate.page.get_by_text("Keep the child, and call the director.").last).to_be_visible()
	expect(gate.page.get_by_role("button", name="Somebody Else")).to_have_count(0)
	check_screen(gate.page)

	manager.open("depart")
	manager.search("Sam")
	manager.tap("Somebody Else")
	sheet = get_sheet(manager.page)
	sheet.get_by_label("First and last name").fill("Tom Flowriver")
	sheet.get_by_label("Why?").fill("He says that it is his turn")
	tap(sheet, "Release Sam and Zoe")
	expect(sheet.get_by_role("alert")).to_contain_text("The red note of Sam Flowriver")
	expect(sheet.get_by_role("button", name="Release Sam and Zoe")).to_be_disabled()
	check_screen(manager.page)
	tap(sheet, "Go back")
	stays = run_on_site("campit.tests.flow_gate.get_stays")
	assert stays == {name: ["On Site", None, False] for name in ("Sam", "Zoe")}

	gate.choose("Eva Flowriver")
	gate.tap("Release Sam and Zoe")
	expect(gate.person("Sam Flowriver")).to_contain_text("with Eva Flowriver")
	stays = run_on_site("campit.tests.flow_gate.get_stays")
	assert stays == {name: ["Released", "Eva Flowriver", False] for name in ("Sam", "Zoe")}

	nurse.goto("/camp/staff/arrivals")
	going_home = nurse.get_by_role("region", name="Medicines that go home")
	tap(going_home.get_by_role("article", name="Sam Flowriver"), "Everything Went Home")
	expect(going_home).to_have_count(0)
	counselor.goto("/camp/staff/headcount")
	expect(counselor.get_by_role("region", name="Not in the count")).to_contain_text("Has left")


def report_a_fall(counselor: Page) -> None:
	counselor.goto("/camp/staff/report")
	counselor.get_by_role("radio", name="Injury").tap()
	counselor.get_by_role("radio", name=re.compile("^Minor")).tap()
	counselor.get_by_label("What happened?").fill(STORY)
	tap(counselor, "Add Someone")
	counselor.get_by_role("button", name="Sam Flowriver").tap()
	tap(counselor, "Send Report")
	expect(counselor.get_by_text("Thank you. The camp has your report.")).to_be_visible()


def test_a_day_camp_from_the_morning_to_the_next_one(open_staff, open_phone, camp, run_on_site):
	run_on_site("campit.tests.flow_gate.forget", name="Max")
	home, nurse = open_phone(PARENT, "dark", 320), open_staff(NURSE, "dark", 320)
	gate = open_gate(open_staff(GATE, "dark", 320), "depart")
	expect(gate.page.get_by_role("region", name="Not released")).to_contain_text("Max Flowday")
	check_screen(gate.page)

	gate.open("arrive")
	expect(gate.page.get_by_role("button", name="Flow Staff Day Camp")).to_contain_text("still to come: 2")
	gate.search("Leo")
	expect(gate.person("Leo Flowday")).to_contain_text("Please go to the nurse with 1 medicine")
	gate.tap("Check In All (2)")
	expect(gate.person("Leo Flowday")).to_contain_text("Here since")
	accept_medicine(nurse, "Leo Flowday")
	run_on_site("campit.tests.flow_camp_day.begin_pass", label=camp["label"])
	give_medicine(nurse, "Leo Flowday")

	home.goto("/camp")
	code = home.get_by_text("Pickup code for today").first.locator("+ p").inner_text()
	check_screen(home)
	gate.open("depart")
	gate.search(code)
	expect(gate.person("Leo Flowday")).to_contain_text("1 medicine is with the nurse")
	gate.choose("Kay Flowday")
	gate.tap("Release Leo and Max")
	expect(gate.person("Leo Flowday")).to_contain_text("with Kay Flowday")
	stays = run_on_site("campit.tests.flow_gate.get_stays")
	assert stays == {name: ["Released", "Kay Flowday", False] for name in ("Leo", "Max")}

	run_on_site("campit.tests.flow_camp_day.begin_next_day")
	home.goto("/camp")
	expect(home.get_by_role("heading", name="Leo Flowday")).to_be_visible()
	expect(home.get_by_text("Pickup code for today")).to_have_count(0)
	gate.open("arrive")
	expect(gate.page.get_by_role("button", name="Flow Staff Day Camp")).to_contain_text("still to come: 2")
	gate.open("depart")
	gate.field.fill(code)
	expect(gate.page.get_by_text("A pickup code is only for today.")).to_be_visible()
	check_screen(gate.page)
