# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A church group on the phone: its families join with the link or the code."""

import pytest
from playwright.sync_api import expect
from test_camp_app import check_screen, watch_errors
from test_register import DONE, REVIEW, WEEKS, WHO, Family

CHURCH, WEEK = "With Flow Chapel", "Flow Camp Together"


@pytest.fixture
def group(password, run_on_site):
	"""{code, group} of the church group in campit/tests/flow_groups.py, new for each test."""
	yield run_on_site("campit.tests.flow_groups.make")
	run_on_site("campit.tests.flow_groups.remove")


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_a_family_joins_with_the_link(open_phone, group, password, color_scheme):
	page = open_phone(None, color_scheme)
	family, errors = Family(page), watch_errors(page)
	page.goto(f"/camp/join/{group['code']}")
	family.see(WEEK)
	expect(page.get_by_text(CHURCH)).to_be_visible()
	check_screen(page)
	family.tap("Register", "link")
	family.see("Sign in")
	family.sign_in("Camp Family", password)

	family.see(WHO)
	expect(page.get_by_text(CHURCH)).to_be_visible()
	for child in ("Anna", "Ethan"):
		family.pick(child)
	check_screen(page)
	family.tap("Continue")
	family.see(WEEKS)
	for child in ("Anna", "Ethan"):
		place = page.get_by_role("group", name=child)
		expect(place.get_by_role("checkbox", name=WEEK)).to_be_checked()
		expect(place.get_by_text("Few left").last).to_be_visible()
	family.tap("Continue")
	for child in ("Anna", "Ethan"):
		family.see(f"Questions for {child}")
		family.tap("Continue")

	family.see(REVIEW)
	expect(page.get_by_text(CHURCH)).to_have_count(2)
	expect(page.get_by_text("Confirmed at once")).to_have_count(2)
	check_screen(page)
	family.tap("Register now")
	family.see(DONE)
	expect(page.get_by_text("Confirmed", exact=True)).to_have_count(2)
	assert errors == []


def test_a_family_types_the_code(open_phone, group):
	page = open_phone("Camp Family", width=320)
	family = Family(page)
	page.goto("/camp/register")
	family.see(WHO)
	family.tap("I have a group code")
	page.get_by_role("textbox", name="Group code").fill("WRNGCDE2")
	family.tap("Use this code")
	expect(page.get_by_role("dialog").get_by_text("No open group has this code")).to_be_visible()
	check_screen(page)

	page.get_by_role("textbox", name="Group code").fill(group["code"].lower())
	family.tap("Use this code")
	expect(page.get_by_role("dialog")).to_have_count(0)
	expect(page.get_by_text(CHURCH)).to_be_visible()
	check_screen(page)
	family.tap("Leave the group")
	expect(page.get_by_text(CHURCH)).to_have_count(0)


def test_a_group_that_closes_on_the_way_stops_nobody(open_phone, group, run_on_site):
	page = open_phone("Camp Family")
	family = Family(page)
	page.goto(f"/camp/register?join={group['code']}")
	family.see(WHO)
	family.pick("Anna")
	family.tap("Continue")
	family.see(WEEKS)
	family.tap("Continue")
	family.see("Questions for Anna")
	family.tap("Continue")
	family.see(REVIEW)

	closed = {"doctype": "Cmp Group Reservation", "name": group["group"], "fieldname": "status"}
	run_on_site("frappe.client.set_value", **closed, value="Closed")
	family.tap("Register now")
	expect(page.get_by_role("alert")).to_contain_text("No open group has this code")
	expect(page.get_by_text(CHURCH)).to_have_count(0)
	family.tap("Register now")
	family.see(DONE)

	page.goto(f"/camp/join/{group['code']}")
	expect(page.get_by_text("Please ask your group leader")).to_be_visible()
	check_screen(page)
