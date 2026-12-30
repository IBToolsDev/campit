# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Today and Message on the phone of a Camp Manager."""

import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Page, expect
from test_camp_app import check_screen, watch_errors
from test_forms import expect_nothing_kept
from test_gate import MANAGER
from test_nurse import SIZES, get_sheet, tap

HEALTH_FACTS = ("Cetirizine", "Headache")
SECRET, STORY = "What the kitchen helper said", "A tree fell on the dining hall. Everyone is safe."


@pytest.fixture
def camp(password, run_on_site):
	"""{title or first name: name} of the camp weeks and registrations in campit/tests/flow_director.py, new for each
	test.
	"""
	yield run_on_site("campit.tests.flow_director.make")
	run_on_site("campit.tests.flow_director.remove")


@pytest.fixture
def open_director(open_phone, camp):
	"""A page of the director on the phone. At the end the phone keeps nothing, and the page had no error."""
	phones = []

	def open_director(screen: str, color_scheme: str = "light", width: int = 390) -> Page:
		page = open_phone(MANAGER, color_scheme, width)
		phones.append((page, watch_errors(page)))
		page.goto(f"/camp/staff/{screen}")
		expect(page.locator("main h1")).to_be_visible()
		return page

	yield open_director
	for page, errors in phones:
		expect_nothing_kept(page, *HEALTH_FACTS, SECRET, STORY, "Flowgate")
		assert errors == []


def get_tile(page: Page, label: str):
	return page.get_by_role("button", name=re.compile(rf"^\d+ {label}"))


@SIZES
def test_today_shows_the_camp_at_a_glance(open_director, color_scheme, width):
	page = open_director("today", color_scheme, width)
	lines = page.get_by_role("region", name="Needs you now").get_by_role("listitem")
	expect(lines).to_have_count(3)
	expect(lines.nth(0)).to_contain_text("Urgent: Safety")
	expect(lines.nth(0)).to_contain_text("Ben Flowgate (Eagle Cabin)")
	expect(lines.nth(1)).to_contain_text("Not released on an earlier day: 1")
	expect(lines.nth(2)).to_contain_text("Staff checks not complete")
	expect(page.get_by_text("5 at camp, and 6 still to come")).to_be_visible()
	check_screen(page)

	for label, count in {"Campers at camp": 5, "Still to come": 6, "Came today": 5}.items():
		expect(get_tile(page, label)).to_contain_text(str(count))
		get_tile(page, label).tap()
		expect(get_sheet(page).get_by_role("listitem")).to_have_count(count)
		check_screen(page)
		page.keyboard.press("Escape")
		expect(page.get_by_role("dialog")).to_have_count(0)

	lines.nth(1).get_by_role("link").tap()
	expect(page.get_by_role("region", name="Not released")).to_contain_text("Max Flowday")


def test_today_asks_once_and_says_nothing_about_health(open_director):
	page = open_director("message")
	asked = []
	page.on("request", lambda request: "/api/" in request.url and asked.append(urlsplit(request.url).path))
	with page.expect_response(lambda response: "campit.today.get_today" in response.url) as loaded:
		page.get_by_role("navigation").get_by_text("Today", exact=True).tap()
	expect(get_tile(page, "In the health center")).to_contain_text("1")
	loaded.value.finished()
	assert [path for path in asked if not path.endswith("get_staff_app")] == [urlsplit(loaded.value.url).path]
	assert loaded.value.request.timing["responseEnd"] < 2_000

	get_tile(page, "In the health center").tap()
	expect(get_sheet(page).get_by_role("listitem")).to_have_text(re.compile("Zoe Flowriver"))
	page.keyboard.press("Escape")
	get_tile(page, "Open incidents").tap()
	expect(get_sheet(page).get_by_role("listitem")).to_have_count(1)
	for word in (*HEALTH_FACTS, SECRET):
		assert word not in loaded.value.text()
		expect(page.get_by_text(word)).to_have_count(0)


@SIZES
def test_an_urgent_message_leaves_once_and_says_whom_to_call(open_director, run_on_site, color_scheme, width):
	page = open_director("message", color_scheme, width)
	check_screen(page)
	page.get_by_role("link", name=re.compile("^Urgent Message")).tap()
	expect(page.get_by_text("At camp now: 3 families")).to_be_visible()
	expect(page.get_by_text("This site can't send texts yet")).to_be_visible()
	words = page.locator("textarea")
	expect(words).to_have_value("What has happened: \nWhere to call: +1 555 010 0100")
	tap(page, "Send to 2 families")
	expect(page.get_by_text("Write what has happened.")).to_be_visible()
	check_screen(page)

	words.fill(f"{STORY}\nWhere to call: +1 555 010 0100")
	tap(page, "Send to 2 families")
	expect(get_sheet(page).get_by_role("heading", name="Send it to 2 families now?")).to_be_visible()
	expect(get_sheet(page)).to_contain_text(STORY)
	check_screen(page)
	get_sheet(page).get_by_role("button", name="Yes, Send It Now").dblclick()

	expect(page.get_by_text("On its way: 0 of 2 emails and texts have left")).to_be_visible()
	emails = run_on_site("campit.tests.flow_director.deliver")
	subject = "Urgent message from "
	assert {address: len(found) for address, found in emails.items()} == {
		"flow-eva@example.com": 1,
		"flow-lea@example.com": 1,
	}
	assert all(found[0].startswith(subject) for found in emails.values())

	# The page asks again by itself.
	expect(page.get_by_text("It reached 2 of 3 families")).to_be_visible()
	nobody = page.locator("section", has=page.get_by_role("heading", name="Call 1 family now"))
	expect(nobody.get_by_role("article")).to_have_count(1)
	expect(nobody.get_by_role("article")).to_contain_text("Gus Flowbus")
	expect(nobody.get_by_role("link")).to_have_attribute("href", "tel:+1 555 234 0101")
	expect(page.get_by_text("Tom Flowriver")).to_have_count(0)
	check_screen(page)

	page.goto("/camp/staff/message")
	page.get_by_role("link", name=re.compile(f"^{subject}")).tap()
	expect(page.get_by_text("It reached 2 of 3 families")).to_be_visible()


def test_a_message_to_the_staff_of_the_camp_week(open_director, run_on_site):
	page = open_director("message/staff")
	# It begins with the camp week that has staff.
	staffed = page.get_by_role("radio", name="Flow Staff Week")
	expect(staffed).to_be_checked()
	page.get_by_role("radio", name="Flow Staff Day Camp").tap()
	expect(page.get_by_text("Nobody serves in this camp week.").first).to_be_visible()
	staffed.tap()
	tap(page, "Send to 1 of the Staff")
	expect(page.get_by_text("Write a subject.")).to_be_visible()
	page.get_by_label("Subject").fill("We meet at 9 tonight")
	page.locator("textarea").fill("Please come to the lodge.")
	check_screen(page)
	tap(page, "Send to 1 of the Staff")
	expect(page.get_by_text("Your message is on its way")).to_be_visible()
	check_screen(page)
	assert run_on_site("campit.tests.flow_director.deliver") == {
		"flow-micah@example.com": ["We meet at 9 tonight"]
	}
