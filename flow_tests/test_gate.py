# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Arrive and Depart on the phone of a gate volunteer, and what only a Camp Manager can do there."""

import re

import pytest
from playwright.sync_api import Page, expect
from test_camp_app import check_screen, watch_errors

GATE, MANAGER, PARENT = "Camp Gate Volunteer", "Camp Office", "Camp Family"
CALL = "Keep the child, and call the director."
# A camera that sees one picture, as the scanner asks the browser for it.
CAMERA = """(picture) => {
	navigator.mediaDevices.getUserMedia = async () => {
		const image = new Image();
		image.src = picture;
		await image.decode();
		const canvas = Object.assign(document.createElement("canvas"), { width: 640, height: 640 });
		const paper = canvas.getContext("2d");
		setInterval(() => {
			paper.fillStyle = "white";
			paper.fillRect(0, 0, 640, 640);
			paper.drawImage(image, 170, 170, 300, 300);
		}, 100);
		return canvas.captureStream(10);
	};
}"""

NO_CAMERA = """() => {
	navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException("", "NotAllowedError"));
}"""


@pytest.fixture
def camp(password, run_on_site):
	"""{title or first name: name} of the camp weeks and registrations in campit/tests/flow_gate.py, new for each
	test.
	"""
	yield run_on_site("campit.tests.flow_gate.make")
	run_on_site("campit.tests.flow_gate.remove")


@pytest.fixture
def paid_camp(camp, run_on_site):
	"""The same camp, which takes money: the Flowgate family owes 237.50."""
	run_on_site("campit.tests.flow_gate.take_money", mode="Pay at Camp")
	return camp


@pytest.fixture
def may_show_money(request) -> bool:
	return "paid_camp" in request.fixturenames


class Gate:
	"""One of the two tabs on a phone."""

	def __init__(self, page: Page):
		self.page = page

	def open(self, tab: str):
		self.page.goto(f"/camp/staff/{tab}")
		expect(self.field).to_be_focused()

	@property
	def field(self):
		return self.page.get_by_role("search").get_by_role("textbox")

	def search(self, text: str):
		self.field.fill(text)
		expect(self.page.get_by_text(re.compile("^Found: [1-9]"))).to_be_attached()

	@property
	def owed(self):
		return self.page.get_by_role("main").get_by_text("Still to pay")

	def person(self, name: str):
		return self.page.get_by_role("main").get_by_role("listitem").filter(has_text=name)

	def tap(self, button: str):
		self.page.get_by_role("button", name=button, exact=True).tap()

	def choose(self, adult: str):
		self.page.get_by_role("radio", name=adult).check()


def open_gate(page: Page, tab: str) -> Gate:
	gate = Gate(page)
	gate.open(tab)
	return gate


@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
def test_a_family_arrives(open_phone, camp, run_on_site, color_scheme, width):
	page = open_phone(GATE, color_scheme, width)
	errors = watch_errors(page)
	gate = open_gate(page, "arrive")
	check_screen(page)

	gate.search("flowgate")
	expect(gate.person("Ada Flowgate")).to_contain_text("Something is missing that the camp needs first.")
	expect(gate.person("Ada Flowgate")).to_contain_text("Flow Waiver")
	expect(gate.person("Mia Flowgate")).to_contain_text("Please go to the nurse with 2 medicines")
	expect(page.get_by_text("Flow One")).to_have_count(0)
	expect(page.get_by_role("button", name="Check In Anyway")).to_have_count(0)
	check_screen(page)

	gate.tap("Check In All (2)")
	expect(gate.person("Ben Flowgate")).to_contain_text("Here since")
	expect(gate.person("Mia Flowgate")).to_contain_text("Here since")
	check_screen(page)
	stays = run_on_site("campit.tests.flow_gate.get_stays")
	assert {name: stay[0] for name, stay in stays.items()} == {"Ben": "On Site", "Mia": "On Site"}

	page.get_by_role("button", name="Undo the arrival of Ben Flowgate").tap()
	page.get_by_role("dialog").get_by_role("button", name="Undo").tap()
	expect(page.get_by_text("Write down why.")).to_be_visible()
	check_screen(page)
	page.get_by_label("Why?").fill("Another Ben")
	page.get_by_role("dialog").get_by_role("button", name="Undo").tap()
	expect(gate.person("Ben Flowgate")).not_to_contain_text("Here since")
	assert run_on_site("campit.tests.flow_gate.get_stays")["Ben"][0] == "Undone"
	# The same tap for the same child is a new one now.
	gate.tap("Check In Ben")
	expect(gate.person("Ben Flowgate")).to_contain_text("Here since")
	assert errors == []


