# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Home of the web app: who of a family goes to camp and when, the pass of each one, and cancelling.

A user sees their own registrations, and those of the children whose guardian they are and about which the camp
writes to them (`recipients.get_readers`), also after a birthday that makes one of these an adult. A child of two
households has a card in the one that registered them.

Staff have a card and a pass for each camp week too. Only the office cancels those.
"""

import frappe
from frappe import N_, _
from frappe.utils import now_datetime, nowdate
from frappe.utils.print_format_generator import get_qr_code

from campit.cmp_camp.day_codes import get_codes_to_read
from campit.cmp_camp.doctype.cmp_group_reservation.cmp_group_reservation import get_groups_that_travel
from campit.cmp_camp.doctype.cmp_registration.cmp_registration import DECLINED
from campit.cmp_camp.eligibility import get_times
from campit.cmp_camp.household import get_family_children, get_person
from campit.cmp_camp.pickup import get_active_restrictions
from campit.cmp_camp.readiness import get_family_items
from campit.cmp_camp.recipients import get_readers, get_subject
from campit.cmp_camp.required_forms import DONE
from campit.cmp_camp.seats import CANCELLED, CONFIRMED, lock_orders
from campit.orders import retry_when_busy
from campit.photos import get_photo_address
from campit.register import get_open_sessions
from campit.sealed import sealed_request

CANCEL_REASONS = (
	N_("Our plans changed"),
	N_("Sick or hurt"),
	N_("Another camp week fits better"),
	N_("We cannot get there"),
	N_("Another reason"),
)


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_home() -> dict:
	"""The cards of the camp weeks that are not over, the next one first and the cancelled ones last."""
	rows = get_own_registrations({"event.end_date": (">=", nowdate())})
	items, ways = get_family_items(rows), get_ways_home(rows)
	cards = {}
	for row in sorted(rows, key=lambda row: row.status == CANCELLED):
		place = (row.attendee, row.session)
		# A cancelled one matters until its camp week starts, and only if nobody registered again.
		if row.status != CANCELLED or not (place in cards or has_started(row)):
			cards[place] = get_card(row, items[row.name], ways[row.name])
	return {
		"cards": list(cards.values()),
		"can_register": bool(get_open_sessions()),
		"cancel_reasons": get_cancel_reasons(),
	}


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_pass(registration: str) -> dict:
	"""One card with all that a family needs on the first day. The code on the pass names nobody."""
	row = get_own_registration(registration)
	items = frappe.get_all(
		"Cmp Session Item",
		filters={"parenttype": "Cmp Registration", "parent": row.name},
		pluck="item",
		order_by="idx",
	)
	return {
		**get_card(row, get_family_items([row])[row.name], get_ways_home([row])[row.name]),
		# The times are those of the campers. The camp tells its staff when to come.
		"start_time": str(row.start_time) if row.start_time and not row.is_staff else None,
		"end_time": str(row.end_time) if row.end_time and not row.is_staff else None,
		"selection": row.selection,
		"items": items,
		"qr_code": get_qr_code(row.pass_key) if row.status == CONFIRMED else None,
		"cancel_reasons": get_cancel_reasons(),
	}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def cancel_registration(registration: str, reason: str) -> None:
	"""Cancel for the family until the camp week starts. The place goes to the waitlist."""
	if reason not in CANCEL_REASONS:
		frappe.throw(_("Choose a reason."))
	# Before the reads, which could otherwise answer from before the wait.
	lock_orders()
	row = get_own_registration(registration)
	if row.status == CANCELLED:
		# A second tap.
		return
	if row.is_staff:
		frappe.throw(_("Please call the camp."))
	if has_started(row):
		frappe.throw(_("This camp week has started. Please call the camp."))

	doc = frappe.get_doc("Cmp Registration", registration)
	doc.flags.ignore_permissions = True
	doc.cancel(reason)


def get_own_registration(name: str) -> frappe._dict:
	"""The registration *name*, or a refusal in the same words when it is another family's or does not exist."""
	rows = get_own_registrations({"name": name})
	if not rows:
		frappe.throw(_("This registration is not in your family."), frappe.PermissionError)
	return rows[0]


def get_own_registrations(filters: dict) -> list[frappe._dict]:
	"""The registrations that *filters* find and that the signed-in user may see, the next camp week first."""
	own = get_person(frappe.session.user)
	if not own:
		return []
	people = [own, *get_family_children(frappe.session.user)]
	rows = frappe.get_all(
		"Cmp Registration",
		filters={"attendee": ("in", people), **filters},
		fields=[
			"name",
			"attendee",
			"attendee_name",
			"household",
			"attendee.photo as photo",
			"event as session",
			"event.title as session_title",
			"event.start_date as start_date",
			"event.end_date as end_date",
			"event.start_time as start_time",
			"event.end_time as end_time",
			"selection",
			"group_reservation",
			"is_staff",
			"status",
			"cancel_reason",
			"pass_key",
		],
		order_by="event.start_date, attendee_name, creation desc",
	)
	readers = get_readers(get_subject(row) for row in rows)
	for row in rows:
		row.is_reader = own in readers[get_subject(row)]
	return [row for row in rows if row.is_reader or row.attendee == own]


def get_ways_home(rows: list[frappe._dict]) -> dict[str, dict]:
	"""{registration: {travels_with, pickup_code}}: the group that takes the camper home, and the day code.

	A child with a pickup restriction never leaves with the group (campit/depart.py), so it doesn't say so. The code
	is for those who may read about the child, and not for the child.
	"""
	groups = get_groups_that_travel({row.group_reservation for row in rows if row.group_reservation})
	restricted = {restriction.child for restriction in get_active_restrictions()} if groups else set()
	codes = get_codes_to_read(get_person(frappe.session.user), [row for row in rows if row.is_reader])
	return {
		row.name: {
			"travels_with": None
			if row.status == CANCELLED or row.attendee in restricted
			else groups.get(row.group_reservation),
			"pickup_code": codes.get(row.name),
		}
		for row in rows
	}


def get_card(row: frappe._dict, items: list[dict], way_home: dict) -> dict:
	"""What Home shows of *row*, with its *way_home* of `get_ways_home`. Of *items*, which the camp needs for it, only
	those count that the user can do.
	"""
	open_count = sum(item["state"] != DONE and bool(item["opens"]) for item in items)
	fields = ("attendee", "attendee_name", "session", "session_title", "start_date", "end_date", "status")
	note = _("The camp cannot take this registration. If you have a question, please call the camp.")
	return {
		"registration": row.name,
		**{field: row[field] for field in fields},
		"photo": get_photo_address(row.attendee, row.photo),
		"note": note if row.status == CANCELLED and row.cancel_reason == DECLINED else None,
		"to_do": [{"label": _("{0} to do").format(open_count), "route": "/forms"}] if open_count else [],
		"position": row.selection if row.is_staff else None,
		"can_cancel": not (row.is_staff or row.status == CANCELLED or has_started(row)),
		**way_home,
	}


def has_started(row: frappe._dict) -> bool:
	return get_times(row)[0] <= now_datetime()


def get_cancel_reasons() -> list[dict]:
	return [{"value": reason, "label": _(reason)} for reason in CANCEL_REASONS]
