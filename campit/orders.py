# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Registering one or more campers for one or more camp weeks at once: every line of a cart, or none.

A cart says who comes, to which camp week, with which selection, answers and extras. With the code of a group in
it, the lines for the camp week of the group belong to that group. The server decides everything else.

Each order has a key, which the browser makes once. When the connection breaks and the family sends the order
again, the key finds the first one, and nobody is registered twice.

When families pay for camp, `get_quote` first shows what a cart costs, with the functions that the order uses. The
order sends the total that the family saw, and is refused when it is another one now.
"""

import re
from collections import Counter
from html import unescape

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cstr, escape_html, now_datetime, strip_html

from campit.accounts import open_household
from campit.checkout import make_payment
from campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation import (
	NO_OPEN_GROUP,
	find_open_group,
)
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import CAMP_APP, refuse
from campit.cmp_camp.eligibility import get_camper, is_open_for_sign_up
from campit.cmp_camp.household import (
	get_account_household,
	get_family_children,
	get_person,
	speaks_for_themselves,
)
from campit.cmp_camp.pickup import get_restricted_children, report_meetings
from campit.cmp_camp.seats import (
	CANCELLED,
	CONFIRMED,
	HELD,
	PENDING,
	PLACES,
	WAITLISTED,
	get_claims,
	get_taken,
	lock_orders,
	lock_sessions,
	retry_when_busy,
)
from campit.cmp_money.account import HOUSEHOLD, ORGANIZATION, allocate, get_balance, get_due, get_share
from campit.cmp_money.amounts import (
	get_code_refusal,
	get_deposit,
	get_discount_row,
	get_earlier,
	get_total,
	is_camper_of_season,
	round_money,
	set_amounts,
	takes_code,
)
from campit.cmp_money.notices import notify_finance
from campit.payment_mode import (
	ONLINE,
	PAY_AT_CAMP,
	can_pay_online,
	get_card_problem,
	is_online,
	is_paid,
	require_paid,
)
from campit.sealed import sealed_request

MOST_LINES = 40
MOST_OF_ONE_EXTRA = 99
MOST_MONEY = 10**9
ORDER_KEY = re.compile(r"[\w-]{16,64}", re.ASCII)
SAVEPOINT = "campit_order"
# `pay` of a cart: only what the camp needs today, or everything at once.
DEPOSIT = "Deposit"


def check_key(send_key: str | None) -> None:
	"""Refuse what is no key of the web app, because it finds no first send."""
	if not ORDER_KEY.fullmatch(send_key or ""):
		frappe.throw(_("Please load the page again."))


def insert_once(doc: Document, send_key: str | None) -> bool:
	"""Insert *doc*, whose field `send_key` the browser makes once for each send. False when an earlier send with this key
	has stored it, also one of the same moment. The caller has checked the right.
	"""
	check_key(send_key)
	doc.send_key = send_key
	try:
		doc.insert(ignore_permissions=True)
	except frappe.UniqueValidationError:
		frappe.clear_last_message()
		return False
	return True


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def place_order(cart: str | dict, order_key: str) -> dict:
	"""Register the signed-in user, or children whose guardian they are, for open camp weeks.

	Returns {order_key, registrations: [{name, attendee, attendee_name, session, session_title, start_date,
	end_date, selection, status}]}. A refusal has `order_errors` in its response: see `make_order`.

	When families pay for camp, the answer has what `get_money` adds. A cart with `aid` asks for help with the cost,
	and then nobody is charged before Camp Finance has answered.
	"""
	# First of all, because a read before it could answer from before the wait.
	lock_orders()
	person, household, people = get_registrant()
	if is_paid() and not household:
		household = open_household(frappe.get_doc("Cmp Person", person)).name
	return make_order(cart, order_key, CAMP_APP, person, household, people=people)


@frappe.whitelist(methods=["POST"])
@sealed_request
def get_quote(cart: str | dict) -> dict:
	"""What *cart* costs, line by line, before the family registers. It stores nothing and holds no place.

	Returns {lines: [{attendee, session, status, price, items: [{item, price, quantity, amount}], discount,
	discount_kind, discount_until, sponsor, due, due_today, is_free}], discount_code_error, due, due_today,
	credit, currency, can_pay_deposit, mode}. The status is the one that the line gets once nothing is left to
	pay today, and `due_today` leaves out who then still waits for a place or for the office.
	"""
	require_paid()
	person, household, people = get_registrant()
	cart = read_cart(cart)
	sessions = {
		name: frappe.get_cached_doc("Cmp Session", name)
		for name in frappe.get_all(
			"Cmp Session", filters={"name": ("in", [line.session for line in cart.lines])}, pluck="name"
		)
	}
	group = find_open_group(cart.join_code) if cart.join_code else None
	if cart.join_code and not group:
		refuse(_(NO_OPEN_GROUP))

	values = {"source": CAMP_APP, "person": person, "household": household}
	taken, above, lines = get_taken(sessions.values()), [], []
	for line in cart.lines:
		check_line(line, people, sessions)
		session = sessions[line.session]
		if not is_open_for_sign_up(session):
			refuse_closed()
		registration = read_registration(line, session, values, group, cart.discount_code)
		lines.append(quote_registration(registration, session, above, taken[session.name]))
		above.append(registration)

	today = [line for line in lines if line["status"] == CONFIRMED]
	due_today = round_money(sum(line["due_today"] for line in today))
	return {
		"lines": lines,
		"discount_code_error": get_code_refusal(cart.discount_code, list(sessions.values())),
		"due": round_money(sum(line["due"] for line in lines)),
		"due_today": due_today,
		# Who does not see the account is charged less without a word.
		"credit": get_balance(HOUSEHOLD, get_account_household(person)).credit,
		"currency": frappe.db.get_default("currency"),
		"can_pay_deposit": can_pay_online() and due_today < round_money(sum(line["due"] for line in today)),
		"mode": ONLINE if can_pay_online() else PAY_AT_CAMP,
	}


def get_registrant() -> tuple[str, str | None, set[str]]:
	"""The person of the signed-in user, their household, and everyone whom they may register."""
	user = frappe.session.user
	person = get_person(user)
	if not person:
		refuse(_("The camp has not linked your account to a person yet. Please call the camp."))

	if not speaks_for_themselves(person):
		refuse(_("Please ask a parent or guardian to register you."))
	household = frappe.db.get_value("Cmp Person", person, "family")
	return person, household, {person, *get_family_children(user)}


def make_order(
	cart: str | dict,
	order_key: str,
	source: str,
	person: str,
	household: str | None,
	people: set[str] | None = None,
	**values: str | int | None,
) -> dict:
	"""Register every line of *cart* for *person*, the guardian, and return what `place_order` returns.

	The caller has checked that the user may do this. With *people*, only these can be registered. *values* are
	fields that each registration gets, such as `override_reason`.

	One refused line refuses all, and `frappe.local.response["order_errors"]` then holds {line, message,
	answers} for each such line: its number from 0, a sentence, and {question: sentence}.
	"""
	cart = read_cart(cart)
	if not ORDER_KEY.fullmatch(order_key):
		refuse_unreadable()

	sessions = lock_sessions(line.session for line in cart.lines if line.session)
	group = find_open_group(cart.join_code, for_update=True) if cart.join_code else None
	if household:
		frappe.db.get_value("Cmp Household", household, "name", for_update=True)
	if order := get_order(order_key, person):
		return order
	if cart.join_code and not group:
		refuse(_(NO_OPEN_GROUP))

	values.update(source=source, person=person, household=household, order_key=order_key)
	# Staff pay nothing.
	has_money = is_paid() and not values.get("is_staff")
	credit, code = 0, cart.discount_code if has_money else None
	if has_money:
		refuse(get_code_refusal(code, list(sessions.values())))
		if cart.aid:
			values.update(aid_requested=1, aid_reason=cart.aid.get("reason"))
		if household:
			credit = get_balance(HOUSEHOLD, household, for_update=True).credit
	registrations, errors, ordered_at = [], [], now_datetime()
	# A caller that goes on after the refusal keeps no half of the order.
	frappe.db.savepoint(SAVEPOINT)
	for number, line in enumerate(cart.lines):
		messages = list(frappe.local.message_log)
		try:
			check_line(line, people, sessions)
			registration = read_registration(line, sessions[line.session], values, group, code)
			registration.flags.update(
				set_by_code=True, is_in_order=True, is_settled=True, ordered_at=ordered_at
			)
			registrations.append(registration.insert(ignore_permissions=True))
		except frappe.ValidationError as error:
			frappe.local.message_log = messages
			answers = (frappe.local.response.pop("answer_errors", None) or {}).get("errors", {})
			errors.append({"line": number, "message": get_plain_text(error), "answers": answers})

	if errors:
		frappe.db.rollback(save_point=SAVEPOINT)
		frappe.local.response["order_errors"] = errors
		sentences = dict.fromkeys(escape_html(error["message"]) for error in errors)
		frappe.throw("<br>".join(sentences), title=_("Please check your registration"))
	if has_money:
		settle_order(registrations, cart, sessions, credit)
	for attendee in dict.fromkeys(line.attendee for line in cart.lines):
		report_meetings(attendee, [line.session for line in cart.lines if line.attendee == attendee])
	frappe.enqueue("campit.cmp_camp.sending.send_order", order_key=order_key, enqueue_after_commit=True)
	return get_order(order_key, person)


def check_line(line: frappe._dict, people: set[str] | None, sessions: dict[str, Document]) -> None:
	if people is not None and line.attendee not in people:
		refuse(_("This person is not in your family."))
	if line.session not in sessions:
		refuse_closed()


def refuse_closed() -> None:
	refuse(_("This camp week is not open for registration."))


def settle_order(
	registrations: list[Document], cart: frappe._dict, sessions: dict[str, Document], credit: float
) -> None:
	"""Share out what is paid to the *registrations* of a new order, and make the payment by card that it needs.

	*credit* is what the household had before the order. The family pays that much less now.
	"""
	first, names = registrations[0], [registration.name for registration in registrations]
	is_from_family = first.source == CAMP_APP
	if is_from_family and add_up(registrations) != round_money(cart.due_shown):
		frappe.db.rollback(save_point=SAVEPOINT)
		refuse(_("The price has changed. Please look at it again."))
	if cart.aid:
		share_request(registrations, cart.aid["amount"])
		if any(registration.waits_for_help for registration in registrations):
			notify_of_request(registrations[0])

	owed = [registration for registration in registrations if get_share(registration, HOUSEHOLD)]
	if owed and is_from_family and can_pay_online():
		is_deposit = cart.pay == DEPOSIT
		chosen = sum(get_deposit(row, sessions[row.event]) for row in owed) if is_deposit else add_up(owed)
		if (amount := round_money(chosen - credit)) > 0:
			make_payment(
				(HOUSEHOLD, first.household),
				amount,
				first.person,
				order_key=first.order_key,
				is_due_only=is_deposit,
			)
	elif owed and is_from_family and is_online():
		title = _("Families register without paying. {0}").format(get_card_problem())
		notify_finance("Cmp Settings", "Cmp Settings", title)

	if first.household:
		allocate(HOUSEHOLD, first.household, told=names)
	for organization in sorted({row.sponsor for row in registrations if row.sponsor}):
		allocate(ORGANIZATION, organization)


def add_up(registrations: list[Document]) -> float:
	return round_money(sum(registration.amount_due for registration in registrations))


def share_request(registrations: list[Document], amount: float) -> None:
	"""Spread the *amount* that a family asks the camp for, from the top, up to what is due for each registration."""
	left = round_money(amount)
	for registration in registrations:
		part = min(left, registration.amount_due)
		left = round_money(left - part)
		registration.db_set("aid_amount_requested", part, update_modified=False)


def notify_of_request(registration: Document) -> None:
	"""So that no family waits unseen for an answer about help with the cost."""
	title = _("{0} asks for help with the cost.").format(escape_html(registration.registrant_name))
	notify_finance("Cmp Registration", registration.name, title)


def quote_registration(
	registration: Document, session: Document, above: list[Document], taken: Counter
) -> dict:
	"""One line of `get_quote`. *above* are the lines before it, and *taken* what they and all others take."""
	registration.set("__islocal", True)
	registration.set_names()
	registration.check_choices(session)
	earlier = [row for row in above if is_camper_of_season(row, session)]
	earlier += get_earlier(registration, session, for_update=False)
	set_amounts(registration, session, earlier)
	status = registration.get_status(session, taken)
	if status != WAITLISTED:
		take_place(registration, session, taken)

	row, discount = get_discount_row(registration, session, earlier)
	sponsor = registration.sponsor
	return {
		"attendee": registration.attendee,
		"session": session.name,
		"status": status,
		"price": registration.price,
		"items": [
			{
				"item": row.item,
				"price": row.price,
				"quantity": row.my_quantity,
				"amount": round_money(row.price * row.my_quantity),
			}
			for row in registration.items
		],
		"discount": discount,
		"discount_kind": row and row.kind,
		"discount_until": str(row.valid_until) if row and row.valid_until else None,
		"sponsor": sponsor and frappe.db.get_value("Cmp Organization", sponsor, "organization_name"),
		"due": registration.amount_due,
		"due_today": get_deposit(registration, session) if status == CONFIRMED else 0,
		"is_free": not get_total(registration),
	}


def take_place(registration: Document, session: Document, taken: Counter) -> None:
	"""Add what *registration* takes of *session* to *taken*, for the next line of its cart."""
	claims = get_claims(session, registration.selection, get_camper(registration.attendee).gender)
	held = HELD, registration.group_reservation
	if claims[PLACES] and taken[held]:
		# One of the places that the group holds, which are in *taken* already.
		taken.subtract({PLACES: 1, held: 1})
	taken.update(claims)
	taken.update(registration.item_claims)


def read_cart(cart: str | dict) -> frappe._dict:
	"""{lines, join_code, discount_code, pay, aid, due_shown} of *cart*: what a family may choose and nothing else."""
	try:
		cart = frappe.parse_json(cart)
	except ValueError:
		refuse_unreadable()
	lines = cart.get("lines") if isinstance(cart, dict) else None
	if not isinstance(lines, list) or not 0 < len(lines) <= MOST_LINES:
		refuse_unreadable()
	texts = {name: cart.get(name) for name in ("join_code", "discount_code", "pay")}
	aid, due_shown = cart.get("aid"), cart.get("due_shown") or 0
	if (
		not all(isinstance(text, str | None) for text in texts.values())
		or not is_amount(due_shown)
		or (aid and not (isinstance(aid, dict) and is_amount(aid.get("amount"))))
		or (aid and not isinstance(aid.get("reason"), str | None))
	):
		refuse_unreadable()
	return frappe._dict(texts, lines=[read_line(line) for line in lines], aid=aid, due_shown=due_shown)


def is_amount(value: object) -> bool:
	"""True for a number that can be an amount of money. JSON has "Infinity" and "NaN" too."""
	return isinstance(value, int | float) and 0 <= value < MOST_MONEY


def read_line(line: dict) -> frappe._dict:
	if not isinstance(line, dict):
		refuse_unreadable()
	texts = {name: line.get(name) for name in ("attendee", "session", "selection", "roommate_request")}
	answers, items = line.get("answers") or {}, line.get("items") or {}
	if (
		not all(isinstance(text, str | None) for text in texts.values())
		or not isinstance(answers, dict)
		or not isinstance(items, dict)
		or not all(isinstance(count, int) and 0 <= count <= MOST_OF_ONE_EXTRA for count in items.values())
	):
		refuse_unreadable()
	return frappe._dict(texts, answers=answers, items=items)


def refuse_unreadable() -> None:
	"""The web app never sends this, so the sentence only has to tell the family what to do."""
	refuse(_("This order cannot be read. Please load the page again."))


def read_registration(
	line: frappe._dict, session: Document, values: dict, group: frappe._dict | None, code: str | None
) -> Document:
	"""The registration that *line* asks for, not stored. It gets *group* and *code* only when *session* takes them."""
	registration = {
		"doctype": "Cmp Registration",
		"event": line.session,
		"attendee": line.attendee,
		"selection": line.selection,
		"roommate_request": line.roommate_request,
		"answers": [{"question": question, "answer": answer} for question, answer in line.answers.items()],
		"items": [{"item": item, "my_quantity": count} for item, count in line["items"].items() if count],
		**values,
	}
	if group and group.event == session.name:
		registration["group_reservation"] = group.name
	if code and takes_code(session, code):
		registration["discount_code"] = code.strip()
	return frappe.get_doc(registration)


def get_plain_text(error: Exception) -> str:
	"""The sentence of *error* without the HTML that `frappe.throw` shows."""
	return unescape(strip_html(cstr(error).replace("<br>", " ")))


def get_order(order_key: str, person: str) -> dict | None:
	"""What the order *order_key* of *person* gave, as it is now; None when there is none.

	A locking read, because the first try can have ended while this one waited. A child from whom a pickup
	restriction has kept the person since then is left out.
	"""
	fields = ["name", "attendee", "attendee_name", "event", "selection", "status", "person"]
	money_fields = ["household", "amount_due", "hold_expires_on"] if is_paid() else []
	rows = frappe.db.get_values(
		"Cmp Registration",
		{"order_key": order_key},
		[*fields, *money_fields],
		order_by="name asc",
		for_update=True,
		as_dict=True,
	)
	if not rows:
		return None
	if any(row.person != person for row in rows):
		refuse_unreadable()

	kept = get_restricted_children(person)
	is_whole = all(row.attendee not in kept for row in rows)
	rows = [row for row in rows if row.attendee not in kept]
	filters = {"name": ("in", [row.event for row in rows])}
	fields = ["name", "title", "start_date", "end_date"]
	sessions = {row.name: row for row in frappe.get_all("Cmp Session", filters=filters, fields=fields)}
	order = {
		"order_key": order_key,
		"registrations": [
			{
				"name": row.name,
				"attendee": row.attendee,
				"attendee_name": row.attendee_name,
				"session": row.event,
				"session_title": sessions[row.event].title,
				"start_date": str(sessions[row.event].start_date),
				"end_date": str(sessions[row.event].end_date),
				"selection": row.selection,
				"status": row.status,
			}
			for row in rows
		],
	}
	return {**order, **get_money(order, rows, is_whole)} if is_paid() else order


def get_money(order: dict, rows: list[frappe._dict], is_whole: bool) -> dict:
	"""What `place_order` adds when families pay: {payment, due, due_today, due_on}, and {amount_due,
	hold_expires_on} to each registration.

	`payment` waits for `checkout.start_checkout`; None when there is nothing to pay by card. `due` is the total of
	the order, and `due_today` its deposits without who waits for a place or for the office. `due_on` is when the
	next payment of the household is due. When *rows* are not the whole order, both are None: they count who is left
	out too.
	"""
	for registration, row in zip(order["registrations"], rows, strict=True):
		registration["amount_due"] = row.amount_due
		registration["hold_expires_on"] = str(row.hold_expires_on) if row.hold_expires_on else None

	waiting = {"order_key": order["order_key"], "status": PENDING}
	owed = [row for row in rows if get_share(row, HOUSEHOLD)]
	deposits = [get_deposit(row, frappe.get_cached_doc("Cmp Session", row.event)) for row in owed]
	household = is_whole and rows[0].household
	due_on = get_due(HOUSEHOLD, household, for_update=True).due_on if household else None
	return {
		"payment": frappe.db.get_value("Cmp Payment", waiting, "name", for_update=True) if is_whole else None,
		"due": add_up([row for row in rows if row.status != CANCELLED]),
		"due_today": round_money(sum(deposits)),
		"due_on": str(due_on) if due_on else None,
	}
