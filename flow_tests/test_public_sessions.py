# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The camp weeks on a phone, for a guest and for a family that is signed in: from the list to Register."""

import re

import pytest
from conftest import PHONE, get_accessibility_faults
from playwright.sync_api import Page, expect

LIST = "/camp/sessions"
WEEK = "Flow Week Junior"


@pytest.fixture(scope="module", autouse=True)
def weeks(run_on_site):
	run_on_site("campit.tests.flow_sessions.make")
	yield
	run_on_site("campit.tests.flow_sessions.remove")


@pytest.fixture
def open_guest(browser, site_url):
	contexts = []

	def open_guest(color_scheme: str = "light", width: int = PHONE["width"]) -> Page:
		context = browser.new_context(
			base_url=site_url,
			viewport={**PHONE, "width": width},
			is_mobile=True,
			has_touch=True,
			color_scheme=color_scheme,
		)
		contexts.append(context)
		return context.new_page()

	yield open_guest
	for context in contexts:
		context.close()


def fits_the_screen(page: Page) -> bool:
	return page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [390, 320])
def test_the_list_and_a_week_are_accessible_and_fit(open_guest, color_scheme, width):
	page = open_guest(color_scheme, width)
	page.goto(LIST)
	expect(page.get_by_role("link", name=WEEK)).to_be_visible()
	assert get_accessibility_faults(page) == []
	assert fits_the_screen(page)

	page.get_by_role("link", name=WEEK).click()
	expect(page.get_by_role("heading", level=1, name=WEEK)).to_be_visible()
	expect(page.get_by_role("link", name="Register")).to_be_in_viewport()
	assert get_accessibility_faults(page) == []
	assert fits_the_screen(page)


def test_a_guest_goes_from_the_list_to_the_sign_in_for_that_week(open_guest):
	page = open_guest()
	page.goto(LIST)
	page.get_by_role("link", name=WEEK).click()
	week = page.url.rsplit("/", 1)[1]

	page.get_by_role("link", name="Register").click()

	expect(page).to_have_url(re.compile(rf"/camp/sign-in\?redirect-to=.*{week}"))
	expect(page.get_by_role("heading", level=1, name="Sign in")).to_be_visible()


def test_a_week_that_is_not_open_yet_says_when_and_has_no_register(open_guest):
	page = open_guest()
	page.goto(LIST)
	page.get_by_role("link", name="Flow Week Later").click()

	expect(page.get_by_text("Opens on")).to_be_visible()
	expect(page.get_by_role("link", name="Register")).to_have_count(0)


def test_a_family_that_is_signed_in_goes_straight_to_register(open_phone):
	page = open_phone("Camp Family")
	page.goto(LIST)
	page.get_by_role("link", name=WEEK).click()

	expect(page.get_by_role("link", name="Register")).to_have_attribute(
		"href", re.compile(r"^/camp/register\?session=")
	)
	assert get_accessibility_faults(page) == []


def test_an_address_of_no_week_leads_back_to_the_list(open_guest):
	page = open_guest()
	response = page.goto(f"{LIST}/CSES-9999")

	assert response.status == 404
	page.get_by_role("link", name="See all camp weeks").click()
	expect(page.get_by_role("heading", level=1, name="Camp weeks")).to_be_visible()
