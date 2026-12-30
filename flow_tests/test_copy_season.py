# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The office copies a season from the list of camp weeks: most of it, then the rest."""

import re

import pytest
from conftest import fits_the_screen, get_accessibility_faults
from playwright.sync_api import Locator, Page, expect
from test_cabins import NO_SOCKET
from test_camp_app import watch_errors


@pytest.fixture
def season(password, run_on_site):
	"""{title: name} of the camp weeks in campit/tests/flow_copy_season.py, new for each test."""
	yield run_on_site("campit.tests.flow_copy_season.make")
	run_on_site("campit.tests.flow_copy_season.remove")


def open_list(page: Page, title: str = "Flow Copy Junior Camp"):
	page.goto("/desk/cmp-session", wait_until="domcontentloaded")
	page.wait_for_function("window.cur_list?.filter_area", timeout=30_000)
	# Frappe keeps the filter of the last test, and a new camp week can get the name of one that was deleted.
	page.evaluate("cur_list.filter_area.clear()")
	expect(page.locator(".result")).to_contain_text(title)


def open_dialog(page: Page) -> Locator:
	if page.viewport_size["width"] > 1000:
		page.get_by_role("button", name="Copy Season", exact=True).click()
	else:
		page.locator(".menu-btn-group > button").tap()
		page.get_by_role("menuitem", name="Copy Season").tap()
	dialog = page.get_by_role("dialog").filter(has_text="First Day of the First Camp Week")
	expect(dialog).to_be_visible()
	# It moves while it opens.
	page.wait_for_timeout(300)
	return dialog


def copy(dialog: Locator):
	dialog.get_by_role("button", name="Copy Season", exact=True).click()
	expect(dialog).to_have_count(0)


@pytest.mark.parametrize("width", [1280, 390])
def test_the_office_copies_a_season_in_two_steps(open_phone, season, width):
	page = open_phone("Camp Office", width=width)
	errors = watch_errors(page)
	open_list(page)
	dialog = open_dialog(page)
	ticks, note = dialog.get_by_role("checkbox"), dialog.get_by_text("before you publish it.")
	expect(ticks).to_have_count(4)
	expect(dialog).to_contain_text("A Sunday.")
	expect(note).to_have_text("Look at the ages and the texts of each camp week before you publish it.")
	# The fields above the camp weeks are Frappe's own.
	assert get_accessibility_faults(page, ".modal.show [data-fieldname=sessions]") == []
	assert fits_the_screen(page)

	# Another first day moves all of them, and keeps what is not ticked.
	dialog.get_by_role("checkbox", name="Day Camp").uncheck()
	first_day = dialog.locator("[data-fieldname=first_day] input")
	page.evaluate(
		"cur_dialog.set_value('first_day', frappe.datetime.add_days(cur_dialog.get_value('first_day'), 1))"
	)
	expect(dialog).to_contain_text("A Monday.")
	expect(dialog.get_by_role("checkbox", name="Family Camp")).to_be_checked()
	expect(dialog.locator(".checkbox", has_text="Family Camp")).to_contain_text(
		re.compile("Mon, .* to Sat, ")
	)
	expect(dialog.get_by_role("checkbox", name="Day Camp")).not_to_be_checked()
	moved_to = first_day.input_value()
	copy(dialog)

	expect(page.locator(".result .list-row-container:not(:has(.list-row-head))")).to_have_count(3)
	expect(page.locator(".result")).not_to_contain_text("Day Camp")

	dialog = open_dialog(page)
	expect(ticks).to_have_count(1)
	expect(first_day).to_have_value(moved_to)
	expect(dialog.locator("[data-fieldname=copies] a")).to_have_count(3)
	copy(dialog)
	expect(page.locator(".result")).to_contain_text("Day Camp")

	dialog = open_dialog(page)
	expect(dialog.locator("[data-fieldname=copies] a")).to_have_count(4)
	expect(dialog.get_by_role("button", name="Copy Season", exact=True)).to_be_hidden()
	expect(note).to_be_hidden()
	assert get_accessibility_faults(page, ".modal.show [data-fieldname=copies]") == []
	assert [error for error in errors if not NO_SOCKET.search(error)] == []


def test_a_camp_week_whose_new_day_is_over_has_no_tick(open_phone, run_on_site):
	run_on_site("campit.tests.flow_copy_season.make_with_a_past_day")
	try:
		page = open_phone("Camp Office", width=1280)
		open_list(page, "Flow Copy Winter Camp")
		dialog = open_dialog(page)
		winter = dialog.get_by_role("checkbox", name="Winter Camp")
		expect(winter).not_to_be_checked()
		expect(dialog.locator(".checkbox", has_text="Winter Camp")).to_contain_text("Its first day is over")
		expect(dialog.get_by_role("checkbox", name="Summer Camp")).to_be_checked()

		# On another first day it is still to come.
		page.evaluate(
			"cur_dialog.set_value('first_day', frappe.datetime.add_days(cur_dialog.get_value('first_day'), 14))"
		)
		expect(winter).to_be_checked()
		expect(dialog).not_to_contain_text("Its first day is over")
	finally:
		run_on_site("campit.tests.flow_copy_season.remove")


def test_a_camp_week_that_is_not_offered_is_named(open_phone, run_on_site):
	run_on_site("campit.tests.flow_copy_season.make_with_a_copy_in_the_same_season")
	try:
		page = open_phone("Camp Office")
		open_list(page, "Flow Copy Summer Camp")
		dialog = open_dialog(page)
		expect(dialog.get_by_role("checkbox")).to_have_count(1)
		left_out = dialog.locator("[data-fieldname=left_out]")
		expect(left_out).to_contain_text("Not in This List")
		expect(left_out.get_by_role("link")).to_have_text(re.compile("^Flow Copy Fall Camp Again"))
		expect(left_out).to_contain_text("open it and choose Duplicate.")
		assert get_accessibility_faults(page, ".modal.show [data-fieldname=left_out]") == []
		assert fits_the_screen(page)
	finally:
		run_on_site("campit.tests.flow_copy_season.remove")


def test_a_day_that_is_not_later_is_refused_and_a_nurse_has_no_button(open_phone, season):
	page = open_phone("Camp Office", width=1280)
	open_list(page)
	dialog = open_dialog(page)
	page.evaluate("cur_dialog.set_value('first_day', '2001-01-01')")
	refusal = page.get_by_role("dialog").filter(has_text="Choose a first day after")
	expect(refusal).to_be_visible()

	# The dialog still says what it offered before.
	page.keyboard.press("Escape")
	expect(dialog.get_by_role("checkbox")).to_have_count(4)
	expect(dialog.locator("[data-fieldname=first_day] input")).not_to_have_value(re.compile("2001"))

	nurse = open_phone("Camp Nurse", width=1280)
	open_list(nurse)
	expect(nurse.get_by_text("Copy Season")).to_have_count(0)