def test_the_next_search_is_ready_after_the_last_tap(open_phone, camp):
	gate = open_gate(open_phone(GATE), "arrive")
	gate.search("Leo")
	gate.person("Leo Flowday").wait_for()
	gate.tap("Check In All (2)")
	expect(gate.person("Leo Flowday")).to_contain_text("Here since")
	expect(gate.field).to_be_focused()
	expect(gate.field).to_have_value("")
	gate.search("Sam")
	expect(gate.person("Sam Flowriver")).to_be_visible()
	expect(gate.person("Leo Flowday")).to_have_count(0)


def test_a_bus_is_ticked_from_the_list(open_phone, camp, run_on_site):
	page = open_phone(GATE, "dark")
	gate = open_gate(page, "arrive")
	page.get_by_role("button", name=re.compile("^Flow Staff Week")).tap()
	expect(page.get_by_role("heading", name="Not here yet")).to_be_visible()
	expect(page.get_by_role("checkbox")).to_have_count(8)
	for name in ("Kim Flowbus", "Ada Flowgate"):
		page.get_by_role("checkbox", name=name).check()
	check_screen(page)
	gate.tap("Check In (2)")
	expect(page.get_by_role("checkbox")).to_have_count(7)
	expect(page.get_by_role("alert").filter(has_text="Ada Flowgate")).to_contain_text("Something is missing")
	assert list(run_on_site("campit.tests.flow_gate.get_stays")) == ["Kim"]


def test_a_camp_manager_checks_in_with_a_reason(open_phone, camp, run_on_site):
	page = open_phone(MANAGER)
	gate = open_gate(page, "arrive")
	gate.search("Ada")
	gate.tap("Check In Anyway")
	expect(page.get_by_role("dialog").get_by_role("checkbox", name="Ada Flowgate")).to_be_checked()
	check_screen(page)
	page.get_by_label("Why?").fill("The mother signs tonight")
	page.get_by_role("dialog").get_by_role("button", name="Check In Anyway").tap()
	expect(gate.person("Ada Flowgate")).to_contain_text("Here since")
	expect(gate.person("Ada Flowgate")).to_contain_text("Flow Waiver")
	assert run_on_site("campit.tests.flow_gate.get_stays")["Ada"][0] == "On Site"


@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
def test_a_camp_manager_records_what_a_family_brings(open_phone, paid_camp, run_on_site, color_scheme, width):
	page = open_phone(MANAGER, color_scheme, width)
	errors = watch_errors(page)
	gate = open_gate(page, "arrive")
	gate.search("flowgate")
	expect(gate.owed).to_contain_text("$237.50")
	check_screen(page)

	gate.tap("Record Payment")
	sheet = page.get_by_role("dialog")
	amount = sheet.get_by_label("Amount")
	expect(amount).to_have_value("237.5")
	amount.fill("")
	sheet.get_by_role("button", name="Record Payment").tap()
	expect(sheet.get_by_text("Enter an amount above 0.")).to_be_visible()
	amount.fill("300")
	expect(sheet.get_by_text("$62.50 more than what is still to pay.")).to_be_visible()
	sheet.get_by_role("radio", name="Check").check()
	sheet.get_by_label("Check or Reference Number").fill("1041")
	check_screen(page)
	amount.fill("100")
	expect(sheet.get_by_text("more than what is still to pay")).to_have_count(0)
	sheet.get_by_role("button", name="Record Payment").tap()

	expect(page.get_by_role("dialog")).to_have_count(0)
	expect(gate.owed).to_contain_text("$137.50")
	gate.tap("Record Payment")
	expect(sheet.get_by_label("Amount")).to_have_value("137.5")
	sheet.get_by_role("button", name="Record Payment").tap()
	expect(page.get_by_text("Payment recorded: $137.50")).to_be_visible()
	expect(gate.owed).to_have_count(0)
	payments = run_on_site("campit.tests.flow_gate.get_payments")["payments"]
	assert payments == [[100, "Check", "1041"], [137.5, "Cash", None]]
	assert errors == []


