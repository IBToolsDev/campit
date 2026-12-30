# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The cabin board of the office, and the schedule that a counselor reads on a phone."""

import re

import pytest
from conftest import fits_the_screen, get_accessibility_faults
from playwright.sync_api import Page, expect
from test_camp_app import check_screen, watch_errors

EAGLE, BEAR = "Flow Eagle", "Flow Bear"
WAITING = ".cabin-board-waiting"
# A test site has no server for live messages.
NO_SOCKET = re.compile("socket.io|404")
SECONDS = re.compile(r"\d:\d\d:\d\d")


@pytest.fixture
def week(password, run_on_site):
	"""The camp week in campit/tests/flow_cabins.py, new for each test."""
	[name] = run_on_site("campit.tests.flow_cabins.make").values()
	yield name
	run_on_site("campit.tests.flow_cabins.remove")


def open_board(open_phone, week: str, **values) -> Page:
	page = open_phone("Camp Office", **values)
	page.goto(f"/desk/camp-cabin-board/{week}", wait_until="domcontentloaded")
	expect(page.locator(WAITING)).to_contain_text("Ada Flowcabin", timeout=30_000)
	return page


def get_card(page: Page, name: str):
	return page.locator(f'[data-cabin="{name}"]')


def expect_campers(page: Page, cabin: str, *first_names: str):
	"""Who is in *cabin*, or without one."""
	names = [f"{name} Flowcabin" for name in first_names]
	expect(page.locator(f'[data-cabin="{cabin}"] li .text-base-medium', has_text="Flowcabin")).to_have_text(
		names
	)


def close_message(page: Page, *words: str):
	message = page.locator(".modal.show")
	for word in words:
		expect(message).to_contain_text(word)
	page.wait_for_timeout(300)
	message.locator(".btn-modal-close").click()
	expect(message).to_have_count(0)


@pytest.mark.parametrize("color_scheme, width", [("light", 1280), ("dark", 820), ("light", 390)])
def test_taps_put_a_household_into_a_cabin_as_far_as_it_fits(open_phone, week, color_scheme, width):
	page = open_board(open_phone, week, color_scheme=color_scheme, width=width)
	errors = watch_errors(page)
	page.locator(".cabin-group-head", has_text="Flowcabin").tap()
	expect(page.locator(".cabin-board-bar")).to_contain_text("Chosen: 3")
	assert get_accessibility_faults(page, ".cabin-board") == []
	get_card(page, EAGLE).get_by_role("button").tap()

	close_message(page, "Not Moved: 1", "Cleo Flowcabin", f"{EAGLE} is full.")
	expect_campers(page, EAGLE, "Ada", "Beth")
	expect(get_card(page, EAGLE)).to_contain_text("2 of 2")
	expect(get_card(page, EAGLE)).to_contain_text("Full")
	# She stays chosen, for the next cabin.
	get_card(page, BEAR).get_by_role("button").tap()
	close_message(page, "Cleo Flowcabin", f"{BEAR} is for boys and men.")
	page.reload(wait_until="domcontentloaded")
	expect_campers(page, "", "Cleo", "Zoe")
	expect(page.locator(WAITING)).to_contain_text("Ada Flowcabin is in Flow Eagle.")
	assert fits_the_screen(page)
	assert [error for error in errors if not NO_SOCKET.search(error)] == []


def test_the_keyboard_does_the_same(open_phone, week):
	page = open_board(open_phone, week, width=1280)
	page.get_by_role("checkbox", name="Zoe Flowcabin").focus()
	page.keyboard.press("Space")
	page.keyboard.press("Enter")
	dialog = page.locator(".modal.show")
	expect(dialog).to_contain_text("Zoe Flowcabin would like to stay with: Ada Flowcabin")
	# A dialog that still fades in ignores that it should close.
	page.wait_for_function("window.cur_dialog")
	dialog.locator("select").select_option(EAGLE)
	dialog.get_by_role("button", name="Save").press("Enter")
	expect_campers(page, EAGLE, "Zoe")
	expect(dialog).to_have_count(0)

	page.get_by_role("checkbox", name="Zoe Flowcabin").focus()
	page.keyboard.press("Space")
	page.get_by_role("button", name="Take Out").press("Enter")
	expect_campers(page, "", "Ada", "Beth", "Cleo", "Zoe")


