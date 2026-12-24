# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The audiences of a message: whom Send To means. `recipients.get_readers` then decides who reads for each."""

import frappe
from dateutil.relativedelta import relativedelta
from frappe.utils import getdate

from campit.cmp_camp.derived import get_year_start
from campit.cmp_camp.recipients import Subject
from campit.cmp_camp.seats import CONFIRMED

SESSION, GROUP = "Session", "Group Reservation"
HOUSEHOLD, SEASON = "One Household", "Everyone This Season"
# The field that says which one.
AUDIENCE_FIELDS = {SESSION: "event", GROUP: "group_reservation", HOUSEHOLD: "household"}


def get_subjects(send_to: str, name: str | None) -> list[Subject]:
	"""Whom *send_to* means, for the session, group or household *name*. Of the registrations only the confirmed
	ones: nobody else comes.
	"""
	if send_to == HOUSEHOLD:
		return [Subject(None, name)]
	if send_to == SESSION:
		return get_registered({"event": name})
	if send_to == GROUP:
		leader = frappe.db.get_value("Cmp Group Reservation", name, "leader")
		return [*([Subject(leader, None)] if leader else []), *get_registered({"group_reservation": name})]

	start = get_year_start(frappe.get_cached_doc("Cmp Settings").season_start_month, getdate())
	end = start + relativedelta(years=1, days=-1)
	sessions = frappe.get_all("Cmp Session", filters={"start_date": ("between", [start, end])}, pluck="name")
	return get_registered({"event": ("in", sessions)})


def get_registered(filters: dict) -> list[Subject]:
	rows = frappe.get_all(
		"Cmp Registration",
		filters={**filters, "status": CONFIRMED},
		fields=["attendee", "household"],
		order_by="attendee_name, name",
	)
	return [Subject(row.attendee, row.household) for row in rows]