def test_the_money_of_a_family_is_stored_once(open_phone, paid_camp, run_on_site):
	page = open_phone(MANAGER)
	gate = open_gate(page, "arrive")
	gate.search("flowgate")
	gate.tap("Record Payment")
	sheet = page.get_by_role("dialog")

	def lose_the_answer(route):
		route.fetch()
		route.abort()

	page.route("**/campit.arrive.record_payment", lose_the_answer, times=1)
	sheet.get_by_label("Amount").fill("100")
	sheet.get_by_role("button", name="Record Payment").tap()
	expect(sheet.get_by_role("alert")).to_be_visible()
	sheet.get_by_role("button", name="Record Payment").tap()
	expect(sheet.get_by_role("alert")).to_contain_text("Still to pay now: $137.50.")
	sheet.get_by_role("button", name="Go back").tap()
	expect(gate.owed).to_contain_text("$137.50")
	assert run_on_site("campit.tests.flow_gate.get_payments")["payments"] == [[100, "Cash", None]]


def test_a_gate_volunteer_sees_no_amount(open_phone, paid_camp):
	page = open_phone(GATE)
	gate = open_gate(page, "arrive")
	with page.expect_response(lambda answer: "search=flowgate" in answer.url) as answer:
		gate.search("flowgate")
	assert not re.search(r"account|balance|237\.5|87\.5", answer.value.text())
	expect(gate.person("Ben Flowgate")).to_be_visible()
	expect(gate.owed).to_have_count(0)
	expect(page.get_by_role("button", name="Record Payment")).to_have_count(0)


@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
def test_a_family_leaves_with_one_tap_on_the_adult_and_one_on_release(
	open_phone, camp, run_on_site, color_scheme, width
):
	run_on_site("campit.tests.flow_gate.let_in", names=["Sam", "Zoe"])
	page = open_phone(GATE, color_scheme, width)
	errors = watch_errors(page)
	gate = open_gate(page, "depart")
	check_screen(page)
	gate.search("0101")
	expect(gate.person("Sam Flowriver")).to_be_visible()
	expect(page.get_by_text("Tall, about 45, with a red beard")).to_be_visible()
	expect(page.get_by_text("Don't show this to the adult.")).to_be_visible()
	expect(page.get_by_text("Carl Reed")).to_have_count(0)
	expect(page.get_by_text(CALL).last).to_be_visible()
	expect(page.get_by_role("button", name="Somebody Else")).to_have_count(0)
	check_screen(page)

	# The grandmother may take one of the two.
	gate.choose("June Flowriver")
	expect(gate.person("Sam Flowriver")).to_contain_text(
		"Stays here. June Flowriver is not on the list of Sam."
	)
	gate.tap("Release Zoe")
	expect(gate.person("Zoe Flowriver")).to_contain_text(re.compile("Left at .* with June Flowriver"))
	expect(page.get_by_role("radio", name="June Flowriver")).to_have_count(0)
	gate.choose("Tom Flowriver")
	gate.tap("Release Sam")
	expect(gate.person("Sam Flowriver")).to_contain_text("with Tom Flowriver")
	expect(gate.field).to_be_focused()
	expect(page.get_by_text("red beard")).to_have_count(0)
	check_screen(page)

	page.get_by_role("button", name="Undo the release of Sam Flowriver").tap()
	page.get_by_label("Why?").fill("They came back")
	page.get_by_role("dialog").get_by_role("button", name="Undo").tap()
	expect(gate.person("Sam Flowriver")).not_to_contain_text("Left at")
	stays = run_on_site("campit.tests.flow_gate.get_stays")
	assert stays == {"Sam": ["On Site", None, False], "Zoe": ["Released", "June Flowriver", False]}
	assert errors == []


