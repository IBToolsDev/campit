# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What campers decided about faith, as their counselor wrote it down on the card of the camper. Only while the camp has
turned decisions on.

A counselor reads what they wrote themselves, and only until the last day of the camp week. No email, export of a
family or page tells of a decision.
"""

import frappe
from frappe import _
from frappe.utils import nowdate

from campit.cmp_camp.household import get_person
from campit.cmp_staff.duty import COUNSELOR, check_duty, get_hidden_children, refuse_camper
from campit.orders import insert_once, retry_when_busy
from campit.sealed import sealed_request
from campit.staff_app import get_own_campers

DECISION = "Cmp Decision"


def require_decisions() -> None:
	"""Refuse a method or a report while the camp writes down no decisions."""
	if not frappe.get_cached_doc("Cmp Settings").enable_decisions:
		frappe.throw(_("This camp does not write down decisions. A camp manager can turn it on."))


@frappe.whitelist(methods=["GET"])
@sealed_request
def get_decisions() -> list[dict]:
	"""The decisions that the counselor wrote down in the camp weeks of now: {registration, decision_type, decided_on,
	notes}, the newest first.
	"""
	weeks = check_duty(COUNSELOR)
	require_decisions()
	own = {
		"owner": frappe.session.user,
		"event": ("in", [week.name for week in weeks]),
		"person": ("not in", get_hidden_children()),
	}
	fields = ["registration", "decision_type", "decided_on", "notes"]
	return frappe.get_all(DECISION, filters=own, fields=fields, order_by="decided_on desc, creation desc")


@frappe.whitelist(methods=["POST"])
@retry_when_busy
@sealed_request
def record_decision(registration: str, decision_type: str, notes: str | None, send_key: str) -> None:
	"""Write down what a camper of the counselor's own cabin decided today."""
	weeks = check_duty(COUNSELOR)
	require_decisions()
	events = [week.name for week in weeks if registration in get_own_campers(week)]
	if not events:
		refuse_camper()
	decision = {
		"doctype": DECISION,
		"registration": registration,
		"person": frappe.db.get_value("Cmp Registration", registration, "attendee"),
		"event": events[0],
		"decision_type": decision_type,
		"decided_on": nowdate(),
		"counselor": get_person(frappe.session.user),
		"notes": notes,
	}
	insert_once(frappe.get_doc(decision), send_key)
