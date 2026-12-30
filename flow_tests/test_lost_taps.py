# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The network goes in the middle of a tap: each tap of the staff app that writes something, once with a request that
never reaches the camp, and once with an answer that gets lost. The screen says so, also to a screen reader, somebody
taps again, and it has happened once.

test_gate.py does the same with a payment, and campit/tests/test_urgent.py with an urgent message that stopped on its
way.
"""

import re
from collections.abc import Callable
from pathlib import Path

import pytest
from playwright.sync_api import Locator, Page, Route, expect
from test_camp_app import check_screen
from test_gate import MANAGER, open_gate
from test_nurse import NURSE, get_card, get_sheet, tap, tap_menu

SORRY = "This did not work. Check your internet connection, and try again."
PAGES = Path(__file__).parents[1] / "frontend/src/pages/staff"
ELSEWHERE = {"campit.arrive.record_payment", "campit.urgent.send_again"}
LOSSES = pytest.mark.parametrize("lost", ["request", "answer"])


class Network:
	"""The connection of a phone, which breaks when a test says so."""

	def __init__(self, page: Page, lost: str):
		self.page, self.lost = page, lost

	def lose(self, method: str, act: Callable, done: Locator, again: Callable | None = None) -> None:
		"""Do *act*, whose call of *method* gets lost, and do it, or *again*, once more when the screen still asks for it."""
		cut = []

		def cut_off(route: Route) -> None:
			cut.append(route.request.method)
			if self.lost == "answer":
				route.fetch()
			route.abort()

		sorry = self.page.get_by_text(SORRY)
		expect(done).to_have_count(0)
		self.page.route(f"**/{method}", cut_off, times=1)
		act()
		expect(done.or_(sorry).first).to_be_visible()
		assert cut == ["POST"]
		check_screen(self.page)
		try:
			# Some screens load again by themselves, and show what the camp has.
			expect(done).to_be_visible(timeout=1_000)
		except AssertionError:
			(again or act)()
			expect(done).to_be_visible()


@pytest.fixture
def make(password, run_on_site) -> Callable:
	"""Make the camp of a module in campit/tests, such as flow_nurse, new for each test."""
	made = []

	def make(module: str) -> dict:
		made.append(module)
		return run_on_site(f"campit.tests.{module}.make")

	yield make
	for module in made:
		run_on_site(f"campit.tests.{module}.remove")


@pytest.fixture
def get_written(run_on_site) -> Callable:
	return lambda: run_on_site("campit.tests.flow_lost_taps.get_written")


def test_every_tap_that_writes_is_here():
	"""A new call of the staff app that writes needs a step below."""
	source = "\n".join(path.read_text() for path in PAGES.rglob("*.[vt][us]*"))
	found = set(re.findall(r'(?:post|send)(?:<[^>]*>)?\(\s*"(campit[\w.]+)"', source))
	found |= {f"campit.cmp_health.medicines.{name}" for name in re.findall(r'\bchange\(\s*"(\w+)"', source)}
	assert len(found) > 15
	steps = Path(__file__).read_text()
	assert {name for name in found - ELSEWHERE if f'"{name}"' not in steps} == set()


@LOSSES
def test_the_gate(open_phone, make, run_on_site, get_written, lost):
	make("flow_director")
	run_on_site("campit.tests.flow_lost_taps.wait_for_the_office", name="Kim")
	page = open_phone(MANAGER)
	network, gate = Network(page, lost), open_gate(page, "depart")
	sheet = page.get_by_role("dialog")
	gate.search("Sam")
	gate.choose("Eva Flowriver")
	gone = gate.person("Sam Flowriver").get_by_text("with Eva Flowriver")
	network.lose("campit.depart.release", lambda: gate.tap("Release Sam and Zoe"), gone)

	gate.open("depart")
	late = page.get_by_role("region", name="Not released")
	tap(late, "They Went Home")
	sheet.get_by_role("checkbox", name="Max Flowday").tap()
	page.get_by_label("Why?").fill("His mother says so")
	end = "They Went Home (1)"
	network.lose("campit.depart.end_stays", lambda: tap(sheet, end), page.get_by_text("Saved"))
	expect(late).to_have_count(0)

	gate.open("arrive")
	gate.search("Leo")
	arrived = gate.person("Leo Flowday").get_by_text("Here since")
	network.lose("campit.arrive.check_in", lambda: gate.tap("Check In All (2)"), arrived)
	page.get_by_role("button", name="Undo the arrival of Leo Flowday").tap()
	page.get_by_label("Why?").fill("That was his brother")
	can_come = page.get_by_role("button", name="Check In Leo")
	network.lose("campit.arrive.undo", lambda: tap(sheet, "Undo"), can_come)

	gate.search("Kim")
	expect(page.get_by_role("button", name="Check In Lou")).to_be_visible()
	can_come = page.get_by_role("button", name="Check In All (2)")
	network.lose("campit.arrive.confirm_place", lambda: gate.tap("Confirm This Place"), can_come)
	assert get_written() == {"Cmp Check In": ["On Site", "Undone"]}


@LOSSES
def test_the_nurse_at_the_table(open_phone, make, run_on_site, get_written, lost):
	make("flow_nurse")
	page = open_phone(NURSE)
	network = Network(page, lost)
	page.goto("/camp/staff/arrivals")

	ben = get_card(page, "Ben", "Waiting for you")

	def refuse() -> None:
		tap(ben, "Refuse")
		page.get_by_label("Why does the camp not take it?").fill("No label on the bottle")
		tap(get_sheet(page), "Refuse")

	waiting = page.get_by_role("region", name="Waiting for you")
	find = page.get_by_label("Find a camper")
	find.fill("ben")
	ben = get_card(page, "Ben")
	network.lose(
		"campit.cmp_health.medicines.refuse_medicine", refuse, ben.get_by_text("No label on the bottle")
	)
	expect(waiting).to_have_count(0)
	tap(ben, "Accept After All")
	page.get_by_label("How many are there?").fill("20")
	left = ben.get_by_text("Left: 20")
	network.lose("campit.cmp_health.medicines.accept", lambda: tap(get_sheet(page), "Accept"), left)

	find.fill("clara")
	clara = get_card(page, "Clara")
	tap(clara, "Add a Medicine")
	page.get_by_label("Name of the medicine").fill("Melatonin")
	page.get_by_label("At bedtime").check()
	page.get_by_label("How much?").fill("1 mg")
	tap(page, "Add")

	melatonin = clara.get_by_text("Melatonin")
	first_dose = page.get_by_role("heading", name="First dose at camp")

	def accept() -> None:
		tap(get_sheet(page), "Accept")
		expect(first_dose.or_(melatonin)).to_be_visible()

	def save() -> None:
		tap(get_sheet(page), "Save")

	def accept_again() -> None:
		"""When only the answer was lost, the medicine is there, and nobody asks for its first dose again."""
		accept()
		if first_dose.is_visible():
			save()

	accept()
	network.lose("campit.cmp_health.medicines.add_medicine", save, melatonin, accept_again)

	def stop() -> None:
		tap_menu(page, clara, "Melatonin", "Stop")
		page.get_by_label("Why?").fill("The parent forgot it")
		tap(get_sheet(page), "Stop")

	def give_back() -> None:
		tap_menu(page, clara, "Melatonin", "Returned")
		tap(get_sheet(page), "Returned")

	network.lose("campit.cmp_health.medicines.stop", stop, clara.get_by_text("Stopped"))
	network.lose("campit.cmp_health.medicines.give_back", give_back, clara.get_by_text("Returned"))
	written = {"Cmp Medication": ["Accepted", "Pending", "Refused", "Returned"]}
	assert get_written() == written
	run_on_site("campit.tests.flow_nurse.stay_on")
	page.reload()
	anna = get_card(page, "Anna", "Waiting for you")
	taken = get_card(page, "Anna").get_by_text("Accepted").nth(1)
	network.lose("campit.cmp_health.medicines.take_over", lambda: tap(anna, "Take Over"), taken)
	written["Cmp Medication"][:0] = ["Accepted", "Accepted"]
	assert get_written() == written


@LOSSES
def test_the_nurse_on_her_round(open_phone, make, get_written, lost):
	make("flow_nurse")
	page = open_phone(NURSE)
	network = Network(page, lost)
	page.goto("/camp/staff/med-pass")
	anna, clara = get_card(page, "Anna"), get_card(page, "Clara").last
	status = anna.get_by_role("status")
	network.lose(
		"campit.cmp_health.med_pass.record_dose", lambda: tap(anna, "Given"), status.get_by_text("Given")
	)
	tap(anna, "Correct")
	page.get_by_role("radio", name="Held").check()
	page.get_by_label("Why do you correct it?").fill("She has a fever")
	held = status.get_by_text("Held")
	network.lose("campit.cmp_health.med_pass.correct_dose", lambda: tap(page, "Save"), held)

	def count() -> None:
		tap_menu(page, clara, "Fluticasone", "Count Again")
		page.get_by_label("How many are there now?").fill("40")
		tap(page, "Save")
		page.get_by_label("How many does the camper take at once?").fill("2")
		tap(page, "Save")

	network.lose("campit.cmp_health.medicines.count_again", count, clara.get_by_text("Left: 40"))

	page.get_by_role("link", name="Give Something as Needed").tap()
	page.get_by_role("button", name="Anna Flownurse").tap()
	page.get_by_role("radio", name="Salbutamol").check()
	page.get_by_label("What does the camper need it for?").fill("She breathes fast")
	network.lose(
		"campit.cmp_health.as_needed.record_as_needed",
		lambda: tap(page, "Given"),
		page.get_by_text("The dose is written down."),
	)

	page.goto("/camp/staff/visits")
	tap(page, "New Visit")
	page.get_by_role("button", name="Anna Flownurse").tap()
	page.get_by_label("What is wrong?").fill("Headache")
	row = page.get_by_role("button", name="Anna Flownurse").filter(has_text="Headache")
	network.lose("campit.cmp_health.visits.save_visit", lambda: tap(page, "Save"), row)
	row.tap()
	page.get_by_role("radio", name="Returned to Activity").check()
	empty = page.get_by_text("Nobody is in the health center")
	network.lose("campit.cmp_health.visits.save_visit", lambda: tap(page, "Save and Close"), empty)
	assert get_written() == {
		"Cmp Medication Dose": ["Given", "Given", "Held"],
		"Cmp Health Visit": ["Closed"],
	}


@LOSSES
def test_the_counselor(open_phone, make, get_written, lost):
	cabin = make("flow_cabin")
	page = open_phone("Camp Counselor")
	network = Network(page, lost)
	page.goto(f"/camp/staff/camper/{cabin['Jonah']}")
	page.get_by_role("button", name="Record a Decision").tap()
	page.get_by_role("radio", name="Salvation").tap()
	page.get_by_label("Notes").fill("After the campfire")
	network.lose(
		"campit.decisions.record_decision",
		lambda: tap(page, "Save"),
		page.locator("main").get_by_text("After the campfire"),
	)

	page.goto("/camp/staff/report")
	page.get_by_role("radio", name="Injury").tap()
	page.get_by_role("radio", name=re.compile("^Minor")).tap()
	page.get_by_label("What happened?").fill("Jonah fell on the wet steps")
	thanks = page.get_by_text("Thank you. The camp has your report.")
	network.lose("campit.incidents.report_incident", lambda: tap(page, "Send Report"), thanks)

	page.goto(f"/camp/staff/camper/{cabin['Daniel']}")
	level = page.get_by_role("radio", name="Beginner")
	network.lose("campit.cabin_life.save_swim_level", level.tap, page.get_by_text("Tested on"))
	expect(level).to_be_checked()

	page.goto("/camp/staff/headcount")
	tap(page, "Report Missing")
	page.get_by_role("checkbox", name="Levi Sullivan").tap()
	network.lose(
		"campit.cabin_life.report_missing",
		lambda: tap(page, "Tell the Camp Managers"),
		page.get_by_text("The camp managers have been told."),
		again=lambda: tap(page, "Try again"),
	)
	assert get_written() == {"Cmp Incident": ["Minor", "Urgent"], "Cmp Decision": ["Salvation"]}


@LOSSES
def test_the_director(open_phone, make, get_written, lost):
	make("flow_director")
	page = open_phone(MANAGER)
	network = Network(page, lost)
	page.goto("/camp/staff/message")
	page.get_by_role("link", name=re.compile("^Urgent Message")).tap()
	page.locator("textarea").fill("A tree fell on the dining hall. Everyone is safe.")
	tap(page, "Send to 2 families")
	sheet = page.get_by_role("dialog")
	network.lose(
		"campit.urgent.send_urgent",
		lambda: tap(sheet, "Yes, Send It Now"),
		page.get_by_text("On its way: 0 of 2 emails and texts have left"),
	)

	page.goto("/camp/staff/message/staff")
	page.get_by_role("radio", name="Flow Staff Week").tap()
	page.get_by_label("Subject").fill("We meet at 9 tonight")
	page.locator("textarea").fill("Please come to the lodge.")
	on_its_way = page.get_by_text("Your message is on its way")
	network.lose("campit.urgent.message_staff", lambda: tap(page, "Send to 1 of the Staff"), on_its_way)
	assert get_written() == {"Cmp Message": ["Email", "Email"]}
