# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the office does with registrations: register a camper, and approve several at once. It adds the staff through
campit/cmp_camp/staff.py.

Buttons on a registration call the methods of the document. A camper is registered through
`orders.make_order`, as a family does it, and a reason passes what a family cannot.
"""

import frappe
from frappe import _
from frappe.utils import cstr

from campit.cmp_camp.doctype.cmp_registration.cmp_registration import DESK
from campit.cmp_camp.eligibility import (
	get_camper,
	get_double_booking,
	get_misfit,
	get_offered,
	get_staff_refusal,
	is_open_for_sign_up,
)
from campit.cmp_camp.household import get_guardians, members
from campit.cmp_camp.recipients import replace_restricted
from campit.cmp_camp.seats import get_claims, get_taken, is_full, lock_orders, lock_sessions
from campit.orders import get_plain_text, make_order, retry_when_busy
from campit.sealed import sealed_request

SAVEPOINT = "campit_approval"


@frappe.whitelist(methods=["GET"])
def get_exceptions(
	session: str, attendee: str, selection: str | None = None, registration: str | None = None
) -> dict:
	"""What the office passes when it puts *attendee* into *session*, each as a sentence.

	Returns {refusal, passes, is_reason_required}. No reason passes a refusal. Without a reason, a full camp
	week puts a new camper on the waitlist and refuses a move, which is when *registration* is given. For a
	registration of the staff there is nothing to pass.
	"""
	frappe.has_permission("Cmp Registration", "write", throw=True)
	camp_week = frappe.get_doc("Cmp Session", session, check_permission=True)
	frappe.has_permission("Cmp Person", "read", doc=attendee, throw=True)
	taken = get_taken([camp_week], exclude=registration)[camp_week.name]
	if registration and frappe.db.get_value("Cmp Registration", registration, "is_staff"):
		refusal = get_staff_refusal(attendee, camp_week, selection, taken, exclude=registration)
		return {"refusal": refusal, "passes": [], "is_reason_required": False}
	camper = get_camper(attendee)
	if refusal := get_double_booking(attendee, camp_week, exclude=registration):
		return {"refusal": refusal, "passes": [], "is_reason_required": False}

	passes = []
	if not is_open_for_sign_up(camp_week):
		passes.append(_("Families cannot register for this camp week now."))
	offered = get_offered(camp_week)
	if selection not in offered:
		selection = None
	if (selection or not offered) and (misfit := get_misfit(camper, camp_week, selection)):
		passes.append(misfit)

	# A reason is a must for these, and for a full camp week only when someone is moved into it.
	is_reason_required = bool(passes)
	if (selection or not offered) and is_full(
		camp_week, get_claims(camp_week, selection, camper.gender), taken
	):
		is_reason_required = is_reason_required or bool(registration)
		passes.append(
			_("The camp week is full. A reason is needed to move them in.")
			if registration
			else _("The camp week is full. Without a reason they go on the waitlist.")
		)
	return {"refusal": None, "passes": passes, "is_reason_required": is_reason_required}


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def register_camper(
	session: str,
	attendee: str,
	order_key: str,
	household: str | None = None,
	selection: str | None = None,
	override_reason: str | None = None,
) -> str:
	"""Register *attendee* for the office, and return the name of the registration. Sends messages.

	The parent is the primary contact of *household*, or of the camper's own household, or else another guardian
	whom no pickup restriction keeps from the camper.
	"""
	frappe.has_permission("Cmp Registration", "create", throw=True)
	# Before any other read, as in `orders.place_order`.
	lock_orders()
	frappe.has_permission("Cmp Person", "read", doc=attendee, throw=True)
	if not household or attendee not in members(household):
		household = frappe.db.get_value("Cmp Person", attendee, "family")
	cart = {"lines": [{"attendee": attendee, "session": session, "selection": selection}]}
	order = make_order(
		cart,
		order_key,
		DESK,
		get_guardian(household, attendee) or attendee,
		household,
		override_reason=cstr(override_reason).strip() or None,
	)
	return order["registrations"][0]["name"]


def get_guardian(household: str | None, camper: str) -> str | None:
	"""Who registers *camper* of *household*: its primary contact, or else a guardian."""
	if not household:
		return None
	contact = frappe.db.get_value("Cmp Household", household, "primary_contact")
	person = contact or next(iter(get_guardians(household)), None)
	return person and replace_restricted(person, camper, household)


@frappe.whitelist(methods=["POST"])
@retry_when_busy
def approve_registrations(names: str | list[str]) -> dict:
	"""Approve each registration of *names* that can be. Sends messages.

	Returns {approved: how many, refused: [a sentence for each that stays as it was]}.
	"""
	frappe.has_permission("Cmp Registration", "write", throw=True)
	lock_orders()
	names = frappe.parse_json(names)
	# All camp weeks at once, in the order that every other change locks them in.
	lock_sessions(frappe.get_all("Cmp Registration", filters={"name": ("in", names)}, pluck="event"))

	approved, refused = 0, []
	for name in names:
		registration = frappe.get_doc("Cmp Registration", name)
		messages = list(frappe.local.message_log)
		frappe.db.savepoint(SAVEPOINT)
		try:
			registration.approve()
			approved += 1
		except frappe.ValidationError as error:
			frappe.db.rollback(save_point=SAVEPOINT)
			frappe.local.message_log = messages
			refused.append(f"{registration.title}: {get_plain_text(error)}")
	return {"approved": approved, "refused": refused}
