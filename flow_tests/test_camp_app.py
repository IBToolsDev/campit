# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The web app as a family sees it on a phone: each tab, in light and dark, narrow and with large text."""

import re

import pytest
from conftest import get_accessibility_faults
from playwright.sync_api import Page, expect

TABS = {"Home": "/camp", "Register": "/camp/register", "Forms": "/camp/forms"}
TITLES = {
	"Home": re.compile("^Welcome"),
	# The second one when a camp week is open on this site.
	"Register": re.compile("^(Register|Who is going to camp[?])$"),
	"Forms": "Forms",
}
# Every text at twice its size. A larger browser font would not do: many of frappe-ui's sizes are in pixels.
DOUBLE_THE_TEXT = """() => {
	const sizes = [...document.querySelectorAll("body, body *")]
		.map((element) => [element, parseFloat(getComputedStyle(element).fontSize)]);
	for (const [element, size] of sizes) element.style.fontSize = `${size * 2}px`;
}"""


def watch_errors(page: Page) -> list[str]:
	errors = []
	page.on("pageerror", lambda error: errors.append(str(error)))
	page.on("console", lambda message: message.type == "error" and errors.append(message.text))
	return errors


def expect_title(page: Page, tab: str):
	expect(page.locator("main h1")).to_have_text(TITLES[tab])


def open_tab(page: Page, tab: str):
	page.goto(TABS[tab])
	expect_title(page, tab)


def assert_no_sideways_scroll(page: Page):
	wider = page.evaluate(
		"""() => [...document.querySelectorAll("*")]
			.filter((element) => element.scrollWidth > element.clientWidth + 1)
			.filter((element) => ["auto", "scroll"].includes(getComputedStyle(element).overflowX)
				|| element === document.documentElement)
			.map((element) => element.tagName + "." + element.className)"""
	)
	assert not wider, f"{page.url} scrolls sideways: {wider}"
	assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def check_screen(page: Page):
	assert get_accessibility_faults(page) == []
	assert_no_sideways_scroll(page)


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
@pytest.mark.parametrize("tab", TABS)
def test_a_tab_is_accessible_and_logs_no_error(open_phone, tab, color_scheme):
	page = open_phone("Camp User", color_scheme)
	errors = watch_errors(page)
	open_tab(page, tab)

	expect(page.locator("html")).to_have_attribute("data-theme", color_scheme)
	assert get_accessibility_faults(page) == []
	assert errors == []


def test_the_tab_bar_opens_each_tab(open_phone):
	page = open_phone("Camp User")
	errors = watch_errors(page)
	open_tab(page, "Home")

	for name in reversed(TABS):
		page.get_by_role("navigation").get_by_text(name, exact=True).tap()
		expect_title(page, name)
	assert errors == []


def test_a_new_family_says_who_they_are_and_then_gets_the_app(open_phone):
	page = open_phone("New Family")
	errors = watch_errors(page)
	page.goto("/camp")
	expect(page.locator("main h1")).to_have_text("About you")
	expect(page.get_by_role("navigation")).to_have_count(0)
	assert get_accessibility_faults(page) == []

	page.get_by_label("Mobile phone").fill("+1 555 010 0199")
	page.get_by_role("button", name="Continue").tap()
	expect_title(page, "Home")
	assert errors == []


@pytest.mark.parametrize("width", [390, 320])
@pytest.mark.parametrize("tab", TABS)
def test_a_tab_fits_the_screen(open_phone, tab, width):
	page = open_phone("Camp User", width=width)
	open_tab(page, tab)

	assert_no_sideways_scroll(page)


@pytest.mark.parametrize("width", [390, 320])
@pytest.mark.parametrize("tab", TABS)
def test_a_tab_fits_the_screen_with_text_at_200_percent(open_phone, tab, width):
	page = open_phone("Camp User", width=width)
	open_tab(page, tab)
	title = "parseFloat(getComputedStyle(document.querySelector('main h1')).fontSize)"
	before = page.evaluate(title)
	page.evaluate(DOUBLE_THE_TEXT)

	assert page.evaluate(title) == 2 * before
	assert_no_sideways_scroll(page)
