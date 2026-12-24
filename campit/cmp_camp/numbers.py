# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The number cards of the Camp workspace: the camp weeks that have not ended, and the list behind each.

POST, because a number card asks with it. Nothing is written.
"""

import frappe
from frappe.utils import nowdate

from campit.cmp_camp.reports import get_sessions
from campit.cmp_camp.required_forms import MISSING
from campit.cmp_camp.seats import CONFIRMED, PENDING, WAITLISTED, get_spots


@frappe.whitelist(methods=["POST"])
def get_confirmed_card(filters: str | list | dict | None = None) -> dict:
	"""The campers who come. The staff are no campers."""
	return count_registrations(CONFIRMED, is_staff=0)


@frappe.whitelist(methods=["POST"])
def get_waitlist_card(filters: str | list | dict | None = None) -> dict:
	return count_registrations(WAITLISTED)


@frappe.whitelist(methods=["POST"])
def get_waiting_card(filters: str | list | dict | None = None) -> dict:
	"""Those whom the office has to approve. A registration that waits for a payment is not one."""
	return count_registrations(PENDING, hold_expires_on=("is", "not set"))


@frappe.whitelist(methods=["POST"])
def get_missing_card(filters: str | list | dict | None = None) -> dict:
	"""Campers who still need something before camp."""
	return count_registrations(CONFIRMED, forms_status=MISSING, is_staff=0)


def count_registrations(status: str, **more: tuple | str | int) -> dict:
	frappe.has_permission("Cmp Registration", "read", throw=True)
	filters = {"event": ("in", list(get_sessions()) or [""]), "status": status, **more}
	return {
		"value": len(frappe.get_list("Cmp Registration", filters=filters, limit=0, pluck="name")),
		"fieldtype": "Int",
		"route": ["List", "Cmp Registration"],
		"route_options": {**filters, "event": ["in", filters["event"][1]]},
	}


@frappe.whitelist(methods=["POST"])
def get_places_left_card(filters: str | list | dict | None = None) -> dict:
	"""The free places of the published camp weeks that have a limit."""
	frappe.has_permission("Cmp Registration", "read", throw=True)
	published = frappe.get_list(
		"Cmp Session", filters={"publish": 1, "end_date": (">=", nowdate())}, pluck="name", limit=0
	)
	return {
		"value": sum(spots.left or 0 for spots in get_spots(published).values()),
		"fieldtype": "Int",
		"route": ["List", "Cmp Session"],
		"route_options": {"end_date": [">=", nowdate()], "publish": 1},
	}
