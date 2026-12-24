# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The audiences of a message: whom Send To means. `recipients.get_readers` then decides who reads for each."""

import frappe
from frappe.utils import getdate

from campit.cmp_camp.derived import get_season
from campit.cmp_camp.pickup import get_restricted_children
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
		campers = get_registered({"group_reservation": name})
		# A leader whom a pickup restriction keeps from one of the campers hears nothing about the group.
		is_kept = leader and not get_restricted_children(leader).isdisjoint(
			camper.person for camper in campers
		)
		return [*([Subject(leader, None)] if leader and not is_kept else []), *campers]

	season = ("between", get_season(getdate()))
	sessions = frappe.get_all("Cmp Session", filters={"start_date": season}, pluck="name")
	return get_registered({"event": ("in", sessions)})


def get_registered(filters: dict) -> list[Subject]:
	rows = frappe.get_all(
		"Cmp Registration",
		filters={**filters, "status": CONFIRMED},
		fields=["attendee", "household"],
		order_by="attendee_name, name",
	)
	return [Subject(row.attendee, row.household) for row in rows]
