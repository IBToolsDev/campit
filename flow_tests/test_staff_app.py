# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The staff app on a phone: the way in, the tabs of each job, and what stays on the phone."""

import re

import pytest
from playwright.sync_api import Page, expect
from test_camp_app import check_screen, open_tab, watch_errors

NOT_COMPLETE = "Your staff checks are not complete. Please ask the camp office."
# By the flow user: where the staff app opens, and its tabs.
JOBS = {
	"Camp Counselor": ("cabin", ["Cabin", "Schedule", "Report", "Me"]),
	"Camp Gate Volunteer": ("arrive", ["Arrive", "Depart", "Me"]),
	"Camp Nurse": ("med-pass", ["Med Pass", "Visits", "Arrivals", "Me"]),
	"Camp Office": ("today", ["Today", "Message", "Me"]),
}


@pytest.fixture
def staff_week(password, run_on_site):
	"""{title: name} of the camp week in campit/tests/flow_staff_app.py, new for each test."""
	yield run_on_site("campit.tests.flow_staff_app.make")
	run_on_site("campit.tests.flow_staff_app.remove")


def get_tabs(page: Page) -> list[str]:
	return page.locator("[data-slot=mobile-nav-item]").all_inner_texts()


@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
@pytest.mark.parametrize("name", JOBS)
def test_each_job_has_its_tabs(open_phone, staff_week, name, color_scheme, width):
	page = open_phone(name, color_scheme, width)
	errors = watch_errors(page)
	screen, tabs = JOBS[name]
	page.goto("/camp/staff")
	page.wait_for_url(f"**/camp/staff/{screen}")
	expect(page.locator("header").get_by_text("Flow Staff Week")).to_be_visible()
	assert get_tabs(page) == tabs
	for tab in tabs[1:]:
		page.get_by_role("navigation").get_by_text(tab, exact=True).tap()
		expect(page.locator("[data-slot=mobile-nav-item][data-state=active]")).to_have_text(tab)
		expect(page.locator("main h1")).to_be_visible()
		check_screen(page)
	assert errors == []


def test_a_parent_who_serves_finds_the_staff_app_from_home_and_goes_back(open_phone, staff_week):
	page = open_phone("Camp Counselor")
	open_tab(page, "Home")
	page.get_by_role("link", name="Open your staff tools").tap()
	page.wait_for_url("**/camp/staff/cabin")

	page.get_by_role("navigation").get_by_text("Me", exact=True).tap()
	expect(page.get_by_text("You serve as Counselor")).to_be_visible()
	page.get_by_role("link", name="My Family").tap()
	expect(page.get_by_role("heading", level=1)).to_contain_text("Welcome")
	page.get_by_role("button", name="Your menu").tap()
	page.get_by_role("menuitem", name="Staff tools").tap()
	page.wait_for_url("**/camp/staff/cabin")


@pytest.mark.parametrize("name", ["Camp Gate Volunteer", "Camp Office"])
def test_someone_without_a_family_starts_at_their_work(open_phone, staff_week, name):
	page = open_phone(name)
	page.goto("/camp")
	page.wait_for_url(f"**/camp/staff/{JOBS[name][0]}")


def test_a_camp_manager_takes_the_gate_and_the_phone_remembers_it(open_phone, staff_week):
	page = open_phone("Camp Office")
	page.goto("/camp/staff/me")
	page.get_by_role("button", name=re.compile("^Gate")).tap()
	expect(page.locator("main h1")).to_have_text(re.compile("^(Arrive|Depart)$"))
	page.goto("/camp/staff")
	expect(page.locator("main h1")).to_have_text(re.compile("^(Arrive|Depart)$"))
	assert get_tabs(page) == ["Arrive", "Depart", "Me"]
	# A link to a page of the other job, as in a notice, brings the other tabs.
	page.goto("/camp/staff/today")
	expect(page.locator("main h1")).to_have_text("Today")
	assert get_tabs(page) == ["Today", "Message", "Me"]


