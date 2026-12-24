# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Where each Camp role and role profile lands after sign-in, and who gets the office pages."""

import re

import pytest
from playwright.sync_api import expect

OFFICE = [
	"Camp Manager",
	"Camp Finance",
	"Camp Health",
	"Camp Safeguarding",
	"Camp Director",
	"Camp Office",
	"Camp Treasurer",
	"Camp Nurse",
]
WEB_APP_ONLY = [
	"Camp Gate",
	"Camp Staff",
	"Camp User",
	"Camp Counselor",
	"Camp Gate Volunteer",
	"Camp Family",
]


@pytest.mark.parametrize("name", OFFICE)
def test_an_office_user_lands_in_the_office_pages(sign_in, open_phone, name):
	home_page = sign_in(name)[1]
	assert home_page.strip("/").startswith("desk")

	page = open_phone(name)
	response = page.goto("/" + home_page.strip("/"))

	assert response.ok
	expect(page.locator("body[data-route]")).to_be_attached()
	assert "/desk" in page.url


@pytest.mark.parametrize("name", WEB_APP_ONLY)
def test_a_user_of_the_web_app_lands_there_and_gets_no_office_pages(sign_in, open_phone, name):
	assert sign_in(name)[1].strip("/") == "camp"

	page = open_phone(name)
	page.goto("/camp")
	expect(page.locator("main h1")).to_have_text(re.compile("^Welcome"))

	response = page.goto("/desk")
	assert response.status == 403 or "/desk" not in page.url
