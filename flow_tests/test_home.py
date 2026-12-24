# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Home of a family on a phone: the cards, the pass, and giving a place back."""

import pytest
from playwright.sync_api import expect
from test_camp_app import check_screen, open_tab, watch_errors


@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
def test_a_guardian_cancels_in_three_taps_and_the_next_camper_gets_the_place(
	open_phone, weeks, run_on_site, color_scheme, width
):
	page = open_phone("Camp Family", color_scheme, width)
	errors, requests = watch_errors(page), []
	page.on("request", lambda request: "/api/" in request.url and requests.append(request.url))
	open_tab(page, "Home")
	expect(page.get_by_text("Confirmed")).to_be_visible()
	assert len(requests) == 1, requests
	check_screen(page)

	page.get_by_role("button", name="Cancel registration of Anna Flowfamily for Flow Camp Mini").tap()
	check_screen(page)
	page.get_by_role("radio", name="Sick or hurt").tap()
	page.get_by_role("button", name="Cancel registration", exact=True).tap()

	expect(page.get_by_text("Cancelled")).to_be_visible()
	expect(page.get_by_role("button", name="Cancel registration")).to_have_count(0)
	check_screen(page)
	waiting = {"doctype": "Cmp Registration", "filters": {"attendee_name": "Clara Flowfamily"}}
	assert run_on_site("frappe.client.get_value", **waiting, fieldname="status") == {"status": "Confirmed"}
	assert errors == []


@pytest.mark.parametrize("color_scheme, width", [("light", 320), ("dark", 390)])
def test_the_pass_of_a_camper(open_phone, weeks, color_scheme, width):
	page = open_phone("Camp Family", color_scheme, width)
	errors = watch_errors(page)
	open_tab(page, "Home")
	page.get_by_role("link", name="Show pass of Anna Flowfamily for Flow Camp Mini").tap()

	code = page.get_by_role("img", name="The pass of Anna Flowfamily")
	expect(code).to_be_in_viewport(ratio=1)
	assert code.evaluate("(image) => image.naturalWidth") > 0
	check_screen(page)

	page.get_by_role("link", name="Back").tap()
	expect(page.get_by_role("heading", level=1)).to_contain_text("Welcome")
	assert errors == []


def test_an_other_adult_sees_no_card_of_the_children(open_phone, weeks):
	page = open_phone("Camp Counselor")
	open_tab(page, "Home")

	expect(page.get_by_text("Who is going to camp?")).to_be_visible()
	expect(page.get_by_text("Anna")).to_have_count(0)
	expect(page.get_by_role("button", name="Cancel registration")).to_have_count(0)


@pytest.mark.parametrize("color_scheme, width", [("light", 390), ("dark", 320)])
def test_a_counselor_sees_where_they_serve_and_the_family_does_not(
	open_phone, weeks, run_on_site, color_scheme, width
):
	run_on_site("campit.tests.flow_camp.place_paul", session=weeks["Flow Camp 1"])
	page = open_phone("Camp Counselor", color_scheme, width)
	errors = watch_errors(page)
	open_tab(page, "Home")
	expect(page.get_by_text("Serves as Counselor")).to_be_visible()
	expect(page.get_by_role("button", name="Cancel registration")).to_have_count(0)
	check_screen(page)
	page.get_by_role("link", name="Show pass of Paul Flowfamily for Flow Camp 1").tap()
	expect(page.get_by_text("Position")).to_be_visible()
	check_screen(page)
	assert errors == []

	page = open_phone("Camp Family", color_scheme, width)
	open_tab(page, "Home")
	expect(page.get_by_text("Anna Flowfamily")).to_be_visible()
	expect(page.get_by_text("Paul")).to_have_count(0)