def test_the_office_gives_a_counselor_the_gate_and_takes_it_away(open_phone, staff_week):
	office, phone = open_phone("Camp Office", width=1280), open_phone("Camp Counselor")
	person = office.request.get("/api/resource/Cmp Person", params={"filters": '{"first_name": "Micah"}'})
	office.goto(f"/desk/cmp-person/{person.json()['data'][0]['name']}")
	for button, jobs in (("Let Them Work at the Gate", 2), ("Take the Gate Away", 0)):
		office.get_by_role("button", name=button).click()
		office.locator(".modal.show").get_by_role("button", name="Yes", exact=True).click()
		expect(office.get_by_role("button", name=button)).to_have_count(0)
		phone.goto("/camp/staff/me")
		expect(phone.get_by_text("You serve as Counselor")).to_be_visible()
		expect(phone.locator("main section li")).to_have_count(jobs)


def test_a_page_of_a_job_that_the_user_does_not_have_leads_to_their_own(open_phone, staff_week):
	page = open_phone("Camp Counselor")
	page.goto("/camp/staff/med-pass")
	page.wait_for_url("**/camp/staff/cabin")
	page.goto("/camp/staff/nothing")
	expect(page.get_by_text("This page is not here")).to_be_visible()


@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
def test_a_family_finds_nothing_there(open_phone, staff_week, color_scheme, width):
	page = open_phone("Camp Family", color_scheme, width)
	errors = watch_errors(page)
	page.goto("/camp/staff/cabin")
	expect(page.get_by_role("heading", level=1)).to_have_text("You have no work here right now")
	assert get_tabs(page) == []
	check_screen(page)
	page.get_by_role("link", name="My Family").tap()
	expect(page.get_by_role("heading", level=1)).to_contain_text("Welcome")
	expect(page.get_by_role("link", name="Open your staff tools")).to_have_count(0)
	assert errors == []


def test_a_check_that_ends_closes_the_app_of_a_counselor(open_phone, staff_week, run_on_site):
	page = open_phone("Camp Counselor")
	page.goto("/camp/staff/me")
	expect(page.get_by_text("You serve as Counselor")).to_be_visible()
	run_on_site("campit.tests.flow_staff_app.end_checks")
	# As when the phone comes out of a pocket.
	page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
	expect(page.get_by_text(NOT_COMPLETE)).to_be_visible()
	assert get_tabs(page) == []
	check_screen(page)


def test_a_nurse_works_on_and_reads_it_on_me(open_phone, staff_week, run_on_site):
	run_on_site("campit.tests.flow_staff_app.end_checks")
	page = open_phone("Camp Nurse")
	page.goto("/camp/staff/me")
	expect(page.get_by_text(NOT_COMPLETE)).to_be_visible()
	assert get_tabs(page) == JOBS["Camp Nurse"][1]
	check_screen(page)


def test_the_header_says_when_the_connection_is_lost(open_phone, staff_week):
	page = open_phone("Camp Counselor")
	page.goto("/camp/staff/me")
	expect(page.get_by_text("You serve as Counselor")).to_be_visible()
	expect(page.get_by_text("No connection")).to_have_count(0)
	page.context.set_offline(True)
	expect(page.get_by_text("No connection")).to_be_visible()
	check_screen(page)
	# What was there stays.
	page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
	expect(page.get_by_text("You serve as Counselor")).to_be_visible()
	page.context.set_offline(False)
	expect(page.get_by_text("No connection")).to_have_count(0)


def test_the_phone_keeps_the_last_job_and_nothing_else(open_phone, staff_week):
	page = open_phone("Camp Office")
	page.goto("/camp/staff/me")
	page.get_by_role("button", name=re.compile("^Gate")).tap()
	page.wait_for_url(re.compile("/camp/staff/(arrive|depart)$"))
	page.evaluate("navigator.serviceWorker.ready.then(() => true)")
	page.get_by_role("navigation").get_by_text("Me", exact=True).tap()
	page.get_by_role("button", name="Sign Out").tap()
	page.wait_for_url("**/camp/sign-in**")

	assert page.evaluate("Object.keys(localStorage).filter((key) => key.startsWith('campit'))") == [
		"campit:job"
	]
	assert page.evaluate("localStorage.getItem('campit:job')") == "Gate"
	kept = page.evaluate(
		"""async () => {
			const found = [];
			for (const name of await caches.keys())
				for (const request of await (await caches.open(name)).keys()) found.push(new URL(request.url).pathname);
			return found;
		}"""
	)
	assert kept
	assert not [path for path in kept if not re.match("/assets/campit/|/camp_offline$", path)], kept
