# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What a family pays for camp, on its phone: a deposit by card, camp paid on the first day, a code, help with
the cost, the account, and a church that pays for its campers. A free camp shows nothing of it.

No test pays. Each page of the gateway is a made-up one, and `charge` in campit/tests/flow_money.py keeps what a
gateway keeps after a card was charged.
"""

import re

import pytest
from playwright.sync_api import Page, expect
from test_camp_app import check_screen, watch_errors
from test_register import DONE, REVIEW, WEEKS, WHO, Family

CARD_PAGE, FLOW_MONEY = "The page of the gateway", "campit.tests.flow_money"
HELP = "Have a code or need help with the cost?"
NOT_PAID = "Your places are not paid yet"


@pytest.fixture
def may_show_money(request) -> bool:
	return "camp" in request.fixturenames


@pytest.fixture
def camp(password, run_on_site):
	"""Make the paid camp of campit/tests/flow_money.py with a payment mode. Gives its camp weeks and its group."""
	yield lambda mode: run_on_site(f"{FLOW_MONEY}.make", mode=mode)
	run_on_site(f"{FLOW_MONEY}.remove")


@pytest.fixture
def open_family(open_phone):
	"""A phone of a flow user, on which the page of the gateway is a made-up one."""

	def open_family(name: str = "Camp Family", color_scheme: str = "light", width: int = 390) -> Family:
		page = open_phone(name, color_scheme, width)
		page.route(
			"**/stripe_checkout**",
			lambda route: route.fulfill(content_type="text/html", body=f"<h1>{CARD_PAGE}</h1>"),
		)
		return Family(page)

	return open_family


def get_amount(page: Page, label: str, place: str | None = None) -> str:
	"""The amount beside *label*, in the region *place* or on the whole page."""
	area = page.get_by_role("region", name=place, exact=True) if place else page.locator("main")
	return area.locator("dl > div", has=page.get_by_text(label, exact=True)).locator("dd").first.inner_text()


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_a_family_pays_the_deposit_by_card(open_family, camp, run_on_site, color_scheme):
	weeks = camp("Online")
	family = open_family(color_scheme=color_scheme)
	page, errors = family.page, watch_errors(family.page)
	page.goto(f"/camp/register?session={weeks['Flow Camp 1']}")
	family.see(WHO)
	for child in ("Anna", "Ethan"):
		family.pick(child)
	family.tap("Continue")
	family.see(WEEKS)
	family.pick("Flow Camp 2", "Anna")
	anna = page.get_by_role("group", name="Anna")
	expect(anna.get_by_role("checkbox", name="Flow Camp 1")).to_have_accessible_name(re.compile(r"\$300\.00"))
	check_screen(page)
	family.tap("Continue")
	for child in ("Anna", "Ethan"):
		family.answer(child)
		check_screen(page)
		family.tap("Continue")

	family.see(REVIEW)
	assert get_amount(page, "Total") == "$590.00"
	assert get_amount(page, "Pay today") == "$200.00"
	assert get_amount(page, "More than one camper in the family") == "-$50.00"
	check_screen(page)
	page.get_by_role("radio", name="Pay in full").check()
	expect(page.get_by_role("button", name="Pay $590.00")).to_be_visible()
	page.get_by_role("radio", name="Pay the deposit").check()
	family.tap("Pay $200.00")
	expect(page.get_by_role("heading", name=CARD_PAGE)).to_be_visible()

	# The browser's Back, a refused card and a closed page all end here.
	page.go_back()
	family.see(NOT_PAID)
	expect(page.get_by_text("Not paid yet", exact=True)).to_have_count(2)
	expect(page.get_by_text("We keep them until")).to_be_visible()
	check_screen(page)
	family.tap("Pay $200.00")
	expect(page.get_by_role("heading", name=CARD_PAGE)).to_be_visible()

	run_on_site(f"{FLOW_MONEY}.charge")
	page.go_back()
	family.see("We are waiting for your bank")
	expect(page.get_by_role("button", name="Pay")).to_have_count(0)
	check_screen(page)
	run_on_site(f"{FLOW_MONEY}.confirm")
	# It looks again by itself.
	family.see(DONE)
	expect(page.get_by_text("Confirmed", exact=True)).to_have_count(3)
	assert get_amount(page, "Paid") == "$200.00"
	assert get_amount(page, "Still to pay") == "$390.00"
	check_screen(page)
	assert errors == []


def test_a_family_gives_up_and_the_places_are_free(open_family, camp):
	weeks = camp("Online")
	family = open_family(width=320)
	page = family.page
	page.goto(f"/camp/register?session={weeks['Flow Camp 1']}")
	family.get_to_review("Anna")
	check_screen(page)
	family.tap("Pay $100.00")
	expect(page.get_by_role("heading", name=CARD_PAGE)).to_be_visible()

	page.goto("/camp")
	card = page.get_by_role("article").filter(has_text="Flow Camp 1")
	expect(card.get_by_text("The camp keeps this place until")).to_be_visible()
	expect(page.get_by_role("region", name="Your account").get_by_role("link")).to_have_text("Pay")
	check_screen(page)
	page.go_back()
	page.go_back()
	family.see(NOT_PAID)
	family.tap("Give up these places")
	family.see("These places are free again")
	expect(page.get_by_text("You owe nothing for them.")).to_be_visible()
	check_screen(page)
	page.goto("/camp")
	expect(page.get_by_role("region", name="Your account")).to_have_count(0)


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_a_family_pays_at_camp_with_a_code(open_family, camp, color_scheme):
	weeks = camp("Pay at Camp")
	family = open_family(color_scheme=color_scheme)
	page, errors = family.page, watch_errors(family.page)
	page.goto(f"/camp/register?session={weeks['Flow Camp 1']}")
	family.get_to_review("Anna")
	assert get_amount(page, "Total") == "$320.00"
	family.tap(HELP)
	page.get_by_role("textbox", name="Code").fill("rain")
	family.tap("Use this code")
	expect(page.get_by_role("alert")).to_contain_text("does not know the code rain")
	check_screen(page)
	page.get_by_role("textbox", name="Code").fill("sunshine")
	family.tap("Use this code")
	expect(page.get_by_role("status").get_by_text("The code takes off a part")).to_be_visible()
	assert get_amount(page, "Total") == "$160.00"
	check_screen(page)

	family.tap("Register, pay at camp")
	family.see(DONE)
	expect(page.get_by_text("You pay at camp, or the way that the camp told you.")).to_be_visible()
	assert get_amount(page, "Still to pay") == "$160.00"
	check_screen(page)
	assert errors == []


def test_the_office_takes_a_check_and_the_balance_falls(open_family, open_phone, camp):
	weeks = camp("Pay at Camp")
	family = open_family()
	page = family.page
	page.goto(f"/camp/register?session={weeks['Flow Camp 1']}")
	family.get_to_review("Anna")
	family.tap("Register, pay at camp")
	family.see(DONE)
	expect(page.get_by_text("Confirmed", exact=True)).to_have_count(1)
	# Today is no day "by" which to pay.
	expect(page.locator("main")).to_contain_text("The deposit of $100.00 is due now.")
	expect(page.locator("main")).not_to_contain_text("due by")
	page.goto("/camp")
	account = page.get_by_role("region", name="Your account")
	expect(account).to_contain_text("Still to pay: $320.00")
	expect(account).to_contain_text("The deposit of $100.00 is due now.")
	check_screen(page)

	office = open_phone("Camp Office", width=1300)
	office.goto(f"/desk/cmp-registration?event={weeks['Flow Camp 1']}")
	office.get_by_role("link", name="Anna Flowfamily").first.click()
	expect(office.get_by_text("Still to pay: $ 320.00")).to_be_visible()
	office.get_by_role("button", name="Money", exact=True).click()
	office.get_by_role("menuitem", name="Record Payment").click()
	office.wait_for_function("cur_frm?.doctype === 'Cmp Payment' && cur_frm.doc.amount === 320")
	for fieldname, value in (("amount", "100"), ("transaction_reference", "1042")):
		office.locator(f"[data-fieldname={fieldname}] input:visible").fill(value)
	office.locator("[data-fieldname=payment_method] select:visible").select_option("Check")
	# Frappe draws the button anew when it hears of the last field, and a click at that moment is lost.
	office.keyboard.press("Tab")
	office.get_by_role("button", name="Save", exact=True).click()
	expect(office.locator(".page-indicator-pill:visible")).to_have_text("Paid")

	page.reload()
	expect(account).to_contain_text("Still to pay: $220.00")
	expect(account).to_contain_text("Please pay by")
	account.get_by_role("link", name="Your account").tap()
	family.see("Your account")
	payments = page.get_by_role("region", name="Payments")
	expect(payments).to_contain_text("Check 1042")
	expect(payments).to_contain_text("$100.00")


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_the_payment_and_the_forms_have_one_way_each(open_family, camp, run_on_site, color_scheme):
	camp("Online")
	registration = run_on_site(f"{FLOW_MONEY}.register_in_the_office")["registration"]
	family = open_family(color_scheme=color_scheme)
	page, errors = family.page, watch_errors(family.page)
	page.goto("/camp")
	ethan = page.get_by_role("article").filter(has_text="Ethan")
	# The health form.
	expect(ethan.get_by_role("link", name="Forms to do: 1")).to_be_visible()
	pay = page.get_by_role("main").get_by_role("link", name=re.compile("^Pay"))
	expect(pay).to_have_text("Pay")
	# Only one button is strong.
	expect(page.locator("main .main-action")).to_have_count(1)
	check_screen(page)

	page.goto(f"/camp/pass/{registration}")
	expect(page.get_by_role("link", name=re.compile("Forms to do: 1"))).to_be_visible()
	expect(pay).to_have_text("Pay the deposit")
	check_screen(page)
	page.goto("/camp/forms")
	deposit = page.get_by_role("link", name=re.compile("^Deposit"))
	expect(deposit).to_contain_text("Not paid yet")
	expect(deposit).to_contain_text("Due now")
	check_screen(page)
	deposit.tap()
	family.see("Your account")
	family.tap("Pay $100.00")
	expect(page.get_by_role("heading", name=CARD_PAGE)).to_be_visible()
	run_on_site(f"{FLOW_MONEY}.charge")
	run_on_site(f"{FLOW_MONEY}.confirm")

	page.goto("/camp/forms")
	expect(deposit).to_contain_text("Paid")
	page.goto(f"/camp/pass/{registration}")
	expect(page.get_by_role("link", name=re.compile("Forms to do: 1"))).to_be_visible()
	expect(pay).to_have_count(0)
	assert errors == []


def test_a_family_asks_for_help_and_pays_after_the_answer(open_family, camp, run_on_site):
	weeks = camp("Online")
	family = open_family()
	page = family.page
	page.goto(f"/camp/register?session={weeks['Flow Camp 1']}")
	family.get_to_review("Anna")
	family.tap(HELP)
	page.get_by_role("checkbox", name="Ask for help with the cost").check()
	expect(page.get_by_text("You pay nothing today.")).to_be_visible()
	expect(page.get_by_role("button", name="Pay")).to_have_count(0)
	family.tap("Ask the camp")
	amount = page.get_by_label("How much help do you need?")
	expect(amount).to_be_focused()
	expect(page.get_by_text("Enter an amount above 0.")).to_be_visible()
	check_screen(page)

	amount.fill("150")
	page.get_by_label("Is there something that the camp should know?").fill("Dad lost his job.")
	family.tap("Ask the camp")
	family.see("The camp has your registration")
	expect(page.get_by_text("Nothing to pay until the camp has said yes.")).to_be_visible()
	check_screen(page)

	# No payment waits for a card yet. The button makes it.
	run_on_site(f"{FLOW_MONEY}.help_with", amount=150)
	page.reload()
	family.see(NOT_PAID)
	check_screen(page)
	family.tap("Pay $100.00")
	expect(page.get_by_role("heading", name=CARD_PAGE)).to_be_visible()
	page.go_back()
	family.see(NOT_PAID)
	expect(page.get_by_role("button", name="Pay $100.00")).to_be_visible()
	# There are days to pay for this place, so it stays.
	expect(page.get_by_role("button", name="Give up these places")).to_have_count(0)


def test_the_account_begins_with_the_newest_camp_week(open_family, camp, run_on_site):
	camp("Pay at Camp")
	run_on_site(f"{FLOW_MONEY}.register_in_two_years")
	page = open_family().page
	page.goto("/camp/account")
	charges = page.get_by_role("region", name="What it is for").get_by_role("heading", level=3)
	expect(charges).to_have_text([re.compile("Flow Camp 2$"), re.compile("Flow Camp 1$")])


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_the_account_shows_what_is_paid_and_what_is_open(open_family, camp, run_on_site, color_scheme):
	weeks = camp("Online")
	family = open_family(color_scheme=color_scheme)
	page, errors = family.page, watch_errors(family.page)
	page.goto(f"/camp/register?session={weeks['Flow Camp 1']}")
	family.get_to_review("Anna")
	family.tap("Pay $100.00")
	expect(page.get_by_role("heading", name=CARD_PAGE)).to_be_visible()
	run_on_site(f"{FLOW_MONEY}.charge")
	run_on_site(f"{FLOW_MONEY}.confirm")

	page.goto("/camp")
	page.get_by_role("button", name="Your menu").tap()
	family.tap("Your account", "menuitem")
	family.see("Your account")
	expect(page.get_by_role("region", name="Still to pay")).to_contain_text("$220.00")
	assert get_amount(page, "Before Care", "What it is for") == "$20.00"
	payments = page.get_by_role("region", name="Payments")
	expect(payments.get_by_role("listitem")).to_have_count(1)
	expect(payments).to_contain_text("$100.00")
	expect(payments).to_contain_text("Your receipts go to flow-camp-family@example.com.")
	check_screen(page)
	statement = payments.get_by_role("link", name="Statement (PDF)")
	expect(statement).to_have_attribute("href", "/api/method/campit.account_page.get_statement")

	page.get_by_role("radio", name="Monthly").check()
	expect(page.get_by_text("Saved", exact=True)).to_be_visible()
	page.reload()
	expect(page.get_by_role("radio", name="Monthly")).to_be_checked()
	family.tap("Pay $220.00")
	expect(page.get_by_role("heading", name=CARD_PAGE)).to_be_visible()
	run_on_site(f"{FLOW_MONEY}.charge")
	page.go_back()
	expect(page.get_by_text("please do not pay again")).to_be_visible()
	expect(page.get_by_role("button", name="Pay")).to_have_count(0)
	check_screen(page)
	run_on_site(f"{FLOW_MONEY}.confirm")
	expect(page.get_by_text("There is nothing to pay. Thank you.")).to_be_visible()

	page.goto("/camp")
	page.get_by_role("button", name="Cancel registration of Anna Flowfamily for Flow Camp 1").tap()
	expect(page.get_by_role("dialog")).to_contain_text("The camp keeps $40.00 of what you paid.")
	expect(page.get_by_role("dialog")).to_contain_text("$280.00 goes back to your account.")
	check_screen(page)
	assert errors == []


def test_a_church_pays_for_its_campers(open_family, camp, run_on_site):
	group = camp("Online")
	family = open_family()
	page = family.page
	page.goto(f"/camp/register?join={group['code']}")
	family.see(WHO)
	family.pick("Anna")
	family.tap("Continue")
	family.see(WEEKS)
	expect(page.get_by_text("Flow Chapel pays for this.")).to_be_visible()
	family.tap("Continue")
	family.see("Questions for Anna")
	family.tap("Continue")
	family.see(REVIEW)
	expect(page.get_by_text("Flow Chapel pays for this.")).to_be_visible()
	expect(page.locator("main")).not_to_contain_text("$")
	check_screen(page)
	family.tap("Register now")
	family.see(DONE)
	expect(page.locator("main")).not_to_contain_text("$")

	leader = open_family("Camp User")
	page = leader.page
	page.goto("/camp/group")
	leader.see("Flow Chapel")
	assert get_amount(page, "Still to pay", "What your group pays") == "$200.00"
	check_screen(page)
	leader.tap("Pay $200.00")
	expect(page.get_by_role("heading", name=CARD_PAGE)).to_be_visible()
	run_on_site(f"{FLOW_MONEY}.charge")
	page.go_back()
	expect(page.get_by_text("please do not pay again")).to_be_visible()
	run_on_site(f"{FLOW_MONEY}.confirm")
	expect(page.get_by_text("please do not pay again")).to_have_count(0)
	assert get_amount(page, "Still to pay", "What your group pays") == "$0.00"


def test_a_free_camp_has_no_account_and_no_word_about_money(open_phone, weeks):
	page = open_phone("Camp Family")
	family = Family(page)
	page.goto("/camp")
	page.get_by_role("button", name="Your menu").tap()
	expect(page.get_by_role("menuitem", name="Sign out")).to_be_visible()
	expect(page.get_by_role("menuitem", name="Your account")).to_have_count(0)
	page.goto("/camp/account")
	expect(page.get_by_role("heading", name="Your account")).to_have_count(0)

	page.goto(f"/camp/register?session={weeks['Flow Camp 1']}")
	family.get_to_review("Anna")
	expect(page.get_by_text(HELP)).to_have_count(0)
	expect(page.locator("main")).not_to_contain_text("Total")
	family.tap("Register now")
	family.see(DONE)
	expect(page).to_have_url(re.compile("/camp/register/done$"))
	expect(page.get_by_role("link", name="Your account")).to_have_count(0)
