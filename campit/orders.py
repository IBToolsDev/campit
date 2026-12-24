# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Registering one or more campers for one or more camp weeks at once: every line of a cart, or none.

A cart says who comes, to which camp week, with which selection, answers and extras. With the code of a group in
it, the lines for the camp week of the group belong to that group. The server decides everything else.

Each order has a key, which the browser makes once. When the connection breaks and the family sends the order
again, the key finds the first one, and nobody is registered twice.
"""

import random
import re
import time
from collections.abc import Callable
from functools import wraps
from html import unescape

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cstr, escape_html, strip_html

from campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation import (
	NO_OPEN_GROUP,
	find_open_group,
)
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import CAMP_APP, refuse
from campit.cmp_camp.household import get_family_children, get_person, speaks_for_themselves
from campit.cmp_camp.pickup import get_restricted_children, report_meetings
from campit.cmp_camp.seats import lock_orders, lock_sessions

MOST_LINES = 40
MOST_OF_ONE_EXTRA = 99
# How often a request runs before the family is asked to try again.
ATTEMPTS = 4
ORDER_KEY = re.compile(r"[\w-]{16,64}", re.ASCII)
SAVEPOINT = "campit_order"


def retry_when_busy(function: Callable) -> Callable:
	"""Run *function* again when the database stopped it to let another request finish.

	Each run starts from nothing, so *function* must be all that its request does.
	"""

	@wraps(function)
	def run(*args, **kwargs):
		for attempt in range(1, ATTEMPTS + 1):
			try:
				return function(*args, **kwargs)
			except (frappe.QueryDeadlockError, frappe.QueryTimeoutError) as error:
				frappe.db.rollback()
				frappe.clear_messages()
				# After a timeout the user has waited long enough.
				if attempt == ATTEMPTS or isinstance(error, frappe.QueryTimeoutError):
					frappe.throw(_("Campit is very busy right now. Please try again in a minute."))
				# Not all at the same moment again.
				time.sleep(random.uniform(0, 0.1 * attempt))

	return run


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
def place_order(cart: str | dict, order_key: str) -> dict:
	"""Register the signed-in user, or children whose guardian they are, for open camp weeks.

	Returns {order_key, registrations: [{name, attendee, attendee_name, session, session_title, start_date,
	end_date, selection, status}]}. A refusal has `order_errors` in its response: see `make_order`.
	"""
	# First of all, because a read before it could answer from before the wait.
	lock_orders()
	user = frappe.session.user
	person = get_person(user)
	if not person:
		refuse(_("The camp has not linked your account to a person yet. Please call the camp."))

	if not speaks_for_themselves(person):
		refuse(_("Please ask a parent or guardian to register you."))
	household = frappe.db.get_value("Cmp Person", person, "family")
	return make_order(
		cart, order_key, CAMP_APP, person, household, people={person, *get_family_children(user)}
	)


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
	lines, join_code = read_cart(cart)
	if not ORDER_KEY.fullmatch(order_key):
		refuse_unreadable()

	sessions = lock_sessions(line.session for line in lines if line.session)
	group = find_open_group(join_code, for_update=True) if join_code else None
	if household:
		frappe.db.get_value("Cmp Household", household, "name", for_update=True)
	if order := get_order(order_key, person):
		return order
	if join_code and not group:
		refuse(_(NO_OPEN_GROUP))

	values.update(source=source, person=person, household=household, order_key=order_key)
	errors = []
	# A caller that goes on after the refusal keeps no half of the order.
	frappe.db.savepoint(SAVEPOINT)
	for number, line in enumerate(lines):
		messages = list(frappe.local.message_log)
		try:
			if people is not None and line.attendee not in people:
				refuse(_("This person is not in your family."))
			if line.session not in sessions:
				refuse(_("This camp week is not open for registration."))
			is_in_group = group and line.session == group.event
			insert_registration(line, {**values, "group_reservation": group.name} if is_in_group else values)
		except frappe.ValidationError as error:
			frappe.local.message_log = messages
			answers = (frappe.local.response.pop("answer_errors", None) or {}).get("errors", {})
			errors.append({"line": number, "message": get_plain_text(error), "answers": answers})

	if errors:
		frappe.db.rollback(save_point=SAVEPOINT)
		frappe.local.response["order_errors"] = errors
		sentences = dict.fromkeys(escape_html(error["message"]) for error in errors)
		frappe.throw("<br>".join(sentences), title=_("Please check your registration"))
	for attendee in dict.fromkeys(line.attendee for line in lines):
		report_meetings(attendee, [line.session for line in lines if line.attendee == attendee])
	frappe.enqueue("campit.cmp_camp.sending.send_order", order_key=order_key, enqueue_after_commit=True)
	return get_order(order_key, person)


def read_cart(cart: str | dict) -> tuple[list[frappe._dict], str | None]:
	"""The lines of *cart*, each with what a family may choose and nothing else, and the code of a group."""
	try:
		cart = frappe.parse_json(cart)
	except ValueError:
		refuse_unreadable()
	lines = cart.get("lines") if isinstance(cart, dict) else None
	if not isinstance(lines, list) or not 0 < len(lines) <= MOST_LINES:
		refuse_unreadable()
	join_code = cart.get("join_code")
	if not isinstance(join_code, str | None):
		refuse_unreadable()
	return [read_line(line) for line in lines], join_code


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


def insert_registration(line: frappe._dict, values: dict) -> None:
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
	registration = frappe.get_doc(registration)
	registration.flags.set_by_code = True
	registration.flags.is_in_order = True
	registration.insert(ignore_permissions=True)


def get_plain_text(error: Exception) -> str:
	"""The sentence of *error* without the HTML that `frappe.throw` shows."""
	return unescape(strip_html(cstr(error).replace("<br>", " ")))


def get_order(order_key: str, person: str) -> dict | None:
	"""What the order *order_key* of *person* gave, as it is now; None when there is none.

	A locking read, because the first try can have ended while this one waited. A child from whom a pickup
	restriction has kept the person since then is left out.
	"""
	fields = ["name", "attendee", "attendee_name", "event", "selection", "status", "person"]
	rows = frappe.db.get_values(
		"Cmp Registration",
		{"order_key": order_key},
		fields,
		order_by="name asc",
		for_update=True,
		as_dict=True,
	)
	if not rows:
		return None
	if any(row.person != person for row in rows):
		refuse_unreadable()

	kept = get_restricted_children(person)
	rows = [row for row in rows if row.attendee not in kept]
	filters = {"name": ("in", [row.event for row in rows])}
	fields = ["name", "title", "start_date", "end_date"]
	sessions = {row.name: row for row in frappe.get_all("Cmp Session", filters=filters, fields=fields)}
	return {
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
