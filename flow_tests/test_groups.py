# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A church group on the phone: its families join with the link or the code, and its leader sees who comes."""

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
	expect(page.get_by_text("Confirmed if a place is still free")).to_have_count(2)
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


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_the_leader_sees_who_comes_and_gives_places_back(open_phone, group, run_on_site, color_scheme):
	page = open_phone("Camp User", color_scheme)
	leader, errors = Family(page), watch_errors(page)
	page.goto("/camp")
	page.get_by_role("navigation").get_by_text("Group", exact=True).tap()
	leader.see("Flow Chapel")
	expect(page.get_by_text(group["code"], exact=True)).to_be_visible()
	expect(page.get_by_text("Nobody has registered with this group yet.")).to_be_visible()
	check_screen(page)

	run_on_site("campit.tests.flow_groups.join", group=group["group"])
	page.reload()
	expect(page.get_by_role("heading", name="Anna Flowfamily")).to_be_visible()
	expect(page.get_by_text("Confirmed", exact=True)).to_be_visible()
	assert get_counts(page) == {"Held for you": "2", "Taken": "1", "Free": "1"}

	leader.tap("Give back places")
	page.get_by_label("How many places?").fill("2")
	leader.tap("Give back")
	expect(page.get_by_text("Enter a number from 1 to 1.")).to_be_visible()
	check_screen(page)
	page.get_by_label("How many places?").fill("1")
	leader.tap("Give back")
	expect(page.get_by_role("dialog")).to_have_count(0)
	expect(page.get_by_role("button", name="Give back places")).to_have_count(0)
	assert get_counts(page) == {"Held for you": "1", "Taken": "1", "Free": "0"}

	leader.tap("Write a note")
	check_screen(page)
	page.get_by_role("textbox", name="Notes").fill("Anna and Grace stay together.")
	leader.tap("Save")
	expect(page.get_by_text("Anna and Grace stay together.")).to_be_visible()
	assert errors == []


def test_the_leader_types_a_wrong_address(open_phone, group):
	page = open_phone("Camp User", width=320)
	leader = Family(page)
	page.goto("/camp/group")
	leader.see("Flow Chapel")
	check_screen(page)
	leader.tap("Invite by email")
	leader.tap("Send the emails")
	expect(page.get_by_text("Enter an email address.")).to_be_visible()
	page.get_by_label("Email addresses").fill("ruth@example.com, paul@example")
	leader.tap("Send the emails")
	expect(page.get_by_text("Please check this address: paul@example")).to_be_visible()
	check_screen(page)


def test_a_family_without_a_group_has_no_group_tab(open_phone, group):
	page = open_phone("Camp Family")
	page.goto("/camp")
	expect(page.get_by_role("navigation").get_by_text("Home", exact=True)).to_be_visible()
	expect(page.get_by_role("navigation").get_by_text("Group", exact=True)).to_have_count(0)
	page.goto("/camp/group")
	Family(page).see("You do not lead a group now")
	check_screen(page)


def get_counts(page) -> dict[str, str]:
	"""{name: number} of the places of the group."""
	rows = page.get_by_role("region", name="Places").locator("dl > div")
	return {row.locator("dt").inner_text(): row.locator("dd").inner_text() for row in rows.all()}