def test_an_adult_who_left_the_list_since_the_search_takes_nobody(open_phone, camp, run_on_site):
	run_on_site("campit.tests.flow_gate.let_in", names=["Zoe"])
	page = open_phone(GATE)
	gate = open_gate(page, "depart")
	gate.search("Zoe")
	gate.choose("June Flowriver")
	run_on_site("campit.tests.flow_gate.take_off_the_list", person_name="June Flowriver")
	gate.tap("Release Zoe")
	expect(page.get_by_role("alert").filter(has_text="Zoe Flowriver")).to_contain_text("Call the director")
	expect(page.get_by_role("radio", name="June Flowriver")).to_have_count(0)
	assert run_on_site("campit.tests.flow_gate.get_stays")["Zoe"][0] == "On Site"


@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
def test_a_camp_manager_answers_a_second_question(open_phone, camp, run_on_site, color_scheme, width):
	run_on_site("campit.tests.flow_gate.let_in", names=["Sam", "Zoe"])
	page = open_phone(MANAGER, color_scheme, width)
	gate = open_gate(page, "depart")
	gate.search("Sam")
	gate.tap("Somebody Else")
	sheet = page.get_by_role("dialog")
	sheet.get_by_label("First and last name").fill("Carl Reed")
	sheet.get_by_label("Why?").fill("The judge changed it")
	sheet.get_by_role("button", name="Release Sam and Zoe").tap()
	expect(sheet.get_by_role("alert")).to_contain_text(
		"The red note of Sam Flowriver means someone with this name."
	)
	expect(sheet.get_by_role("button", name="Release Sam and Zoe")).to_be_disabled()
	check_screen(page)
	# His sister waits for the answer too.
	stays = run_on_site("campit.tests.flow_gate.get_stays")
	assert [stays["Sam"][0], stays["Zoe"][0]] == ["On Site", "On Site"]

	# Another name is a new question, and not a yes.
	sheet.get_by_role("checkbox").check()
	sheet.get_by_label("First and last name").fill("Carl  Reed")
	sheet.get_by_role("button", name="Release Sam and Zoe").tap()
	expect(sheet.get_by_role("alert")).to_be_visible()
	assert run_on_site("campit.tests.flow_gate.get_stays")["Sam"][0] == "On Site"
	sheet.get_by_role("checkbox").check()
	sheet.get_by_role("button", name="Release Sam and Zoe").tap()
	expect(gate.person("Sam Flowriver")).to_contain_text("with Carl")
	assert run_on_site("campit.tests.flow_gate.get_stays")["Sam"][::2] == ["Released", True]


def test_a_group_leaves_by_bus_without_the_child_who_has_a_red_note(open_phone, camp, run_on_site):
	run_on_site("campit.tests.flow_gate.let_in", names=["Gus", "Kim", "Lou"])
	page = open_phone(GATE)
	gate = open_gate(page, "depart")
	gate.search("flow chapel")
	expect(gate.person("Gus Flowbus")).to_contain_text("Does not leave with the group.")
	expect(page.get_by_text("His uncle")).to_have_count(0)
	check_screen(page)
	gate.tap("Release Group (2)")
	expect(gate.person("Kim Flowbus")).to_contain_text("with Paul Flowbus")
	stays = run_on_site("campit.tests.flow_gate.get_stays")
	assert {name: stay[0] for name, stay in stays.items()} == {
		"Gus": "On Site",
		"Kim": "Released",
		"Lou": "Released",
	}
	gate.tap("Open the card of Gus")
	expect(page.get_by_text("His uncle")).to_be_visible()
	expect(page.get_by_role("radio", name="Ida Flowbus")).to_be_visible()
	# The leader may take him too, once the gate has read the note.
	expect(page.get_by_role("radio", name="Paul Flowbus")).to_be_visible()


