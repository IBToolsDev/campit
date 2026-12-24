# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Who of the staff may serve in the camp weeks to come, for the office: the report Camp Staff Clearance, its number card
and the lines about staff checks in Add Staff.

Only a Camp Manager reads them. The report belongs to a sealed doctype, so Frappe offers no print and no export.
"""

import frappe
from frappe import N_, _
from frappe.utils import format_date, getdate

from campit.cmp_camp.readiness import CHECK as CHECK_ITEM
from campit.cmp_camp.readiness import get_all_items
from campit.cmp_camp.reports import get_registrations, get_sessions
from campit.cmp_camp.required_forms import DONE as ITEM_DONE
from campit.cmp_camp.seats import CONFIRMED
from campit.cmp_staff.clearance import CALL_THE_CAMP, DONE, EXPIRED, MISSING, WAITING, Checks
from campit.sealed import sealed_request

CLEARANCE_REPORT = "Camp Staff Clearance"
# The states of a check in the words of the office. The person reads other ones in the web app.
STATES = {
	DONE: N_("Cleared"),
	CALL_THE_CAMP: N_("Not Cleared"),
	WAITING: N_("Waiting"),
	EXPIRED: N_("Expired"),
	MISSING: N_("Missing"),
}


def get_clearance(session: str | None = None) -> list[frappe._dict]:
	"""Each confirmed place on the staff of *session*, or of each camp week that is not over, the first one first.

	With is_cleared, the checks {type: row of `clearance.get_check_states`}, and the titles of the missing forms.
	"""
	frappe.only_for("Camp Manager")
	sessions = get_sessions(session)
	places = get_registrations(sessions, ["household", "is_staff"], CONFIRMED, is_staff=1)
	places.sort(key=lambda place: list(sessions).index(place.event))
	checks = Checks({place.attendee for place in places})
	items = get_all_items(places)
	for place in places:
		last_day = sessions[place.event].end_date
		place.is_cleared = checks.is_cleared(place.attendee, place.selection, last_day)
		states = checks.get_states(place.attendee, place.selection, last_day)
		place.checks = {row.check_type: row for row in states}
		place.missing = [
			item["label"]
			for item in items[place.name]
			if item["kind"] != CHECK_ITEM and item["state"] != ITEM_DONE
		]
	return places


def describe(check: frappe._dict) -> str:
	"""How far *check*, a row of `clearance.get_check_states`, is, with the last day on which it counts."""
	state = _(STATES[check.state])
	if not check.expires_on or check.state not in (DONE, EXPIRED):
		return state
	if check.state == EXPIRED and getdate(check.expires_on) >= getdate():
		# It counts today and ends before the last day of the camp week.
		state = _("Ends too early")
	return _("{0} ({1})").format(state, format_date(check.expires_on))


@frappe.whitelist(methods=["POST"])
@sealed_request
def get_not_cleared_card(filters: str | list | dict | None = None) -> dict:
	"""The people on the staff of a camp week that is not over who are not cleared for it. POST, because a number card
	asks with it. Nothing is written.
	"""
	frappe.only_for("Camp Manager")
	return {
		"value": len({place.attendee for place in get_clearance() if not place.is_cleared}),
		"fieldtype": "Int",
		"route": ["query-report", CLEARANCE_REPORT],
		"route_options": {"only_not_cleared": 1},
	}