def test_dragging_and_a_move_that_somebody_else_made_first(open_phone, week, run_on_site):
	page = open_board(open_phone, week, width=1280)
	page.locator(f"{WAITING} li").first.drag_to(get_card(page, EAGLE))
	expect_campers(page, EAGLE, "Ada")

	run_on_site("campit.tests.flow_cabins.move_zoe")
	page.locator(f"{WAITING} li", has_text="Zoe Flowcabin").drag_to(get_card(page, BEAR))
	close_message(page, "Zoe Flowcabin", "Someone else has just moved them.")
	# The board shows where she is now.
	expect_campers(page, EAGLE, "Ada", "Zoe")
	expect(get_card(page, EAGLE)).to_contain_text("Met")


def test_the_search_finds_a_camper_and_lets_nobody_else_move(open_phone, week):
	page = open_board(open_phone, week, width=1280)
	page.locator(".cabin-group-head", has_text="Flowcabin").tap()
	page.locator(".page-form [data-fieldname=search] input").fill("beth")
	expect_campers(page, "", "Beth")
	expect(page.locator(".cabin-board-bar")).to_contain_text("Chosen: 1")


def test_the_schedule_of_a_duplicate_moves_with_its_first_day(open_phone, week):
	page = open_phone("Camp Office", width=1280)
	page.goto(f"/desk/cmp-session/{week}", wait_until="domcontentloaded")
	page.wait_for_function("window.cur_frm?.doc.schedule?.length")
	days = page.evaluate("""async () => {
		const get_days = () => cur_frm.doc.schedule.map((row) => row.start);
		const { start_date } = cur_frm.doc;
		const before = get_days();
		cur_frm.copy_doc();
		await new Promise((resolve) => setTimeout(resolve, 2000));
		await cur_frm.set_value("start_date", "");
		await cur_frm.set_value("start_date", frappe.datetime.add_days(start_date, 7));
		return [before.map((start) => frappe.datetime.add_days(start.split(" ")[0], 7)), get_days()];
	}""")
	assert days[1] == [f"{day} 08:00:00" for day in days[0]]
	assert len(days[1]) == 6


@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
def test_a_counselor_reads_the_schedule_of_their_cabin(open_phone, week, color_scheme, width):
	page = open_phone("Camp Counselor", color_scheme, width)
	errors = watch_errors(page)
	page.goto("/camp/staff/schedule")
	expect(page.locator("main h2")).to_contain_text("Today")
	expect(page.locator("main ol")).to_contain_text("Breakfast")
	text = page.locator("main ol").inner_text()
	assert [word in text for word in ("Football", "Canoeing", "Tea with Ruth", "Archery")] == [
		True,
		True,
		False,
		False,
	]
	check_screen(page)

	page.get_by_role("button", name="The day after").tap()
	expect(page.locator("main ol")).to_contain_text("Night Hike")
	page.get_by_role("button", name="The day after").tap()
	expect(page.get_by_text("Nothing on this day yet")).to_be_visible()
	check_screen(page)
	for _day in range(3):
		page.get_by_role("button", name="The day before").tap()
	expect(page.get_by_role("button", name="The day before")).to_be_disabled()
	assert errors == []


def test_the_times_of_a_rotation_have_no_seconds(open_phone, week):
	page = open_phone("Camp Office", width=1280)
	page.goto(f"/desk/cmp-session/{week}", wait_until="domcontentloaded")
	page.locator(".section-head", has_text="Schedule").click(timeout=30_000)
	errors = watch_errors(page)
	page.get_by_role("button", name="Fill Rotation", exact=True).click()
	dialog = page.locator(".modal.show")
	times = dialog.locator("[data-fieldname='blocks'] .grid-body")
	expect(times).to_contain_text("10:00")
	expect(times).not_to_contain_text(SECONDS)

	# What somebody types shows in the same way.
	times.locator("[data-fieldname='start']").first.click()
	start = times.locator("input[data-fieldname='start']").first
	expect(start).to_have_value("10:00")
	start.fill("09:15")
	start.press("Tab")
	expect(times.locator("[data-fieldname='start']").first).to_contain_text("09:15")
	expect(times).not_to_contain_text(SECONDS)

	dialog.locator("[data-fieldname='activities'] textarea").fill("Archery\nCrafts\nCanoeing")
	dialog.get_by_role("button", name="Show Result", exact=True).click()
	result = page.locator(".modal.show table.table-bordered")
	expect(result).to_contain_text("09:15 to ")
	expect(result).not_to_contain_text(SECONDS)
	assert not [error for error in errors if not NO_SOCKET.search(error)]