def test_the_day_code_on_home_finds_the_card(open_phone, camp, run_on_site):
	home, page = open_phone(PARENT), open_phone(GATE)
	home.goto("/camp")
	expect(home.get_by_role("heading", name="Leo Flowday")).to_be_visible()
	expect(home.get_by_text("Pickup code for today")).to_have_count(0)
	gate = open_gate(page, "arrive")
	gate.search("Leo")
	gate.tap("Check in Leo Flowday")
	expect(page.get_by_text("Pickup code for today")).to_be_visible()

	home.goto("/camp")
	expect(home.get_by_text("Pickup code for today")).to_have_count(1)
	code = home.get_by_text("Pickup code for today").locator("+ p").inner_text()
	check_screen(home)
	gate.open("depart")
	gate.search(code.lower())
	gate.choose("Kay Flowday")
	gate.tap("Release Leo")
	expect(gate.person("Leo Flowday")).to_contain_text("with Kay Flowday")
	home.goto("/camp")
	expect(home.get_by_role("heading", name="Leo Flowday")).to_be_visible()
	expect(home.get_by_text("Pickup code for today")).to_have_count(0)


def test_the_camera_reads_the_pass_of_the_family(open_phone, camp):
	home, page = open_phone(PARENT), open_phone(GATE)
	home.goto(f"/camp/pass/{camp['Leo']}")
	picture = home.get_by_role("img", name="The pass of Leo Flowday").get_attribute("src")
	gate = open_gate(page, "arrive")
	page.evaluate(CAMERA, picture)
	sent = []
	page.on("request", lambda request: sent.append(request.method))
	gate.tap("Scan")
	expect(gate.person("Leo Flowday")).to_be_visible()
	# No picture leaves the phone.
	assert set(sent) == {"GET"}
	expect(page.get_by_role("dialog")).to_have_count(0)


def test_without_a_camera_the_search_stays(open_phone, camp):
	page = open_phone(GATE)
	gate = open_gate(page, "arrive")
	page.evaluate(NO_CAMERA)
	gate.tap("Scan")
	expect(page.get_by_role("alert")).to_contain_text("The camera did not open.")
	check_screen(page)
	gate.tap("Search by Name")
	gate.search("Leo")


def test_a_pass_of_nobody(open_phone, camp):
	page = open_phone(GATE)
	gate = open_gate(page, "depart")

	def ask_for_another_pass(route):
		route.continue_(url=route.request.url.replace("search=Leo", "pass_key=nobody"))

	page.route("**/campit.depart.find_departures?search=*", ask_for_another_pass)
	gate.field.fill("Leo")
	expect(page.get_by_role("alert")).to_contain_text("We can't find this pass. Please search by name.")
	check_screen(page)


def test_a_tap_whose_answer_got_lost_makes_nothing_twice(open_phone, camp, run_on_site):
	page = open_phone(GATE)
	gate = open_gate(page, "arrive")
	gate.search("Leo")

	def lose_answer(route):
		route.fetch()
		route.abort()

	page.route("**/campit.arrive.check_in", lose_answer)
	gate.tap("Check In All (2)")
	expect(page.get_by_text("This did not work.")).to_be_visible()
	page.unroute("**/campit.arrive.check_in")
	gate.tap("Check In All (2)")
	expect(gate.person("Leo Flowday")).to_contain_text("Here since")
	assert run_on_site("campit.tests.flow_gate.count_stays")["rows"] == 2


def test_the_phone_keeps_nobody_from_the_gate(open_phone, camp):
	page = open_phone(GATE)
	gate = open_gate(page, "depart")
	gate.search("Flowgate")
	expect(gate.person("Ben Flowgate")).to_be_visible()
	assert page.url.endswith("/camp/staff/depart")
	assert "Flowgate" not in page.title()
	kept = page.evaluate("JSON.stringify([{...localStorage}, {...sessionStorage}, history.state])")
	assert "Flowgate" not in kept and "Ben" not in kept
